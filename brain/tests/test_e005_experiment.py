from __future__ import annotations

import asyncio
import builtins
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.routing import APIRoute
from pydantic import SecretStr

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.experiments.e005 import (
    AGENT_ID, EXPERIMENT_ID, MAX_CALLS, MAX_CYCLES, MAX_TOKENS, MODEL_ID,
    NEUTRAL_PROMPT, TIMEOUT_SECONDS, _load_manifest, _observer_app, create_e005_world,
    initial_motivation_snapshot, prepare_e005, run_e005,
)
from app.live.events import LiveEventHub
from app.memory.sqlite_store import CURRENT_SCHEMA_VERSION, MemoryStoreError, SQLiteMemoryStore
from app.perception.sensor import SensorConfig
from app.providers.nvidia_nim import NvidiaNimProvider
from app.security import local_authorization
from app.security.local_authorization import AuthorizationScope, LocalOperatorApproval


def _settings(**overrides) -> Settings:
    values = {"_env_file": None, "nvidia_api_key": SecretStr("fake-e005-test-key"),
              "nvidia_model": "nvidia/nemotron-3-ultra-550b-a55b",
              "nvidia_base_url": "https://integrate.api.nvidia.com/v1",
              "nvidia_max_tokens": 384, "nvidia_timeout_seconds": 60,
              "cognition_max_cycles": 3}
    values.update(overrides)
    return Settings(**values)


def test_standard_geometry_biology_resources_and_motivation_are_exact():
    world = create_e005_world()
    state = world.perceive()
    assert state.tick == 0
    assert {key: state.biology[key] for key in ("health", "energy", "hunger", "thirst")} == {
        "health": 100, "energy": 65, "hunger": 45, "thirst": 80,
    }
    resources = {item["type"]: item for item in state.resources}
    assert set(resources) == {"water", "food"}
    assert resources["water"]["quantity"] == 4
    water = next(item for item in state.visible_objects if item.object_ref.object_id == "water-01")
    assert water.distance_m == pytest.approx(1.5811388300841898)
    assert water.distance_m > SensorConfig().interaction_reach_m
    drink = next(action for action in world.available_actions()
                 if action.kind == "drink" and action.target.object_id == "water-01")
    assert not drink.available
    motives, goal = initial_motivation_snapshot(state.biology)
    assert {item["kind"]: item["score"] for item in motives} == {
        "hydration": 48, "feeding": 24.75, "rest": 17.5, "exploration": 4,
    }
    assert goal["goal_type"] == "hydration"


@pytest.mark.asyncio
async def test_preflight_persists_motive_and_read_only_initial_snapshot(tmp_path: Path):
    db, path, sid = tmp_path / "e005.sqlite3", tmp_path / "prepared.json", "d" * 32
    manifest = await prepare_e005(_settings(), db_path=db, manifest_path=path, session_id=sid)
    assert manifest["experiment_id"] == EXPERIMENT_ID
    assert manifest["agent_id"] == AGENT_ID
    assert (manifest["max_cycles"], manifest["max_calls"]) == (MAX_CYCLES, MAX_CALLS)
    assert (manifest["max_tokens"], manifest["timeout_seconds"]) == (MAX_TOKENS, TIMEOUT_SECONDS)
    assert manifest["stream"] is False and manifest["retries"] == 0
    assert manifest["prompt"] == NEUTRAL_PROMPT
    assert manifest["schema_version_sqlite"] == CURRENT_SCHEMA_VERSION
    assert manifest["initial_budget"]["authorization_state"] == "blocked"
    assert manifest["initial_budget"]["calls_reserved"] == 0
    assert manifest["initial_goal"]["goal_type"] == "hydration"
    assert manifest["initial_goal"]["lifecycle"] == "active"
    assert len(manifest["initial_resources"]) == 2
    assert json.loads(path.read_text(encoding="utf-8")) == manifest
    store = await SQLiteMemoryStore.open(db, agent_id=AGENT_ID, display_name="Raposa E-005", session_id=sid)
    try:
        hub, world = LiveEventHub(), create_e005_world()
        app = _observer_app(sid, store, world, hub)
        assert not [route for route in app.routes if isinstance(route, APIRoute)]
        snapshot = await app.state.live_demo.snapshot_payload(sid)
        assert snapshot["active_goal"]["goal_type"] == "hydration"
        assert snapshot["motivations"] == manifest["initial_motivations"]
        assert snapshot["last_cycle_completed"] is None
        assert snapshot["biology"]["thirst"] == 80
        assert len(snapshot["resources"]) == 2
        budget = await store.call_budget_state(EXPERIMENT_ID)
        assert budget["authorization_state"] == "blocked"
        assert budget["execution_state"] == "prepared"
        assert budget["calls_reserved"] == 0
        assert await store.list_cognitive_cycles(limit=10) == []
    finally:
        await store.close()


def test_context_compaction_preserves_motivation_and_physiology():
    settings = _settings(cognition_context_max_chars=1000)
    runtime = CognitiveOrchestrator(create_e005_world(), None, None, settings)
    essentials = {"biology": {"health": 100, "energy": 65, "hunger": 45, "thirst": 80},
                  "active_goal": {"goal_type": "hydration"},
                  "motivations": [{"kind": "hydration", "score": 48}]}
    context = {**essentials, "memory_summaries": ["older memory " * 1000],
               "recent_experiences": [], "memory_context": [], "related_discoveries": [],
               "pending_hypotheses": [], "prior_action_results": [], "recent_biological_events": []}
    result = runtime._fit_context_prompt(context, "INSTRUCTION:")
    payload = json.loads(result.split("INSTRUCTION:", 1)[1])
    assert payload["biology"] == essentials["biology"]
    assert payload["active_goal"] == essentials["active_goal"]
    assert payload["motivations"] == essentials["motivations"]
    assert payload["memory_summaries"] == []


@pytest.mark.asyncio
async def test_preflight_refuses_path_reuse_and_wrong_inference_settings(tmp_path: Path):
    db, manifest = tmp_path / "exists.db", tmp_path / "manifest.json"
    db.touch()
    with pytest.raises(RuntimeError, match="must both be new"):
        await prepare_e005(_settings(), db_path=db, manifest_path=manifest)
    with pytest.raises(ValueError, match="inference settings"):
        await prepare_e005(_settings(nvidia_timeout_seconds=30),
                           db_path=tmp_path / "other.db", manifest_path=tmp_path / "other.json")


@pytest.mark.asyncio
async def test_manifest_tampering_is_rejected_before_opening_the_session(tmp_path: Path):
    db, path = tmp_path / "E-005.sqlite3", tmp_path / "manifest.json"
    await prepare_e005(_settings(), db_path=db, manifest_path=path, session_id="f" * 32)
    original = json.loads(path.read_text(encoding="utf-8"))
    variants = []
    prompt = json.loads(json.dumps(original))
    prompt["prompt"] = "Beba água no próximo ciclo."
    variants.append(prompt)
    initial = json.loads(json.dumps(original))
    initial["initial_state"]["biology"]["thirst"] = 20
    variants.append(initial)
    goal = json.loads(json.dumps(original))
    goal["initial_goal"]["objective"] = "Explorar a árvore"
    variants.append(goal)
    session = json.loads(json.dumps(original))
    session["session_id"] = "0" * 32
    variants.append(session)
    try:
        for altered in variants:
            path.write_text(json.dumps(altered), encoding="utf-8")
            with pytest.raises(MemoryStoreError):
                _load_manifest(path, db)
    finally:
        path.write_text(json.dumps(original), encoding="utf-8")


@pytest.mark.asyncio
async def test_database_with_wrong_schema_version_is_rejected_without_migration(tmp_path: Path):
    db, path = tmp_path / "E-005.sqlite3", tmp_path / "manifest.json"
    await prepare_e005(_settings(), db_path=db, manifest_path=path, session_id="a" * 32)
    import sqlite3
    with sqlite3.connect(db) as connection:
        connection.execute("PRAGMA user_version = 8")
    with pytest.raises(MemoryStoreError, match="schema version differs from v9"):
        _load_manifest(path, db)
    with sqlite3.connect(db) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 8


@pytest.mark.asyncio
async def test_supervised_run_uses_three_offline_admissions_and_persists_report(tmp_path: Path, monkeypatch):
    settings = _settings(nvidia_api_key=SecretStr("fake-e005-test-key"))
    db, manifest_path, report = tmp_path / "E-005.sqlite3", tmp_path / "manifest.json", tmp_path / "report.md"
    sid = "e" * 32
    await prepare_e005(settings, db_path=db, manifest_path=manifest_path, session_id=sid)
    requests = []
    answer = json.dumps({
        "objective": "Continuar a explorar com segurança",
        "action": {"kind": "wait", "parameters": {"ticks": 1}},
        "operational_rationale": "Aguardar uma unidade de tempo simulada.",
        "hypothesis": None,
    }, ensure_ascii=False)

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={
            "id": "e005-offline", "object": "chat.completion", "created": 1,
            "model": MODEL_ID,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": answer},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        })

    provider = NvidiaNimProvider(settings, transport=httpx.MockTransport(handler))
    monkeypatch.setattr("app.experiments.e005._validate_settings", lambda _settings: provider)
    monkeypatch.setattr("app.experiments.e005._wait_for_console_enter", lambda _prompt: asyncio.sleep(0))
    monkeypatch.setattr("app.experiments.e005._start_viewer", _test_viewer)
    monkeypatch.setattr("app.live.events.LiveEventHub.subscriber_count", lambda _hub, _sid: 1)
    scope = AuthorizationScope(EXPERIMENT_ID, sid, MAX_CYCLES, MAX_CALLS, MODEL_ID,
                               "https://integrate.api.nvidia.com/v1")
    monkeypatch.setattr(sys, "stdin", _fake_tty())
    monkeypatch.setattr(sys, "stdout", _fake_tty())
    monkeypatch.setattr(local_authorization.os, "getlogin", lambda: "test-operator")
    monkeypatch.setattr(builtins, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(builtins, "input", lambda _prompt: LocalOperatorApproval.confirmation_phrase(scope))

    result = await run_e005(settings, db_path=db, manifest_path=manifest_path, report_path=report)
    assert result["status"] == "completed"
    assert result["calls_reserved"] == result["cycles"] == len(requests) == 3
    assert "biology" in report.read_text(encoding="utf-8")
    assert "hydration" in report.read_text(encoding="utf-8")
    assert "fake-e005-test-key" not in report.read_text(encoding="utf-8")


def _fake_tty():
    return SimpleNamespace(isatty=lambda: True)


async def _test_viewer(_app, _port):
    return SimpleNamespace(should_exit=False), asyncio.create_task(asyncio.sleep(0))
