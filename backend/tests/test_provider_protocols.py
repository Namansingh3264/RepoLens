"""Exercise provider wire formats without contacting a provider or requiring credentials."""
import httpx
import pytest

from app.config import settings
from app.services.llm_provider import LLMProvider


@pytest.mark.asyncio
@pytest.mark.parametrize(("provider", "wire", "expected_path"), [
    ("gemini", 'data: {"candidates":[{"content":{"parts":[{"text":"piece"}]}}]}\n\n', "streamGenerateContent"),
    ("groq", 'data: {"choices":[{"delta":{"content":"piece"}}]}\n\ndata: [DONE]\n\n', "/chat/completions"),
    ("ollama", '{"message":{"content":"piece"},"done":false}\n{"done":true}\n', "/api/chat"),
])
async def test_provider_stream_protocol(monkeypatch, provider, wire, expected_path):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, text=wire)

    client_type = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client_type(transport=httpx.MockTransport(handle), **kwargs))
    monkeypatch.setattr(settings, "LLM_PROVIDER", provider)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-only")
    output = [part async for part in LLMProvider.stream_completion("question", "instructions")]
    assert output == ["piece"]
    assert len(requests) == 1 and expected_path in requests[0].url.path
    assert "test-only" not in str(requests[0].url)

@pytest.mark.asyncio
async def test_provider_failure_is_reported(monkeypatch):
    from app.services.llm_provider import ProviderUnavailable
    client_type = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client_type(transport=transport, **kwargs))
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    with pytest.raises(ProviderUnavailable):
        async for _ in LLMProvider.stream_completion("question"):
            pass
