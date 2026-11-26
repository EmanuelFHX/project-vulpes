from __future__ import annotations

import asyncio
import json

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.routes import router
from app.cognition.controller import ExperimentController
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.nvidia_nim import ProviderRequestError
from app.schemas.contracts import ModelFinalResponse
from app.simulation.world import create_experimental_clearing


def choice(kind: str, parameters: dict | None = None) -> str:
    return json.dumps({
        "objective": "Explorar a clareira", "action": {"kind": kind, "parameters": parameters or {}},
        "operational_rationale": "Escolha determinada pelos dados visíveis.",
    })


class ScriptedProvider:
    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = responses
        self.calls = 0
        self.active = 0
        self.max_active = 0
        self.last_latency_ms = 12.0
        self.last_token_usage = {"prompt_tokens": 18, "completion_tokens": 13, "total_tokens": 31}

    async def complete(self, prompt: str) -> ModelFinalResponse:
        self.calls += 1
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0)
        self.active -= 1
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return ModelFinalResponse(final_response=value)


@pytest.fixture
async def memory(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "rap006.sqlite3")
    yield store
    await store.close()


def runtime(memory, provider, *, settings=None, world=None):
    return CognitiveOrchestrator(
        world or create_experimental_clearing(), memory, provider,
        settings or Settings(_env_file=None, cognition_max_cycles=5),
    )


@pytest.mark.asyncio
async def test_action_and_final_cycle_commit_atomically(memory):
    agent = runtime(memory, ScriptedProvider([choice("wait")]))
    cycle = await agent.run_manual()
    assert cycle.status == "completed"
    row = await memory._fetchone(
        "SELECT cycle_id FROM action_events WHERE action_id=?", (str(cycle.action_id),)
    )
    assert row["cycle_id"] == str(cycle.cycle_id)
    stored = await memory.cognitive_cycle(str(cycle.cycle_id))
    assert stored.result_status == "succeeded"
    assert stored.perception.visible_objects == cycle.perception.visible_objects
    assert stored.result_perception is not None
    metrics = await memory.cognitive_metrics()
    assert metrics["average_latency_ms"] == 12.0
    assert metrics["total_tokens"] == 31


@pytest.mark.asyncio
async def test_intent_persist_failure_happens_before_world_action(memory, monkeypatch):
    agent = runtime(memory, ScriptedProvider([choice("wait")]))
    original = memory.save_cognitive_cycle

    async def fail_intent(record):
        if record.status == "execution_started":
            raise MemoryStoreError("simulated commit failure")
        await original(record)

    monkeypatch.setattr(memory, "save_cognitive_cycle", fail_intent)
    with pytest.raises(MemoryStoreError):
        await agent.run_manual()
    assert agent.world.tick == 0
    assert await memory._fetchone("SELECT 1 FROM action_events LIMIT 1", ()) is None


@pytest.mark.asyncio
async def test_result_commit_failure_marks_intent_and_never_replays(memory):
    agent = runtime(memory, ScriptedProvider([choice("wait"), choice("wait")]))
    await memory._db.execute("""CREATE TRIGGER fail_cycle_result BEFORE INSERT ON action_events
        BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
    with pytest.raises(MemoryStoreError):
        await agent.run_manual()
    assert agent.world.tick == 1
    intent = await memory._fetchone(
        "SELECT cycle_id,status FROM cognitive_cycles ORDER BY started_at DESC LIMIT 1", ()
    )
    assert intent["status"] == "execution_started"
    assert await memory._fetchone("SELECT 1 FROM action_events LIMIT 1", ()) is None
    with pytest.raises(MemoryStoreError, match="restart/recovery"):
        await agent.run_manual()
    assert agent.world.tick == 1


@pytest.mark.asyncio
async def test_recovery_marks_prior_ambiguous_cycle_interrupted(tmp_path):
    path = tmp_path / "recovery.sqlite3"
    memory = await SQLiteMemoryStore.open(path)
    # Persist an execution intent directly, modeling restart between intent and result.
    world = create_experimental_clearing()
    from app.cognition.models import CycleRecord
    state = world.perceive()
    intent = CycleRecord(
        agent_id=memory.agent_id, session_id=memory.session_id, status="execution_started",
        perception_tick=state.tick, perception=state, action_kind="wait",
    )
    await memory.save_cognitive_cycle(intent)
    old_session = memory.session_id
    await memory.close()
    reopened = await SQLiteMemoryStore.open(path)
    assert reopened.session_id != old_session
    assert await reopened.recover_interrupted_cycles() == 1
    recovered = await reopened.cognitive_cycle(str(intent.cycle_id))
    assert recovered.status == "interrupted"
    await reopened.close()


@pytest.mark.asyncio
async def test_same_idempotency_key_returns_saved_cycle_without_action(memory):
    provider = ScriptedProvider([choice("wait")])
    agent = runtime(memory, provider)
    first = await agent.run_manual("request-123")
    second = await agent.run_manual("request-123")
    assert second.cycle_id == first.cycle_id
    assert provider.calls == 1
    assert agent.world.tick == 1


@pytest.mark.asyncio
async def test_cycle_history_pagination_and_agent_isolation(memory, tmp_path):
    first = runtime(memory, ScriptedProvider([choice("wait"), choice("wait")]))
    await first.run_manual()
    await first.run_manual()
    page_one = await memory.list_cognitive_cycles(limit=1, offset=0)
    page_two = await memory.list_cognitive_cycles(limit=1, offset=1)
    assert len(page_one) == len(page_two) == 1
    assert page_one[0].cycle_id != page_two[0].cycle_id
    other = await SQLiteMemoryStore.open(tmp_path / "rap006.sqlite3", agent_id="fox-other")
    assert await other.list_cognitive_cycles() == []
    assert await other.list_hypotheses() == []
    await other.close()


@pytest.mark.asyncio
async def test_limited_run_can_stop_at_cycle_boundary(tmp_path):
    started, release = asyncio.Event(), asyncio.Event()

    class BlockingProvider(ScriptedProvider):
        async def complete(self, prompt: str) -> ModelFinalResponse:
            self.calls += 1
            started.set()
            await release.wait()
            return ModelFinalResponse(final_response=choice("wait"))

    memory = await SQLiteMemoryStore.open(tmp_path / "cancel.sqlite3")
    controller = ExperimentController(Settings(_env_file=None, cognition_max_cycles=5), memory)
    provider = BlockingProvider([])
    controller.runtime.provider = provider
    job = controller.start_limited_run(5)
    await started.wait()
    controller.stop_run(job.job_id)
    release.set()
    assert controller._job_task is not None
    await controller._job_task
    final = controller.job_state(job.job_id)
    assert final.status == "stopped"
    assert final.completed_cycles == 1
    assert provider.calls == 1
    await controller.close()


@pytest.mark.asyncio
async def test_concurrent_calls_serialize_world_mutations(memory):
    provider = ScriptedProvider([choice("wait"), choice("wait")])
    agent = runtime(memory, provider)
    one, two = await asyncio.gather(agent.run_manual(), agent.run_manual())
    assert one.cycle_id != two.cycle_id
    assert provider.max_active == 1
    assert agent.world.tick == 2


@pytest.mark.asyncio
async def test_deterministic_exploration_discovers_progressively(memory):
    provider = ScriptedProvider([
        choice("approach", {"target": {"object_id": "stone-01"}}),
        choice("inspect", {"target": {"object_id": "stone-01"}}),
    ])
    agent = runtime(memory, provider)
    cycles = await agent.run_limited(2)
    assert [cycle.action_kind for cycle in cycles] == ["approach", "inspect"]
    assert cycles[1].discoveries
    stored = await memory.discoveries_for_object("stone-01")
    assert len(stored) == 1


@pytest.mark.asyncio
async def test_failure_before_provider_action_is_recorded_and_safe(memory):
    agent = runtime(memory, ScriptedProvider([ProviderRequestError("offline")]))
    cycle = await agent.run_manual()
    assert cycle.status == "provider_error"
    assert cycle.action_kind == "wait"
    assert await memory.cognitive_cycle(str(cycle.cycle_id)) is not None


@pytest.mark.asyncio
async def test_observatory_http_routes_expose_only_agent_scoped_cycles(memory):
    settings = Settings(_env_file=None, cognition_max_cycles=4)
    controller = ExperimentController(settings, memory)
    provider = ScriptedProvider([choice("wait")])
    controller.runtime = runtime(memory, provider, settings=settings)
    app = FastAPI()
    app.include_router(router)
    app.state.experiments = controller
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client:
        executed = await client.post("/experiments/cycles", headers={"Idempotency-Key": "http-test"})
        assert executed.status_code == 200
        page = await client.get("/observatory/cycles?limit=1&offset=0")
        assert page.status_code == 200
        assert page.json()[0]["cycle_id"] == executed.json()["cycle_id"]
        metrics = await client.get("/observatory/metrics")
        assert metrics.json()["cycles"] == 1
        assert metrics.json()["total_tokens"] == 31
        goals = await client.get("/observatory/goals?limit=5&offset=0")
        assert goals.status_code == 200
        assert goals.json()[0]["objective"] == "Explorar a clareira"
        sessions = await client.get("/observatory/sessions")
        assert sessions.json()[0]["session_id"] == memory.session_id
        await memory.create_call_budget("E-001", max_calls=3)
        budget = await client.get("/observatory/experiments/E-001")
        assert budget.status_code == 200
        assert budget.json()["remaining"] == 3


@pytest.mark.asyncio
async def test_new_session_preserves_agent_history_and_resets_world(memory):
    controller = ExperimentController(Settings(_env_file=None), memory)
    controller.runtime.provider = ScriptedProvider([choice("wait")])
    previous = await controller.run_manual()
    old_session = memory.session_id
    current = await controller.start_session()
    assert current.session_id != old_session
    assert current.tick == 0
    assert current.current_goal is None
    history = await controller.runtime.memory.list_cognitive_cycles()
    assert any(item.cycle_id == previous.cycle_id for item in history)
    await controller.close()
