"""Adaptador NVIDIA NIM por meio do SDK OpenAI, sem expor raciocínio interno."""

import json
import logging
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
    "Responda somente com um objeto JSON válido, sem bloco Markdown, seguindo exatamente o "
    "contrato indicado pelo usuário. Não inclua texto antes/depois do JSON, raciocínio interno "
    "ou reasoning_content."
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
        self.last_error_type: str | None = None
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
        self.last_error_type = None
        self.used_fallback = False
        api_key = self._settings.nvidia_api_key
        assert api_key is not None  # Garantido por _validate_configuration.

        http_client = httpx.AsyncClient(
            transport=self._test_transport,
            timeout=self._settings.nvidia_timeout_seconds,
            follow_redirects=False,
            trust_env=False,
        )
        client = AsyncOpenAI(
            api_key=api_key.get_secret_value(),
            base_url=self._base_url,
            timeout=self._settings.nvidia_timeout_seconds,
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
                content = completion.choices[0].message.content
                if not isinstance(content, str):
                    self.last_validation_error_type = "empty_or_non_text_response"
                    return self._fallback()
                self.last_response_length = len(content)
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    raise ValueError("top_level_json_must_be_object")
                # Accept the legacy envelope and the direct cognitive-decision object.
                if "final_response" in parsed:
                    value = parsed["final_response"]
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError("legacy_envelope_final_response_invalid")
                    final_text = value
                elif {"objective", "action", "operational_rationale"}.issubset(parsed):
                    final_text = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
                else:
                    self.last_validation_error_type = "MissingDecisionFields"
                    self.last_validation_fields = sorted(
                        {"objective", "action", "operational_rationale"} - parsed.keys()
                    )
                    return self._fallback()
                return ModelFinalResponse(final_response=final_text)
            except (IndexError, TypeError, ValidationError, json.JSONDecodeError, ValueError) as exc:
                self.last_validation_error_type = type(exc).__name__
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

    def validate_configuration(self) -> None:
        """Performs a no-network preflight without returning credential contents."""
        self._validate_configuration()

    def _fallback(self) -> ModelFinalResponse:
        # Não registra nem inclui em erros a resposta inválida do modelo.
        self.used_fallback = True
        return ModelFinalResponse(final_response=SAFE_FALLBACK)
