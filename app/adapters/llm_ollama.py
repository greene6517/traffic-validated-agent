import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("app.ollama")


@dataclass(frozen=True)
class OllamaChatMessage:
    role: str
    content: str


@dataclass(frozen=True)
class OllamaChatResult:
    content: str
    raw: Dict[str, Any]


class OllamaClient:
    """
    Minimal Ollama client using /api/chat with optional structured outputs.
    """

    def __init__(
        self,
        *,
        host: str,
        model: str,
        timeout_s: int,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self._client = http_client or httpx.Client(timeout=timeout_s)

    def chat_json(
        self,
        *,
        messages: List[OllamaChatMessage],
        json_schema: Dict[str, Any],
        temperature: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Ask the model to return a JSON object matching json_schema.
        """
        url = f"{self.host}/api/chat"
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "format": json_schema,   # JSON schema supported by Ollama chat endpoint
            "options": {
                "temperature": float(temperature),
            },
        }

        logger.info("Calling Ollama /api/chat. model=%s", self.model)
        try:
            resp = self._client.post(url, json=payload)
        except Exception as e:
            logger.exception("Ollama request failed.")
            raise RuntimeError(f"Ollama request failed: {e}") from e

        if resp.status_code != 200:
            logger.error("Ollama returned non-200. status=%s body=%s", resp.status_code, resp.text[:500])
            raise RuntimeError(f"Ollama returned {resp.status_code}: {resp.text}")

        raw = resp.json()
        content = (raw.get("message") or {}).get("content", "")
        if not isinstance(content, str):
            raise RuntimeError("Ollama response message.content is not a string.")

        # When using JSON schema format, content should be JSON (as a string).
        try:
            obj = json.loads(content)
        except Exception as e:
            logger.error("Failed to parse JSON from Ollama content. content=%s", content[:500])
            raise RuntimeError(f"Failed to parse JSON from Ollama content: {e}") from e

        return obj