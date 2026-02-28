from pathlib import Path
import duckdb
from fastapi.testclient import TestClient

from app.main import create_app
from app.core.config import Settings


def build_test_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        con.execute("CREATE TABLE traffic_accidents(id INTEGER, city VARCHAR)")
        con.execute("INSERT INTO traffic_accidents VALUES (1, 'Seoul'), (2, 'Busan')")
    finally:
        con.close()
    return db_path


def test_health_and_schema_and_query(tmp_path: Path):
    db_path = build_test_db(tmp_path)

    settings = Settings(
        DB_PATH=str(db_path),
        TABLE_NAME="traffic_accidents",
        DEFAULT_LIMIT=10,
        MAX_LIMIT=50,
        DEFAULT_TIMEOUT_MS=5000,
        DEFAULT_MAX_ROWS=10,
    )
    app = create_app(settings=settings)
    client = TestClient(app)

    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r = client.get("/schema")
    assert r.status_code == 200
    payload = r.json()
    assert payload["table_name"] == "traffic_accidents"
    assert any(c["name"] == "id" for c in payload["columns"])

    r = client.post("/query", json={"sql": "SELECT city, COUNT(*) c FROM traffic_accidents GROUP BY city LIMIT 5"})
    assert r.status_code == 200
    out = r.json()
    assert "validated_sql" in out
    assert out["columns"] == ["city", "c"]
    assert len(out["rows"]) >= 1