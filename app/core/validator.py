import logging
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple, Type

import sqlglot
from sqlglot import exp

from app.core.errors import ValidationError


logger = logging.getLogger("app.validator")


@dataclass(frozen=True)
class ValidationResult:
    validated_sql: str
    limit_applied: bool
    limit_value: int | None


class SQLValidator:
    """
    SQL validator:
      - allow only a single statement
      - allow SELECT / WITH (read-only)
      - forbid DDL/DML and unsafe features
      - enforce LIMIT (add if missing)
      - enforce allowed table(s)
      - enforce allowed columns (best-effort)
    """

    def __init__(
        self,
        *,
        allowed_tables: Iterable[str],
        allowed_columns: Optional[Iterable[str]] = None,
        default_limit: int,
        max_limit: int,
        dialect: str = "duckdb",
    ) -> None:
        self.allowed_tables = set(allowed_tables)
        self.allowed_columns = set(c.lower() for c in (allowed_columns or []))
        self.default_limit = int(default_limit)
        self.max_limit = int(max_limit)
        self.dialect = dialect

        # Build forbidden node types dynamically because sqlglot versions differ.
        self.forbidden_node_types = self._build_forbidden_node_types()

        # Functions that may access filesystem or external resources (best-effort).
        # Note: this is a best-effort guard; database permissions still matter.
        self.forbidden_functions = {
            "read_csv",
            "read_csv_auto",
            "read_parquet",
            "read_json",
            "read_ndjson",
            "read_avro",
            "read_excel",
            "copy",
            "attach",
        }

    def _build_forbidden_node_types(self) -> Tuple[Type[exp.Expression], ...]:
        """
        Some sqlglot expression classes may not exist depending on the installed version.
        We dynamically include them if present to avoid AttributeError at runtime.
        """
        forbidden: list[Type[exp.Expression]] = [
            exp.Insert,
            exp.Update,
            exp.Delete,
            exp.Create,
            exp.Drop,
            exp.Alter,
            exp.Command,  # generic command node
        ]

        # Optional nodes (may not exist in older/newer sqlglot versions)
        optional_nodes = ["Truncate", "Attach", "Detach", "Pragma", "Explain", "Copy"]
        for name in optional_nodes:
            node = getattr(exp, name, None)
            if node is not None:
                forbidden.append(node)

        return tuple(forbidden)

    def validate(self, sql: str) -> ValidationResult:
        if not isinstance(sql, str) or not sql.strip():
            raise ValidationError(code="EMPTY_SQL", message="SQL must be a non-empty string.", blocked_reason="empty")

        statements = sqlglot.parse(sql, read=self.dialect)
        if len(statements) != 1:
            raise ValidationError(
                code="MULTI_STATEMENT",
                message="Only a single SQL statement is allowed.",
                blocked_reason="multi_statement",
            )

        stmt = statements[0]

        # Top-level: allow SELECT or WITH only.
        if not isinstance(stmt, (exp.Select, exp.With)):
            raise ValidationError(
                code="NOT_SELECT",
                message="Only SELECT/CTE queries are allowed.",
                blocked_reason=f"top_level={type(stmt).__name__}",
            )

        # Forbid dangerous node types anywhere in the AST.
        for node in stmt.walk():
            if isinstance(node, self.forbidden_node_types):
                raise ValidationError(
                    code="FORBIDDEN_OPERATION",
                    message="Forbidden SQL operation detected.",
                    blocked_reason=f"node={type(node).__name__}",
                )

        # Forbid unsafe functions (best-effort).
        for func in stmt.find_all(exp.Anonymous):
            name = (func.name or "").lower()
            if name in self.forbidden_functions:
                raise ValidationError(
                    code="FORBIDDEN_FUNCTION",
                    message="Forbidden function detected.",
                    blocked_reason=f"func={name}",
                )

        # Enforce allowed tables.
        for table in stmt.find_all(exp.Table):
            table_name = (table.name or "").lower()
            if table_name and table_name not in {t.lower() for t in self.allowed_tables}:
                raise ValidationError(
                    code="FORBIDDEN_TABLE",
                    message="Query references a table that is not allowed.",
                    blocked_reason=f"table={table_name}",
                )

        # Enforce allowed columns (best-effort).
        if self.allowed_columns:
            allowed_tables_lower = {t.lower() for t in self.allowed_tables}
            for col in stmt.find_all(exp.Column):
                col_name = (col.name or "").strip()
                if not col_name:
                    continue

                tbl = col.table
                if tbl:
                    tbl_name = str(tbl).strip().lower()
                    if tbl_name in allowed_tables_lower and col_name.lower() not in self.allowed_columns:
                        raise ValidationError(
                            code="FORBIDDEN_COLUMN",
                            message="Query references a column that does not exist or is not allowed.",
                            blocked_reason=f"column={tbl_name}.{col_name}",
                        )
                else:
                    # Unqualified column: validate conservatively
                    if col_name.lower() not in self.allowed_columns:
                        raise ValidationError(
                            code="FORBIDDEN_COLUMN",
                            message="Query references a column that does not exist or is not allowed.",
                            blocked_reason=f"column={col_name}",
                        )

        # Ensure LIMIT exists; add or clamp.
        limit_applied = False
        limit_value: int | None = None

        current_limit = self._extract_top_level_limit(stmt)
        if current_limit is None:
            stmt = self._apply_limit(stmt, self.default_limit)
            limit_applied = True
            limit_value = self.default_limit
        else:
            # Clamp if needed
            if current_limit > self.max_limit:
                stmt = self._apply_limit(stmt, self.max_limit)
                limit_applied = True
                limit_value = self.max_limit
            else:
                limit_value = current_limit

        validated_sql = stmt.sql(dialect=self.dialect)
        logger.info("SQL validated. limit_applied=%s limit_value=%s", limit_applied, limit_value)
        return ValidationResult(validated_sql=validated_sql, limit_applied=limit_applied, limit_value=limit_value)

    def _extract_top_level_limit(self, stmt: exp.Expression) -> int | None:
        """
        Extract top-level LIMIT if present. Best-effort for SELECT/WITH.
        """
        target = stmt
        if isinstance(stmt, exp.With):
            target = stmt.this  # the main query under CTE

        if hasattr(target, "args"):
            limit_exp = target.args.get("limit")
            if limit_exp and isinstance(limit_exp, exp.Limit):
                val = limit_exp.expression
                if isinstance(val, exp.Literal) and val.is_int:
                    try:
                        return int(val.this)
                    except Exception:
                        return None
        return None

    def _apply_limit(self, stmt: exp.Expression, limit: int) -> exp.Expression:
        """
        Apply/override top-level LIMIT.
        """
        limit = int(limit)
        if isinstance(stmt, exp.Select):
            return stmt.limit(limit)

        if isinstance(stmt, exp.With) and isinstance(stmt.this, exp.Expression):
            # Apply limit to the main query of the WITH
            main = stmt.this
            if isinstance(main, exp.Select):
                stmt.set("this", main.limit(limit))
                return stmt

            # If main query is not Select (e.g., Union), wrap with SELECT * FROM (...)
            wrapped = exp.select("*").from_(main.subquery("q")).limit(limit)
            stmt.set("this", wrapped)
            return stmt

        # Fallback: wrap
        wrapped = exp.select("*").from_(stmt.subquery("q")).limit(limit)
        return wrapped