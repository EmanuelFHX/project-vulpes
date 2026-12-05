import json

import httpx
import pytest
from pydantic import SecretStr

from app.config import Settings
from app.providers.nvidia_nim import (
    SAFE_FALLBACK,
    NvidiaNimProvider,
    ProviderConfigurationError,
    ProviderRequestError,
)


def test_settings_load_nvidia_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NVIDIA_API_KEY", "test-secret")
    monkeypatch.setenv("NVIDIA_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("NVIDIA_MODEL", "example/model")
    monkeypatch.setenv("NVIDIA_MAX_TOKENS", "96")
    settings = Settings(_env_file=None)
    assert settings.nvidia_api_key == SecretStr("test-secret")
    assert settings.nvidia_base_url == "https://example.test/v1"
    assert settings.nvidia_model == "example/model"
    assert settings.nvidia_max_tokens == 96
    assert settings.nvidia_api_key.get_secret_value() not in repr(settings)


def test_settings_default_to_nemotron_model_and_strategic_output_limit() -> None:
    settings = Settings(_env_file=None)
    assert settings.nvidia_model == "nvidia/nemotron-3-ultra-550b-a55b"
    assert settings.nvidia_max_tokens == 768


def test_nvidia_adapter_requires_key_and_model() -> None:
    provider = NvidiaNimProvider(Settings(_env_file=None))
    with pytest.raises(ProviderConfigurationError):
        provider._validate_configuration()


def test_nvidia_adapter_requires_model_even_with_key() -> None:
    provider = NvidiaNimProvider(
        Settings(_env_file=None, nvidia_api_key="test", nvidia_model="")
    )
    with pytest.raises(ProviderConfigurationError, match="NVIDIA_MODEL"):
        provider._validate_configuration()


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        nvidia_api_key="mock-secret",
        nvidia_base_url="https://mock-nim.test/v1",
        nvidia_model="nvidia/nemotron-3-ultra-550b-a55b",
        nvidia_max_tokens=96,
    )


def _mock_reply(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-mock",
            "object": "chat.completion",
            "created": 1,
            "model": "nvidia/nemotron-3-ultra-550b-a55b",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": content,
                        "reasoning_content": "PRIVATE REASONING MUST NEVER ESCAPE",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 20, "completion_tokens": 12, "total_tokens": 32},
        },
    )


@pytest.mark.asyncio
async def test_nvidia_sdk_request_uses_short_nonstream_thinking_off_and_hides_reasoning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _mock_reply('{"final_response":"Resposta final curta."}')

    provider = NvidiaNimProvider(_settings(), transport=httpx.MockTransport(handler))
    result = await provider.complete("Dê uma resposta breve.")

    body = json.loads(requests[0].content)
    assert len(requests) == 1
    assert requests[0].url == "https://mock-nim.test/v1/chat/completions"
    assert requests[0].headers["authorization"] == "Bearer mock-secret"
    assert body["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
    assert body["max_tokens"] == 96
    assert body["stream"] is False
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert "response_format" not in body
    assert result.final_response == "Resposta final curta."
    assert provider.used_fallback is False
    assert provider.last_latency_ms is not None and provider.last_latency_ms >= 0
    assert provider.last_token_usage == {
        "prompt_tokens": 20,
        "completion_tokens": 12,
        "total_tokens": 32,
    }
    assert "PRIVATE REASONING" not in result.model_dump_json()
    assert "PRIVATE REASONING" not in caplog.text


@pytest.mark.parametrize("content", ["not valid JSON", "{}", '{"final_response":"   "}'])
@pytest.mark.asyncio
async def test_invalid_model_response_returns_safe_pydantic_fallback(content: str) -> None:
    provider = NvidiaNimProvider(
        _settings(), transport=httpx.MockTransport(lambda _: _mock_reply(content))
    )
    result = await provider.complete("Prompt")

    assert result.final_response == SAFE_FALLBACK
    assert provider.used_fallback is True


@pytest.mark.asyncio
async def test_nvidia_error_makes_one_attempt_and_never_logs_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(429, json={"error": {"message": "rate limited"}})

    provider = NvidiaNimProvider(_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderRequestError) as error:
        await provider.complete("Prompt")

    assert len(requests) == 1
    assert "mock-secret" not in str(error.value)
    assert "mock-secret" not in caplog.text
