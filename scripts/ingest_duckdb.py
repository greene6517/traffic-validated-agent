import argparse
import logging
from pathlib import Path

import duckdb


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("ingest")


def is_utf8(path: Path, sample_bytes: int = 1024 * 1024) -> bool:
    data = path.read_bytes()[:sample_bytes]
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def transcode_to_utf8(src: Path, dst: Path, encoding: str) -> None:
    """
    Stream transcoding to avoid loading the entire file into memory.
    """
    logger.info("Transcoding to UTF-8. src=%s dst=%s encoding=%s", src, dst, encoding)
    dst.parent.mkdir(parents=True, exist_ok=True)

    with src.open("r", encoding=encoding, errors="replace", newline="") as fin:
        with dst.open("w", encoding="utf-8", newline="") as fout:
            for line in fin:
                fout.write(line)

    logger.info("Transcoding finished. dst=%s", dst)


def ingest(csv_path: Path, db_path: Path, table: str, encoding: str, force: bool) -> None:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    db_path.parent.mkdir(parents=True, exist_ok=True)

    working_csv = csv_path
    if not is_utf8(csv_path):
        # Create a UTF-8 copy
        utf8_copy = csv_path.with_suffix(".utf8.csv")
        transcode_to_utf8(csv_path, utf8_copy, encoding=encoding)
        working_csv = utf8_copy
    else:
        logger.info("CSV appears to be UTF-8. Using as-is: %s", csv_path)

    logger.info("Ingesting CSV into DuckDB. db=%s table=%s csv=%s", db_path, table, working_csv)

    con = duckdb.connect(str(db_path))
    try:
        if force:
            con.execute(f"DROP TABLE IF EXISTS {table}")
            logger.info("Dropped existing table: %s", table)

        # Note: keep original column names. Later steps can add a dictionary/view if needed.
        con.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {table} AS
            SELECT * FROM read_csv_auto('{working_csv.as_posix()}', header=true);
            """
        )
        count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        logger.info("Ingest complete. table=%s row_count=%s", table, count)
    finally:
        con.close()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Ingest traffic CSV into DuckDB.")
    p.add_argument("--csv", required=True, help="Path to CSV file.")
    p.add_argument("--db", required=True, help="Path to DuckDB file.")
    p.add_argument("--table", default="traffic_accidents", help="Target table name.")
    p.add_argument("--encoding", default="cp949", help="Source encoding if transcoding is needed.")
    p.add_argument("--force", action="store_true", help="Drop table before ingest.")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    ingest(
        csv_path=Path(args.csv),
        db_path=Path(args.db),
        table=args.table,
        encoding=args.encoding,
        force=bool(args.force),
    )