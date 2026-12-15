"""LLM backends. Keys are read ONLY from environment variables.

LLM_BACKEND=openai  -> real model (needs OPENAI_API_KEY; optional OPENAI_BASE_URL, MODEL)
LLM_BACKEND=mock    -> deterministic offline stand-in (see mock_llm.py) for tests/CI
If LLM_BACKEND is unset: openai when OPENAI_API_KEY exists, otherwise mock.
"""
import os
import sys
from typing import Protocol


class LLM(Protocol):
    name: str

    def complete(self, messages: list[dict], json_mode: bool = True) -> str: ...


class OpenAILLM:
    def __init__(self, model: str | None = None) -> None:
        from openai import OpenAI  # lazy: tests do not need the package

        self.model = model or os.environ.get("MODEL", "gpt-4o-mini")
        self.name = f"openai:{self.model}"
        # max_retries=0: retry policy lives in guards.with_retry so it is visible in logs
        self.client = OpenAI(
            api_key=os.environ["OPENAI_API_KEY"],
            base_url=os.environ.get("OPENAI_BASE_URL") or None,
            timeout=30,
            max_retries=0,
        )

    def complete(self, messages: list[dict], json_mode: bool = True) -> str:
        kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
        resp = self.client.chat.completions.create(
            model=self.model, temperature=0, messages=messages, **kwargs
        )
        return resp.choices[0].message.content or ""


def get_llm() -> LLM:
    backend = os.environ.get("LLM_BACKEND") or (
        "openai" if os.environ.get("OPENAI_API_KEY") else "mock"
    )
    if backend == "mock":
        from mock_llm import MockLLM

        print("[llm] using MOCK backend (offline test double, not a real model)", file=sys.stderr)
        return MockLLM()
    return OpenAILLM()
