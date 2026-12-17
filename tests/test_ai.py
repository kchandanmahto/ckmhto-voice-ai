import asyncio
from types import SimpleNamespace

import httpx
import pytest
from groq import APIStatusError, APITimeoutError, RateLimitError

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


def _patch_provider_exception(monkeypatch, provider_error):
    class FakeCompletions:
        async def create(self, **_kwargs):
            raise provider_error

    class FakeClient:
        def __init__(self, **_kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    monkeypatch.setattr(ai, "get_groq_api_key", lambda: "unit-test-key")
    monkeypatch.setattr(ai, "AsyncGroq", FakeClient)


def test_generate_reply_maps_timeout_to_safe_gateway_error(monkeypatch):
    request = httpx.Request("POST", "https://api.groq.com")
    _patch_provider_exception(monkeypatch, APITimeoutError(request=request))

    with pytest.raises(ai.ProviderError) as error:
        asyncio.run(ai.generate_reply([], "en-US"))

    assert error.value.status_code == 502
    assert "could not be reached" in error.value.detail
    assert "unit-test-key" not in error.value.detail


def test_generate_reply_maps_provider_rate_limit_to_429(monkeypatch):
    request = httpx.Request("POST", "https://api.groq.com")
    response = httpx.Response(429, request=request)
    provider_error = RateLimitError(
        "provider limit detail",
        response=response,
        body={"secret": "unit-test-key"},
    )
    _patch_provider_exception(monkeypatch, provider_error)

    with pytest.raises(ai.ProviderRateLimitError) as error:
        asyncio.run(ai.generate_reply([], "en-US"))

    assert error.value.status_code == 429
    assert "unit-test-key" not in error.value.detail


@pytest.mark.parametrize(
    ("status_code", "expected_detail"),
    [
        (401, "Groq rejected the configured API key. Check GROQ_API_KEY in .env."),
        (404, "The configured Groq model is unavailable. Check GROQ_MODEL against Groq's current model list."),
    ],
)
def test_generate_reply_sanitizes_provider_status_errors(
    monkeypatch,
    status_code,
    expected_detail,
):
    request = httpx.Request("POST", "https://api.groq.com")
    response = httpx.Response(status_code, request=request)
    provider_error = APIStatusError(
        "provider detail must not be forwarded",
        response=response,
        body={"secret": "unit-test-key"},
    )
    _patch_provider_exception(monkeypatch, provider_error)

    with pytest.raises(ai.ProviderError) as error:
        asyncio.run(ai.generate_reply([], "en-US"))

    assert error.value.status_code == 502
    assert error.value.detail == expected_detail
    assert "unit-test-key" not in error.value.detail
