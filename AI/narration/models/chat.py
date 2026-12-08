"""CLARIN-PL Chat Completions client for the ingestion agents."""

from __future__ import annotations

from typing import Any

import requests


from narration.models.config import ClarinConfig

class ClarinToolCallingModel:
    """Send OpenAI-compatible requests to CLARIN without depending on an SDK."""

    def __init__(self, config: ClarinConfig, *, api_key: str,
                 session: requests.Session | None = None):
        if not api_key.strip():
            raise ValueError("CLARIN API key is required")
        self.config = config
        self.api_key = api_key.strip()
        self.session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"}

    def list_models(self) -> dict[str, Any] | list[Any]:
        response = self.session.get(
            self.config.base_url.rstrip("/") + "/models",
            headers=self._headers(), timeout=self.config.request_timeout_seconds,
        )
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, (dict, list)):
            raise RuntimeError("CLARIN returned an invalid model list")
        return body

    def create(self, messages: list[dict[str, Any]], *,
               tools: list[dict[str, Any]], tool_choice: str = "auto") -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.model_name,
            "messages": messages,
            "stream": False,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "max_tokens": self.config.max_tokens,
        }
        if self.config.enable_thinking is not None and self.config.model_name.lower().startswith("gemma-4-"):
            payload["chat_template_kwargs"] = {"enable_thinking": self.config.enable_thinking}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        response = self.session.post(
            self.config.base_url.rstrip("/") + "/chat/completions",
            headers=self._headers(), json=payload,
            timeout=self.config.request_timeout_seconds,
        )
        response.raise_for_status()
        body = response.json()
        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise RuntimeError("CLARIN returned no completion choice")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise RuntimeError("CLARIN returned no assistant message")
        return {**message, "_finish_reason": choices[0].get("finish_reason"),
                "_usage": body.get("usage")}
