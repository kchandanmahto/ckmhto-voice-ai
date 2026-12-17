import asyncio
from types import SimpleNamespace

import pytest

import app.ai as ai


def test_generate_reply_uses_async_client_and_selected_language(monkeypatch):
    observed = {}

    class FakeCompletions:
        async def create(self, **kwargs):
            observed["request"] = kwargs
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="  Namaste, kaise madad karun?  ")
                    )
                ]
            )

    class FakeClient:
        def __init__(self, **kwargs):
            observed["client"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    monkeypatch.setattr(ai, "get_groq_api_key", lambda: "unit-test-key")
    monkeypatch.setattr(ai, "get_groq_model", lambda: "openai/gpt-oss-20b")
    monkeypatch.setattr(ai, "AsyncGroq", FakeClient)

    result = asyncio.run(
        ai.generate_reply([{"role": "user", "content": "Namaste"}], "hinglish")
    )

    assert result == "Namaste, kaise madad karun?"
    assert observed["client"]["max_retries"] == 0
    assert observed["request"]["model"] == "openai/gpt-oss-20b"
    assert observed["request"]["messages"][0]["role"] == "system"
    assert "Hinglish" in observed["request"]["messages"][0]["content"]


def test_generate_reply_refuses_to_call_without_a_key(monkeypatch):
    monkeypatch.setattr(ai, "get_groq_api_key", lambda: None)

    with pytest.raises(ai.ProviderNotConfiguredError, match="GROQ_API_KEY"):
        asyncio.run(ai.generate_reply([], "en-US"))
