"""LLM access behind a tiny interface, so the provider can change without touching the pipeline.

Any provider with an OpenAI-compatible chat completions API works: xAI Grok (default),
Groq, OpenAI, OpenRouter, a local Ollama server, ... Tests use FakeLLM, so no key
or network is needed to run them.
"""

from __future__ import annotations

import os
from typing import Optional, Protocol

import httpx

DEFAULT_LLM_BASE_URL = "https://api.x.ai/v1"


class LLM(Protocol):
    name: str

    def complete_json(self, system: str, user: str) -> str:
        """Return the model's raw text reply, which should be a JSON object."""
        ...


class OpenAICompatibleLLM:
    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_LLM_BASE_URL,
        json_mode: bool = False,
        timeout: float = 120.0,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.json_mode = json_mode
        self.timeout = timeout
        self.name = f"{model} @ {self.base_url}"

    def complete_json(self, system: str, user: str) -> str:
        body: dict = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


# Kept so older .env files and imports keep working.
GrokLLM = OpenAICompatibleLLM


class FakeLLM:
    """Returns a canned reply. Used in tests and for the built-in demo consultation."""

    name = "demo (pre-recorded AI reply)"

    def __init__(self, reply: str):
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.reply


def llm_from_env() -> Optional[LLM]:
    key = os.getenv("LLM_API_KEY") or os.getenv("XAI_API_KEY")
    model = os.getenv("LLM_MODEL") or os.getenv("XAI_MODEL")
    if not key or not model:
        return None
    base = os.getenv("LLM_BASE_URL") or os.getenv("XAI_BASE_URL") or DEFAULT_LLM_BASE_URL
    json_mode = os.getenv("LLM_JSON_MODE", "0").lower() in ("1", "true", "yes")
    return OpenAICompatibleLLM(api_key=key, model=model, base_url=base, json_mode=json_mode)
