from __future__ import annotations

import json

import pytest

from app.config import Settings
from app.experiments.e003_phase_b import (
    EXPERIMENT_ID,
    MAX_CALLS,
    MODEL_ID,
    NIM_BASE_URL,
    OUTPUT_TOKENS,
    query_observatory_read_only,
    render_report,
    run_e003_phase_b,
)
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.nvidia_nim import ProviderRequestError
from app.providers.mock import ScriptedMockProvider as MockProvider
from app.schemas.contracts import ModelFinalResponse


@pytest.fixture
async def store(tmp_path):
    value = await SQLiteMemoryStore.open(tmp_path / "e003-phase-b.sqlite3")
    yield value
    await value.close()


def settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "nvidia_api_key": "test-only-not-real",
        "nvidia_base_url": NIM_BASE_URL,
        "nvidia_model": MODEL_ID,
        "nvidia_max_tokens": OUTPUT_TOKENS,
        "cognition_max_cycles": 3,
    }
    values.update(overrides)
    return Settings(**values)


def choice(kind: str = "wait", parameters: dict | None = None) -> str:
    return json.dumps({
        "objective": "Explorar a clareira",
        "action": {"kind": kind, "parameters": parameters or {"ticks": 1}},
        "operational_rationale": "Ação simulada com base somente no contexto observável.",
        "hypothesis": None,
    })


@pytest.mark.asyncio
async def test_phase_b_mock_run_is_sequential_and_has_persistent_three_call_budget(store):
    provider = MockProvider([choice(), choice(), choice()])
    result = await run_e003_phase_b(store, settings(), provider=provider)

    assert provider.calls == len(result.cycles) == MAX_CALLS
    assert result.experiment_id == EXPERIMENT_ID
    assert {cycle.experiment_id for cycle in result.cycles} == {EXPERIMENT_ID}
    assert {cycle.provider_id for cycle in result.cycles} == {provider.provider_id}
    assert result.budget["calls_reserved"] == MAX_CALLS
    assert result.budget["remaining"] == 0
    assert [attempt["ordinal"] for attempt in result.budget["attempts"]] == [1, 2, 3]
    assert result.observatory_cycles == 0
    assert await query_observatory_read_only(store, result.session_id) == 3
    report = render_report(result)
    assert "mock.scripted" in report
    assert "reasoning_content" not in report
    assert "test-only-not-real" not in report


@pytest.mark.asyncio
async def test_unavailable_action_consumes_one_and_stops_without_replan_or_retry(store):
    provider = MockProvider([
        choice("inspect", {"target": {"object_id": "stone-01"}}),
        choice(), choice(),
    ])
    result = await run_e003_phase_b(store, settings(), provider=provider)
    assert result.status == "stopped"
    assert result.stop_reason == "action_rejected_no_replanning"
    assert provider.calls == result.budget["calls_reserved"] == 1
    assert len(result.cycles) == 1
    assert result.cycles[0].action_id is None
    assert result.cycles[0].result_status == "rejected"
    assert result.budget["remaining"] == 2


@pytest.mark.asyncio
async def test_provider_failure_consumes_attempt_and_executes_no_fallback(store):
    provider = MockProvider([ProviderRequestError("simulated timeout"), choice()])
    result = await run_e003_phase_b(store, settings(), provider=provider)
    assert result.status == "aborted"
    assert result.stop_reason == "provider_error"
    assert provider.calls == result.budget["calls_reserved"] == 1
    assert result.cycles[0].status == "provider_error"
    assert result.cycles[0].action_id is None
    assert result.budget["attempts"][0]["outcome"] == "failed"


@pytest.mark.asyncio
async def test_invalid_configuration_is_rejected_before_budget_or_provider_call(store):
    provider = MockProvider([choice()])
    with pytest.raises(ValueError, match="384 tokens"):
        await run_e003_phase_b(store, settings(nvidia_max_tokens=512), provider=provider)
    assert provider.calls == 0
    with pytest.raises(MemoryStoreError):
        await store.call_budget_state(EXPERIMENT_ID)


@pytest.mark.asyncio
async def test_experiment_budget_and_session_cannot_be_reused(store):
    provider = MockProvider([choice(), choice(), choice()])
    await run_e003_phase_b(store, settings(), provider=provider)
    with pytest.raises(MemoryStoreError):
        await run_e003_phase_b(store, settings(), provider=provider)
    assert provider.calls == MAX_CALLS

