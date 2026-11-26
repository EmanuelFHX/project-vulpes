from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.routes import router
from app.config import Settings
from app.experiments.e002 import EXPERIMENT_ID, render_report, run_e002
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.mock import ScriptedMockProvider as MockProvider
from app.schemas.contracts import ModelFinalResponse


def decision(action: str = "wait") -> str:
    return json.dumps({
        "objective": "Explorar o entorno",
        "action": {"kind": action, "parameters": {"ticks": 1} if action == "wait" else {}},
        "operational_rationale": "A ação foi escolhida com base na percepção disponível.",
        "hypothesis": None,
    })


@pytest.fixture
async def store(tmp_path):
    db = await SQLiteMemoryStore.open(tmp_path / "e002.sqlite3")
    yield db
    await db.close()


def settings() -> Settings:
    return Settings(
        _env_file=None, nvidia_model="nvidia/nemotron-3-ultra-550b-a55b",
        nvidia_base_url="https://integrate.api.nvidia.com/v1", nvidia_max_tokens=384,
    )


@pytest.mark.asyncio
async def test_e002_runs_sequentially_with_persistent_hard_cap(store):
    provider = MockProvider([decision(), decision(), decision()])
    result = await run_e002(store, settings(), provider=provider)
    assert result.status == "completed"
    assert len(result.cycles) == provider.calls == 3
    budget = await store.call_budget_state(EXPERIMENT_ID)
    assert budget["calls_reserved"] == 3
    assert budget["remaining"] == 0
    assert [attempt["ordinal"] for attempt in budget["attempts"]] == [1, 2, 3]
    assert result.cycles[1].memories_used
    assert all(item["session_id"] == result.session_id for item in result.cycles[1].memory_context)
    assert any(item["memory_type"] == "episodic" for item in result.cycles[1].memory_context)
    with pytest.raises(MemoryStoreError):
        await run_e002(store, settings(), provider=MockProvider([decision()]))


@pytest.mark.asyncio
async def test_e002_stops_at_invalid_decision_without_fallback_or_retry(store):
    provider = MockProvider(["not JSON", decision(), decision()])
    result = await run_e002(store, settings(), provider=provider)
    assert result.status == "aborted"
    assert result.stop_reason == "invalid_model_response"
    assert provider.calls == result.budget["calls_reserved"] == 1
    assert len(result.cycles) == 1
    assert result.cycles[0].action_id is None


@pytest.mark.asyncio
async def test_e002_observatory_route_reads_budget(store):
    result = await run_e002(store, settings(), provider=MockProvider([decision("teleport")]))
    app = FastAPI()
    app.include_router(router)
    app.state.experiments = SimpleNamespace(runtime=SimpleNamespace(memory=store))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/observatory/experiments/{EXPERIMENT_ID}")
    assert response.status_code == 200
    assert response.json()["session_id"] == result.session_id
    assert response.json()["calls_reserved"] == 1
    report = render_report(result)
    assert "Preencher com" not in report
    assert "## Hipóteses registradas" in report
