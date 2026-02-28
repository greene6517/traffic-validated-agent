import json
import httpx

from app.adapters.llm_ollama import OllamaClient, OllamaChatMessage
from app.core.planner import NL2SQLPlanner
from app.schemas.schema import ColumnInfo


def test_planner_with_mock_ollama():
    def handler(request: httpx.Request) -> httpx.Response:
        # Return a JSON schema compliant content as string
        body = {
            "message": {
                "role": "assistant",
                "content": json.dumps({"sql": "SELECT 1 AS a FROM traffic_accidents LIMIT 5", "notes": "mock"})
            },
            "done": True,
        }
        return httpx.Response(200, json=body)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport, timeout=10)

    ollama = OllamaClient(host="http://localhost:11434", model="mock", timeout_s=10, http_client=client)

    planner = NL2SQLPlanner(
        ollama=ollama,
        table_name="traffic_accidents",
        max_limit=50,
        dictionary_path=None,
        temperature=0.0,
    )

    cols = [ColumnInfo(name="id", type="INTEGER", not_null=False, primary_key=False)]
    plan = planner.plan(question="count rows", columns=cols)

    assert "SELECT" in plan.sql.upper()
    assert "LIMIT" in plan.sql.upper()