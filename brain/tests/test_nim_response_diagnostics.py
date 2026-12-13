import json
import asyncio

import httpx
import pytest
from openai import APITimeoutError, InternalServerError
from pydantic import ValidationError

from app.cognition.models import CognitiveDecision
from app.config import Settings
from app.memory.sqlite_store import SQLiteMemoryStore
from app.providers.budget import BudgetedAIProvider
from app.providers.nvidia_nim import NvidiaNimProvider, ProviderRequestError


def settings(limit: int = 384) -> Settings:
    return Settings(
        _env_file=None, nvidia_api_key="mock-key", nvidia_model="mock/model",
        nvidia_base_url="https://mock.test/v1", nvidia_max_tokens=limit,
        nvidia_timeout_seconds=1,
    )


def reply(content: str | None, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(200, json={
        "id": "mock", "object": "chat.completion", "created": 1, "model": "mock/model",
        "choices": [{"index": 0, "finish_reason": finish_reason, "message": {
            "role": "assistant", "content": content,
            "reasoning_content": "DO NOT STORE OR EXPOSE THIS",
        }}],
        "usage": {"prompt_tokens": 21, "completion_tokens": 34, "total_tokens": 55},
    })


DECISION = {
    "objective": "Investigar referência visível",
    "action": {"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}},
    "operational_rationale": "A referência está no campo perceptivo.",
    "hypothesis": None,
}


async def invoke(content: str, *, finish: str = "stop", limit: int = 384):
    calls = []
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        return reply(content, finish)
    provider = NvidiaNimProvider(
        settings(limit), transport=httpx.MockTransport(handler)
    )
    result = await asyncio.wait_for(
        provider.complete("Contrato: " + json.dumps(DECISION)), timeout=2
    )
    return provider, result, calls


@pytest.mark.asyncio
async def test_direct_decision_json_and_stop_metadata():
    content = json.dumps(DECISION)
    provider, result, requests = await invoke(content, finish="stop", limit=384)
    assert CognitiveDecision.model_validate_json(result.final_response).action.kind == "inspect"
    assert provider.last_finish_reason == "stop"
    assert provider.last_response_length == len(content)
    assert provider.last_token_usage == {"prompt_tokens": 21, "completion_tokens": 34, "total_tokens": 55}
    assert requests[0]["max_tokens"] == 384
    assert requests[0]["stream"] is False


@pytest.mark.asyncio
async def test_compact_strategy_contract_is_accepted_without_action_or_plan():
    content = json.dumps({
        "strategy": "explore", "direction_degrees": 0,
        "declared_intention": "Quero conhecer melhor o entorno.",
    })
    provider, result, _ = await invoke(content)
    decision = CognitiveDecision.model_validate_json(result.final_response)
    assert decision.strategy == "explore"
    assert decision.action is None
    assert decision.plan is None
    assert provider.last_validation_error_type is None


@pytest.mark.asyncio
async def test_nim_parser_preserves_flat_multi_action_plan_emitted_shape():
    emitted = {
        "objective": "Explorar o entorno perceptível",
        "declared_intention": "Quero observar melhor esta região.",
        "action": {"kind": "observe", "parameters": {"heading_degrees": -45}},
        "operational_rationale": "A área ainda não foi observada.",
        "plan": [
            {"kind": "observe", "parameters": {"heading_degrees": -45}},
            {"kind": "observe", "parameters": {"heading_degrees": -90}},
        ],
    }
    provider, result, _ = await invoke(json.dumps(emitted))
    decision = CognitiveDecision.model_validate_json(result.final_response)
    assert [step.action.kind for step in decision.plan] == ["observe", "observe"]
    assert [step.action.parameters["heading_degrees"] for step in decision.plan] == [-45, -90]
    assert provider.last_validation_error_type is None


@pytest.mark.parametrize("limit", [128, 384, 512])
@pytest.mark.asyncio
async def test_output_limits_are_configurable_with_mocks(limit):
    _, _, requests = await invoke(json.dumps(DECISION), limit=limit)
    assert requests[0]["max_tokens"] == limit


@pytest.mark.parametrize("content", [
    '{"objective":"unfinished"',
    '{"action":{}}',
    json.dumps({**DECISION, "objective": 22}),
    "",
    "```json\n" + json.dumps(DECISION) + "\n```",
])
@pytest.mark.asyncio
async def test_invalid_and_unsafe_decisions_do_not_become_valid_contracts(content):
    provider, result, _ = await invoke(content)
    with pytest.raises(ValidationError):
        CognitiveDecision.model_validate_json(result.final_response)
    assert provider.last_response_length == len(content)
    assert "DO NOT STORE" not in result.model_dump_json()


@pytest.mark.asyncio
async def test_unknown_action_remains_a_decision_for_environmental_rejection():
    provider, result, _ = await invoke(json.dumps({
        **DECISION, "action": {"kind": "teleport", "parameters": {}},
    }))
    decision = CognitiveDecision.model_validate_json(result.final_response)
    assert decision.action.kind == "teleport"
    assert provider.used_fallback is False


@pytest.mark.asyncio
async def test_finish_reason_length_is_classified_as_truncation():
    provider, result, _ = await invoke(json.dumps(DECISION), finish="length", limit=128)
    assert provider.last_finish_reason == "length"
    assert provider.last_validation_error_type == "ResponseTruncated"
    with pytest.raises(ValidationError):
        CognitiveDecision.model_validate_json(result.final_response)


@pytest.mark.asyncio
async def test_reasoning_only_message_is_empty_final_and_never_exposed():
    calls = []
    provider = NvidiaNimProvider(
        settings(), transport=httpx.MockTransport(
            lambda request: (calls.append(request), reply(None))[1],
        ),
    )
    result = await provider.complete("offline diagnostic")
    assert provider.last_validation_error_type == "EmptyFinalResponse"
    assert provider.last_reasoning_content_present is True
    assert "DO NOT STORE" not in result.model_dump_json()


@pytest.mark.asyncio
async def test_provider_diagnostics_distinguish_json_and_missing_fields():
    for content, expected in [
        ("{", "InvalidJSON"),
        (json.dumps({"objective": "x"}), "MissingRequiredDecisionFields"),
    ]:
        provider, _, _ = await invoke(content)
        assert provider.last_validation_error_type == expected


@pytest.mark.asyncio
async def test_invalid_final_excerpt_is_capped_and_redacts_secrets_and_private_fields():
    content = json.dumps({
        "objective": "unfinished", "api_key": "mock-key",
        "metadata": {"reasoning_content": "private reasoning must not persist"},
    })
    provider, _, _ = await invoke(content)
    excerpt = provider.last_sanitized_final_response_excerpt
    assert excerpt is not None and len(excerpt) <= 256
    assert "mock-key" not in excerpt
    assert "private reasoning" not in excerpt
    assert "reasoning_content" not in excerpt

    provider, _, _ = await invoke('{"reasoning_content":"private truncated secret')
    excerpt = provider.last_sanitized_final_response_excerpt
    assert excerpt is not None
    assert "private truncated secret" not in excerpt


@pytest.mark.asyncio
async def test_legacy_envelope_remains_compatible():
    provider, result, _ = await invoke(json.dumps({"final_response": json.dumps(DECISION)}))
    assert CognitiveDecision.model_validate_json(result.final_response)
    assert provider.used_fallback is False


@pytest.mark.asyncio
async def test_http_error_is_single_attempt_and_records_error_category():
    requests = []
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(503, request=request, json={"error": {"message": "secret"}})
    provider = NvidiaNimProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderRequestError):
        await provider.complete("prompt")
    assert len(requests) == 1
    assert provider.last_error_type == "InternalServerError"


@pytest.mark.asyncio
async def test_timeout_is_single_attempt():
    requests = []
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ReadTimeout("offline timeout", request=request)
    provider = NvidiaNimProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderRequestError):
        await provider.complete("prompt")
    assert len(requests) == 1
    assert provider.last_error_type == "APITimeoutError"
    assert provider.last_error_stage == "read"


@pytest.mark.asyncio
async def test_connect_timeout_is_classified_without_retry():
    requests = []
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ConnectTimeout("offline connect timeout", request=request)
    provider = NvidiaNimProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderRequestError):
        await provider.complete("prompt")
    assert len(requests) == 1
    assert provider.last_error_type == "APITimeoutError"
    assert provider.last_error_stage == "connect"


@pytest.mark.asyncio
async def test_validation_metadata_is_persisted_without_raw_text_or_reasoning(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "diagnostics.sqlite3")
    try:
        await store.create_call_budget("diagnostic", max_calls=1)
        await store.reserve_call("diagnostic", cycle_id="cycle-1")
        provider, _, _ = await invoke('{"objective":"unfinished"', finish="length")
        await store.finish_call_attempt(
            "diagnostic", 1, outcome="invalid_response", latency_ms=provider.last_latency_ms,
            usage=provider.last_token_usage, finish_reason=provider.last_finish_reason,
            validation_error_type=provider.last_validation_error_type,
            validation_fields=provider.last_validation_fields,
            response_length=provider.last_response_length, error_type=provider.last_error_type,
        )
        attempt = (await store.call_budget_state("diagnostic"))["attempts"][0]
        assert attempt["finish_reason"] == "length"
        assert attempt["completion_tokens"] == 34
        assert attempt["response_length"] == len('{"objective":"unfinished"')
        assert attempt["validation_error_type"] == "ResponseTruncated"
        assert "raw" not in json.dumps(attempt).lower()
        assert "DO NOT STORE" not in json.dumps(attempt)
    finally:
        await store.close()
