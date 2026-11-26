from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import ModuleType

import httpx
import pytest
from pydantic import SecretStr
from fastapi.routing import APIRoute

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.experiments.e004 import (
    EXPERIMENT_ID, EXPLORATION_GUIDANCE, _observer_app, _wait_for_console_enter,
    prepare_e004,
)
from app.live.events import LiveEventHub
from app.memory.sqlite_store import SQLiteMemoryStore
from app.providers.mock import ScriptedMockProvider
from app.providers.nvidia_nim import NvidiaNimProvider
from app.schemas.contracts import ModelFinalResponse
from app.security.local_authorization import AuthorizationScope, LocalOperatorApproval
from app.simulation.world import create_experimental_clearing


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        nvidia_api_key=SecretStr("fake-e004-test-key"),
        nvidia_model="nvidia/nemotron-3-ultra-550b-a55b",
        nvidia_base_url="https://integrate.api.nvidia.com/v1",
        nvidia_max_tokens=384,
        nvidia_timeout_seconds=60,
        cognition_max_cycles=5,
    )


def test_local_confirmation_phrase_names_the_specific_operation():
    scope = AuthorizationScope(
        experiment_id=EXPERIMENT_ID,
        session_id="a" * 32,
        max_cycles=3,
        max_calls=3,
        model="nvidia/nemotron-3-ultra-550b-a55b",
        base_url="https://integrate.api.nvidia.com/v1",
    )

    phrase = LocalOperatorApproval.confirmation_phrase(scope)

    assert phrase.startswith("AUTORIZO E-004 ")
    assert "RAP-007B.2A" not in phrase
    assert scope.digest()[:12].upper() in phrase


@pytest.mark.asyncio
async def test_e004_prepare_creates_fresh_blocked_scope_without_transport(tmp_path: Path):
    settings = _settings()
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"choices": [], "usage": {}})

    provider = NvidiaNimProvider(settings, transport=httpx.MockTransport(handler))
    database = tmp_path / "E-004.sqlite3"
    manifest_path = tmp_path / "E-004-prepared.json"
    report_path = tmp_path / "rap-007b2c-e004-real-experiment.md"

    manifest = await prepare_e004(
        settings,
        db_path=database,
        manifest_path=manifest_path,
        report_path=report_path,
        session_id="b" * 32,
        provider=provider,
    )

    assert manifest["experiment_id"] == "E-004"
    assert manifest["max_cycles"] == manifest["max_calls"] == 3
    assert manifest["retries"] == 0
    assert manifest["initial_budget"]["authorization_state"] == "blocked"
    assert manifest["initial_budget"]["execution_state"] == "prepared"
    assert manifest["initial_budget"]["calls_reserved"] == 0
    assert manifest["initial_memory"] == {
        "recent_experiences": [], "pending_hypotheses": [],
        "discoveries": [], "active_goal": None,
    }
    assert "basalto" not in json.dumps(manifest["initial_state"], ensure_ascii=False).lower()
    assert requests == []
    assert "fake-e004-test-key" not in manifest_path.read_text(encoding="utf-8")
    assert "fake-e004-test-key" not in report_path.read_text(encoding="utf-8")
    assert "EXPERIMENTO NÃO EXECUTADO" in report_path.read_text(encoding="utf-8")

    store = await SQLiteMemoryStore.open(
        database, agent_id="fox-e004", display_name="Raposa E-004", session_id="b" * 32
    )
    try:
        state = await store.call_budget_state("E-004")
        assert state["authorization_state"] == "blocked"
        assert state["execution_state"] == "prepared"
        assert state["calls_reserved"] == 0
        assert state["attempts"] == []
        assert await store.list_cognitive_cycles(limit=10) == []
        assert await store.recent_experiences(10) == []
        assert await store.pending_hypotheses(10) == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_console_confirmation_wait_yields_to_websocket_tasks(monkeypatch):
    fake_console = ModuleType("msvcrt")
    state = {"ready": False, "read": False}

    def keyboard_hit() -> bool:
        return state["ready"]

    def read_character() -> str:
        state["read"] = True
        return "\r"

    fake_console.kbhit = keyboard_hit
    fake_console.getwch = read_character
    monkeypatch.setitem(sys.modules, "msvcrt", fake_console)
    monkeypatch.setattr("app.experiments.e004.os.name", "nt")

    async def simulate_viewer_connection() -> None:
        await asyncio.sleep(0)
        state["ready"] = True

    connection_task = asyncio.create_task(simulate_viewer_connection())
    await _wait_for_console_enter("test prompt")
    await connection_task
    assert state == {"ready": True, "read": True}


@pytest.mark.asyncio
async def test_opt_in_provider_context_persists_the_exact_context_segment(tmp_path: Path):
    store = await SQLiteMemoryStore.open(tmp_path / "context.sqlite3")
    world = create_experimental_clearing()
    provider = ScriptedMockProvider([ModelFinalResponse(final_response=json.dumps({
        "objective": "Explorar o ambiente",
        "action": {"kind": "wait", "parameters": {"ticks": 1}},
        "operational_rationale": "Aguardar um ciclo.",
        "hypothesis": None,
    }, ensure_ascii=False))])
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None, cognition_max_cycles=1),
        persist_provider_context=True,
        context_guidance=EXPLORATION_GUIDANCE,
    )
    try:
        cycles = await runtime.run_limited(1)
        assert len(cycles) == 1
        assert cycles[0].provider_context == provider.prompts[0].split("CONTEXTO:\n", 1)[1]
        context = json.loads(cycles[0].provider_context)
        assert context["goal"] is None
        assert context["experiment_guidance"] == EXPLORATION_GUIDANCE
        assert "nenhum objeto ou sequência é preferido" in context["experiment_guidance"]
        assert all("hidden_properties" not in obj for obj in context["perception"]["visible_objects"])
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_e004_viewer_is_read_only_and_connection_does_not_start_cycles(tmp_path: Path):
    settings = _settings()
    provider = NvidiaNimProvider(
        settings, transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"choices": [], "usage": {}})
        )
    )
    database = tmp_path / "viewer.sqlite3"
    manifest_path = tmp_path / "viewer.json"
    report_path = tmp_path / "viewer.md"
    sid = "c" * 32
    await prepare_e004(
        settings, db_path=database, manifest_path=manifest_path,
        report_path=report_path, session_id=sid, provider=provider,
    )
    store = await SQLiteMemoryStore.open(
        database, agent_id="fox-e004", display_name="Raposa E-004", session_id=sid
    )
    try:
        hub = LiveEventHub()
        app = _observer_app(sid, store, create_experimental_clearing(), hub, None)
        assert not [route for route in app.routes if isinstance(route, APIRoute)]
        assert [route.path for route in app.routes if getattr(route, "path", None) == f"/ws/sessions/{{session_id}}"]
        snapshot = await app.state.live_demo.snapshot_payload(sid)
        assert snapshot is not None
        assert snapshot["operation_status"] == "prepared"
        assert snapshot["last_sequence"] == 0
        assert snapshot["last_cycle_completed"] is None
        assert snapshot["biology"] is None
        assert snapshot["resources"] == []
        assert snapshot["active_goal"] is None
        assert snapshot["goal_transitions"] == []
        assert snapshot["motivations"] == []
        assert len(await store.list_cognitive_cycles(limit=10)) == 0
        assert (await store.call_budget_state(EXPERIMENT_ID))["calls_reserved"] == 0
    finally:
        await store.close()
