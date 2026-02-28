import argparse
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple
from datetime import date, datetime
from decimal import Decimal
import base64

import duckdb

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | profile | %(message)s")
logger = logging.getLogger("profile")


def _to_jsonable(value: Any) -> Any:
    """
    Convert common non-JSON-serializable types to JSON-safe primitives.
    """
    if value is None:
        return None

    # JSON primitives
    if isinstance(value, (str, int, float, bool)):
        return value

    # datetime/date -> ISO string
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    # Decimal -> float (or str if you want exactness)
    if isinstance(value, Decimal):
        return float(value)

    # bytes -> base64
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(value).decode("ascii")

    # numpy/pandas scalars often have .item()
    item = getattr(value, "item", None)
    if callable(item):
        try:
            return item()
        except Exception:
            pass

    # fallback
    return str(value)


def _json_default(obj: Any) -> Any:
    # json.dumps(..., default=...) calls this for unsupported types
    return _to_jsonable(obj)


def fetch_columns(con: duckdb.DuckDBPyConnection, table: str) -> List[Tuple[str, str]]:
    rows = con.execute(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = ?
        ORDER BY ordinal_position
        """,
        [table],
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


def safe_ident(name: str) -> str:
    # DuckDB allows double-quoted identifiers
    return '"' + name.replace('"', '""') + '"'


def profile_column(con: duckdb.DuckDBPyConnection, table: str, col: str, topk: int) -> Dict[str, Any]:
    q_col = safe_ident(col)
    q_table = safe_ident(table)

    total = con.execute(f"SELECT COUNT(*) FROM {q_table}").fetchone()[0]
    non_null = con.execute(f"SELECT COUNT({q_col}) FROM {q_table}").fetchone()[0]
    nulls = total - non_null

    # Unique count can be expensive, but acceptable for a profiling pass.
    uniq = con.execute(f"SELECT COUNT(DISTINCT {q_col}) FROM {q_table}").fetchone()[0]

    # Top values (works well for categorical columns; still gives signal for others).
    top = con.execute(
        f"""
        SELECT {q_col} AS value, COUNT(*) AS cnt
        FROM {q_table}
        WHERE {q_col} IS NOT NULL
        GROUP BY 1
        ORDER BY cnt DESC
        LIMIT {int(topk)}
        """
    ).fetchall()

    top_values = []
    for v, c in top:
        top_values.append({"value": _to_jsonable(v), "count": int(c)})

    return {
        "total_rows": int(total),
        "non_null": int(non_null),
        "nulls": int(nulls),
        "unique": int(uniq),
        "top_values": top_values,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--table", required=True)
    ap.add_argument("--out", default="app/resources/data_dictionary.json")
    ap.add_argument("--topk", type=int, default=15)
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        cols = fetch_columns(con, args.table)
        logger.info("Loaded columns. table=%s col_count=%d", args.table, len(cols))

        result: Dict[str, Any] = {
            "table": args.table,
            "columns": [],
        }

        for name, dtype in cols:
            logger.info("Profiling column: %s (%s)", name, dtype)
            stats = profile_column(con, args.table, name, args.topk)
            result["columns"].append(
                {
                    "name": name,
                    "type": dtype,
                    "stats": stats,
                }
            )

        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")
        logger.info("Wrote dictionary. path=%s", str(out_path))
    finally:
        con.close()


if __name__ == "__main__":
    main()