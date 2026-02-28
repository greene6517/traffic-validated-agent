import pytest
from app.core.validator import SQLValidator
from app.core.errors import ValidationError


def make_validator():
    return SQLValidator(
        allowed_tables=["traffic_accidents"],
        default_limit=10,
        max_limit=50,
        dialect="duckdb",
    )


def test_allows_select_with_limit():
    v = make_validator()
    res = v.validate("SELECT 1 AS a FROM traffic_accidents LIMIT 5")
    assert "LIMIT" in res.validated_sql.upper()


def test_rejects_drop():
    v = make_validator()
    with pytest.raises(ValidationError):
        v.validate("DROP TABLE traffic_accidents")


def test_rejects_multi_statement():
    v = make_validator()
    with pytest.raises(ValidationError):
        v.validate("SELECT 1 FROM traffic_accidents; DROP TABLE traffic_accidents")


def test_enforces_limit_when_missing():
    v = make_validator()
    res = v.validate("SELECT 1 AS a FROM traffic_accidents")
    assert "LIMIT 10" in res.validated_sql.upper().replace("\n", " ")


def test_rejects_unknown_column():
    v = SQLValidator(
        allowed_tables=["traffic_accidents"],
        allowed_columns=["id", "city"],
        default_limit=10,
        max_limit=50,
        dialect="duckdb",
    )
    with pytest.raises(ValidationError):
        v.validate("SELECT not_a_column FROM traffic_accidents LIMIT 5")