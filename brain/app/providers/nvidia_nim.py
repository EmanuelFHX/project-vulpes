"""Adaptador NVIDIA NIM por meio do SDK OpenAI, sem expor raciocínio interno."""

import json
import logging
import re
from time import perf_counter

import httpx
from openai import AsyncOpenAI, OpenAIError
from pydantic import ValidationError

from app.config import Settings
from app.providers.admission import require_provider_admission
from app.providers.endpoints import canonicalize_nvidia_endpoint
from app.schemas.contracts import ModelFinalResponse

logger = logging.getLogger(__name__)

SAFE_FALLBACK = "Resposta indisponível ou inválida; nenhuma ação deve ser executada."
_OUTPUT_INSTRUCTIONS = (
    "Responda somente com um objeto JSON compacto, sem Markdown ou texto externo. Não inclua "
    "raciocínio interno nem reasoning_content. Use apenas os campos obrigatórios do contrato "
    "quando campos opcionais puderem ser omitidos."
)


class ProviderConfigurationError(RuntimeError):
    """Configuração necessária do provedor ausente."""


class ProviderRequestError(RuntimeError):
    """Falha ao comunicar com NVIDIA NIM, sem expor credenciais ou payloads."""


class NvidiaNimProvider:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if transport is not None and type(transport) is not httpx.MockTransport:
            raise ProviderConfigurationError(
                "Only an exact httpx.MockTransport is accepted for offline tests."
            )
        self._settings = settings
        self._test_transport = transport
        self._model = settings.nvidia_model
        self._base_url = canonicalize_nvidia_endpoint(
            settings.nvidia_base_url, allow_test_transport=transport is not None
        )
        self.last_latency_ms: float | None = None
        self.last_token_usage: dict[str, int | None] | None = None
        self.last_finish_reason: str | None = None
        self.last_validation_error_type: str | None = None
        self.last_validation_fields: list[str] = []
        self.last_response_length: int | None = None
        self.last_reasoning_content_present: bool | None = None
        self.last_sanitized_final_response_excerpt: str | None = None
        self.last_error_type: str | None = None
        self.last_error_stage: str | None = None
        self.used_fallback = False

    async def complete(self, prompt: str) -> ModelFinalResponse:
        if self._test_transport is None:
            require_provider_admission(model=self._model, base_url=self._base_url)
        self._validate_configuration()
        self.last_latency_ms = None
        self.last_token_usage = None
        self.last_finish_reason = None
        self.last_validation_error_type = None
        self.last_validation_fields = []
        self.last_response_length = None
        self.last_reasoning_content_present = None
        self.last_sanitized_final_response_excerpt = None
        self.last_error_type = None
        self.last_error_stage = None
        self.used_fallback = False
        api_key = self._settings.nvidia_api_key
        assert api_key is not None  # Garantido por _validate_configuration.

        timeout = self.request_timeout_seconds
        http_timeout = httpx.Timeout(timeout, connect=min(timeout, 10.0))
        http_client = httpx.AsyncClient(
            transport=self._test_transport,
            timeout=http_timeout,
            follow_redirects=False,
            trust_env=False,
        )
        client = AsyncOpenAI(
            api_key=api_key.get_secret_value(),
            base_url=self._base_url,
            timeout=http_timeout,
            max_retries=0,
            http_client=http_client,
        )
        started_at = perf_counter()
        try:
            try:
                completion = await client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": _OUTPUT_INSTRUCTIONS},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=self._settings.nvidia_max_tokens,
                    stream=False,
                    extra_body={"chat_template_kwargs": {"enable_thinking": False}},
                )
            except OpenAIError as exc:
                self.last_error_type = type(exc).__name__
                cause = exc.__cause__ or exc.__context__
                while cause is not None:
                    if isinstance(cause, httpx.ConnectTimeout):
                        self.last_error_stage = "connect"
                    elif isinstance(cause, httpx.ReadTimeout):
                        self.last_error_stage = "read"
                    elif isinstance(cause, httpx.WriteTimeout):
                        self.last_error_stage = "write"
                    elif isinstance(cause, httpx.PoolTimeout):
                        self.last_error_stage = "pool"
                    if self.last_error_stage is not None:
                        break
                    cause = cause.__cause__ or cause.__context__
                logger.warning("Falha NVIDIA NIM (tipo=%s).", type(exc).__name__)
                raise ProviderRequestError("A requisição ao NVIDIA NIM falhou.") from None
            finally:
                self.last_latency_ms = (perf_counter() - started_at) * 1000

            self.last_finish_reason = completion.choices[0].finish_reason if completion.choices else None
            usage = completion.usage
            if usage is not None:
                self.last_token_usage = {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": usage.total_tokens,
                }

            try:
                message = completion.choices[0].message
                reasoning = getattr(message, "reasoning_content", None)
                self.last_reasoning_content_present = bool(reasoning.strip()) if isinstance(reasoning, str) else False
                content = message.content
                self.last_response_length = len(content) if isinstance(content, str) else None
                self.last_sanitized_final_response_excerpt = _sanitize_final_excerpt(
                    content, self._settings.nvidia_api_key.get_secret_value()
                    if self._settings.nvidia_api_key is not None else None,
                ) if isinstance(content, str) else None
                if self.last_finish_reason == "length":
                    self.last_validation_error_type = "ResponseTruncated"
                    return self._fallback()
                if not isinstance(content, str):
                    self.last_validation_error_type = "EmptyFinalResponse"
                    return self._fallback()
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    self.last_validation_error_type = "InvalidJSONTopLevel"
                    return self._fallback()
                # Accept the legacy envelope and the direct cognitive-decision object.
                if "final_response" in parsed:
                    value = parsed["final_response"]
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError("legacy_envelope_final_response_invalid")
                    final_text = value
                elif ("strategy" in parsed or
                      {"objective", "action", "operational_rationale"}.issubset(parsed)):
                    final_text = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                else:
                    self.last_validation_error_type = "MissingRequiredDecisionFields"
                    self.last_validation_fields = sorted(
                        {"objective", "action", "operational_rationale"} - parsed.keys()
                    )
                    return self._fallback()
                return ModelFinalResponse(final_response=final_text)
            except (IndexError, TypeError, ValidationError, json.JSONDecodeError, ValueError) as exc:
                self.last_validation_error_type = (
                    "InvalidJSON" if isinstance(exc, json.JSONDecodeError)
                    else "InvalidProviderEnvelope" if isinstance(exc, ValueError)
                    else "InvalidProviderResponse"
                )
                if isinstance(exc, ValidationError):
                    self.last_validation_fields = sorted({
                        ".".join(str(part) for part in item.get("loc", ()))[:120]
                        for item in exc.errors(include_url=False)
                    })[:16]
                return self._fallback()
        finally:
            await client.close()

    def _validate_configuration(self) -> None:
        key = self._settings.nvidia_api_key
        if key is None or not key.get_secret_value():
            raise ProviderConfigurationError("NVIDIA_API_KEY não está configurada.")
        if not self._model:
            raise ProviderConfigurationError("NVIDIA_MODEL não está configurado.")

    @property
    def model(self) -> str:
        return self._model

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def request_timeout_seconds(self) -> float:
        return self._settings.nvidia_timeout_seconds

    def validate_configuration(self) -> None:
        """Performs a no-network preflight without returning credential contents."""
        self._validate_configuration()

    def _fallback(self) -> ModelFinalResponse:
        # Não registra nem inclui em erros a resposta inválida do modelo.
        self.used_fallback = True
        return ModelFinalResponse(final_response=SAFE_FALLBACK)


def _sanitize_final_excerpt(content: str, api_key: str | None) -> str:
    """Keep a small final-channel excerpt for invalid-response diagnosis only."""
    try:
        value = json.loads(content)
        if isinstance(value, dict):
            private_fields = {"reasoning_content", "analysis", "chain_of_thought", "private_reasoning"}

            def strip_private(item: object) -> object:
                if isinstance(item, dict):
                    return {key: strip_private(child) for key, child in item.items()
                            if key.lower() not in private_fields}
                if isinstance(item, list):
                    return [strip_private(child) for child in item]
                return item

            value = strip_private(value)
            content = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (json.JSONDecodeError, TypeError):
        pass
    content = re.sub(
        r"(?is)([\"']?(?:reasoning_content|reasoning|analysis|chain_of_thought|private_reasoning)[\"']?\s*:\s*)"
        r"(?:\"(?:\\.|[^\"])*\"?|'(?:\\.|[^'])*'?|[^,}]+)",
        r"\1[redacted]", content,
    )
    content = re.sub(
        r"(?i)((?:authorization|api[_ -]?key)\s*[:=]\s*[\"']?)[^,\s\"'}]+",
        r"\1[redacted]", content,
    )
    content = re.sub(r"(?i)bearer\s+[^\s,\"']+", "Bearer [redacted]", content)
    content = re.sub(r"nvapi-[A-Za-z0-9_-]+", "[redacted]", content)
    if api_key:
        content = content.replace(api_key, "[redacted]")
    return content[:2048]
