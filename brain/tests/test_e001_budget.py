from __future__ import annotations

import asyncio
import json

import pytest

from app.config import Settings
from app.experiments.e001 import run_e001
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.budget import BudgetedAIProvider
from app.providers.nvidia_nim import ProviderRequestError
from app.providers.mock import ScriptedMockProvider as MockProvider
from app.schemas.contracts import ModelFinalResponse


def choice(kind="wait", parameters=None):
    return json.dumps({
        "objective": "Explorar a clareira", "action": {"kind": kind, "parameters": parameters or {}},
        "operational_rationale": "A escolha usa apenas dados perceptíveis.",
    })


@pytest.fixture
async def store(tmp_path):
    db = await SQLiteMemoryStore.open(tmp_path / "e001.sqlite3")
    yield db
    await db.close()


@pytest.mark.asyncio
async def test_persistent_budget_allows_three_attempts_and_rejects_fourth(store):
    await store.create_call_budget("E-001", max_calls=3)
    fake = MockProvider(["ok"] * 3)
    provider = BudgetedAIProvider(fake, store, "E-001")
    for _ in range(3):
        await provider.complete("mock prompt")
    with pytest.raises(MemoryStoreError, match="exhausted"):
        await provider.complete("must not reach provider")
    state = await store.call_budget_state("E-001")
    assert fake.calls == state["calls_reserved"] == 3
    assert state["remaining"] == 0
    assert [attempt["outcome"] for attempt in state["attempts"]] == ["succeeded"] * 3


@pytest.mark.asyncio
async def test_provider_error_consumes_reserved_attempt(store):
    await store.create_call_budget("E-001", max_calls=3)
    fake = MockProvider([ProviderRequestError("timeout"), "ok"])
    provider = BudgetedAIProvider(fake, store, "E-001")
    with pytest.raises(ProviderRequestError):
        await provider.complete("first")
    await provider.complete("second")
    state = await store.call_budget_state("E-001")
    assert state["calls_reserved"] == 2
    assert state["remaining"] == 1
    assert [a["outcome"] for a in state["attempts"]] == ["failed", "succeeded"]


@pytest.mark.asyncio
async def test_concurrent_reservations_cannot_exceed_three(store):
    await store.create_call_budget("E-001", max_calls=3)

    async def reserve():
        try:
            return await store.reserve_call("E-001")
        except MemoryStoreError:
            return None

    results = await asyncio.gather(*(reserve() for _ in range(8)))
    assert sorted(value for value in results if value is not None) == [1, 2, 3]
    state = await store.call_budget_state("E-001")
    assert state["calls_reserved"] == 3


@pytest.mark.asyncio
async def test_separate_sqlite_connections_cannot_reserve_the_last_call_twice(tmp_path):
    path = tmp_path / "cross-connection-budget.sqlite3"
    session_id = "c" * 32
    first = await SQLiteMemoryStore.open(path, session_id=session_id)
    second = await SQLiteMemoryStore.open(path, session_id=session_id)
    try:
        await first.create_call_budget("LAST-CALL", max_calls=1)
        results = await asyncio.gather(
            first.reserve_call("LAST-CALL"),
            second.reserve_call("LAST-CALL"),
            return_exceptions=True,
        )
        assert sum(isinstance(result, int) and not isinstance(result, bool) for result in results) == 1
        assert sum(isinstance(result, MemoryStoreError) for result in results) == 1
        state = await first.call_budget_state("LAST-CALL")
        assert state["calls_reserved"] == 1
        assert len(state["attempts"]) == 1
    finally:
        await asyncio.gather(first.close(), second.close())


@pytest.mark.asyncio
async def test_e001_stops_after_rejected_action_without_replanning(store):
    fake = MockProvider([choice("inspect", {"target": {"object_id": "does-not-exist"}})])
    settings = Settings(_env_file=None, cognition_max_cycles=5)
    result = await run_e001(store, settings, provider=fake)
    assert result.status == "stopped"
    assert result.stop_reason == "action_rejected_no_replanning"
    assert len(result.cycles) == 1
    assert fake.calls == result.budget["calls_reserved"] == 1
    assert result.cycles[0].result_status == "rejected"


@pytest.mark.asyncio
async def test_e001_invalid_response_consumes_one_call_and_executes_no_action(store):
    fake = MockProvider(["not cognitive JSON"])
    result = await run_e001(store, Settings(_env_file=None), provider=fake)
    assert result.status == "aborted"
    assert result.stop_reason == "invalid_model_response"
    assert len(result.cycles) == 1
    assert result.cycles[0].action_id is None
    assert result.cycles[0].result_status is None
    assert fake.calls == result.budget["calls_reserved"] == 1
    assert result.budget["attempts"][0]["outcome"] == "invalid_response"


@pytest.mark.asyncio
async def test_e001_provider_failure_consumes_attempt_and_stops_without_action(store):
    fake = MockProvider([ProviderRequestError("network timeout")])
    result = await run_e001(store, Settings(_env_file=None), provider=fake)
    assert result.status == "aborted"
    assert result.stop_reason == "provider_error"
    assert result.cycles[0].action_id is None
    assert result.cycles[0].result_status is None
    assert fake.calls == result.budget["calls_reserved"] == 1
    assert result.budget["attempts"][0]["outcome"] == "failed"


@pytest.mark.asyncio
async def test_experiment_identifier_cannot_be_reused_after_interruption(store):
    await store.create_call_budget("E-001", max_calls=3)
    with pytest.raises(MemoryStoreError):
        await store.create_call_budget("E-001", max_calls=3)
