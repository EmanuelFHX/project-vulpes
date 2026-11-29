from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.experiments.e006 import (
    AGENT_ID,
    CONTINUITY_ID,
    ENVIRONMENT_ID,
    EXPERIMENT_ID,
    MAX_CALLS,
    MAX_CYCLES,
    _load_manifest,
    _E006Snapshot,
    _phase_b_world,
    _assert_prepared_state,
    prepare_e006,
    run_e006,
)
from app.memory.sqlite_store import CURRENT_SCHEMA_VERSION, MemoryStoreError, SQLiteMemoryStore
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.providers.mock import ScriptedMockProvider
from app.simulation.world import create_biological_clearing


@pytest.mark.asyncio
async def test_prepare_acquires_and_recovers_all_four_memory_kinds_offline(tmp_path, monkeypatch):
    db = tmp_path / "e006.sqlite3"
    manifest_path = tmp_path / "prepared.json"
    monkeypatch.setattr(
        "app.experiments.e006.NvidiaNimProvider",
        lambda *_args, **_kwargs: pytest.fail("prepare must not construct a real provider"),
    )

    manifest = await prepare_e006(
        db_path=db, manifest_path=manifest_path,
        mock_session_id="a" * 32, real_session_id="b" * 32,
    )

    assert manifest["experiment_id"] == EXPERIMENT_ID
    assert manifest["environment_id"] == ENVIRONMENT_ID
    assert manifest["agent_id"] == AGENT_ID
    assert manifest["learning_continuity_id"] == CONTINUITY_ID
    assert manifest["mock_session_id"] != manifest["real_session_id"]
    assert manifest["mock_actions"] == ["approach", "drink"]
    assert manifest["mock_memory_counts"]["episodic"] >= 2
    assert manifest["mock_memory_counts"]["semantic"] >= 1
    assert manifest["mock_memory_counts"]["procedural"] >= 1
    assert manifest["mock_memory_counts"]["spatial"] >= 1
    assert manifest["budget"] == {
        "execution_state": "prepared", "authorization_state": "blocked",
        "max_cycles": MAX_CYCLES, "max_calls": MAX_CALLS,
        "calls_reserved": 0, "retries": 0,
    }
    assert manifest["phase_b_initial_perception"]["environment_id"] == ENVIRONMENT_ID
    initial_biology = manifest["phase_b_initial_perception"]["biology"]
    assert (initial_biology["health"], initial_biology["energy"],
            initial_biology["hunger"], initial_biology["thirst"]) == (100, 85, 20, 80)
    assert manifest["phase_b_initial_goal"]["goal_type"] == "hydration"
    assert all(
        obj["object_ref"]["object_id"] != "water-01"
        for obj in manifest["phase_b_initial_perception"]["visible_objects"]
    )
    place = next(
        item for item in manifest["phase_b_recovered_spatial_context"]["known_places"]
        if item["object_id"] == "water-01"
    )
    assert place["availability_currently_known"] is False
    assert place["last_observed_availability"] is True
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest

    mock = await SQLiteMemoryStore.open(
        db, agent_id=AGENT_ID, session_id="c" * 32,
        learning_continuity_id=CONTINUITY_ID,
    )
    real = await SQLiteMemoryStore.open(
        db, agent_id=AGENT_ID, session_id="b" * 32,
        learning_continuity_id=CONTINUITY_ID,
    )
    unlinked = await SQLiteMemoryStore.open(db, agent_id=AGENT_ID, session_id="e" * 32)
    try:
        assert await mock.schema_version() == CURRENT_SCHEMA_VERSION
        assert (await mock.call_budget_state(EXPERIMENT_ID))["session_id"] == "b" * 32
        assert await mock.count_recent_experiences(
            session_id="a" * 32, experiment_id=EXPERIMENT_ID,
        ) >= 2
        assert len(await mock.recent_experiences(
            10, session_id="c" * 32, experiment_id=EXPERIMENT_ID, include_continuity=True,
        )) >= 2
        assert await unlinked.count_recent_experiences(
            session_id="e" * 32, experiment_id=EXPERIMENT_ID, include_continuity=True,
        ) == 0
        assert await real.list_cognitive_cycles(limit=10, session_id="b" * 32) == []
        state = await real.call_budget_state(EXPERIMENT_ID)
        assert state["authorization_state"] == "blocked"
        assert state["execution_state"] == "prepared"
        assert state["calls_reserved"] == 0
        assert state["max_calls"] == 3
        knowledge, _ = await real.relevant_learning_knowledge(
            topics=["hydration"], experiment_id=EXPERIMENT_ID,
        )
        assert {item["type"] for item in knowledge} >= {"semantic", "procedural"}
    finally:
        await mock.close()
        await real.close()
        await unlinked.close()


@pytest.mark.asyncio
async def test_prepare_uses_offline_settings_and_rejects_path_reuse(tmp_path, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "must-not-be-read")
    monkeypatch.setenv("NVIDIA_MODEL", "wrong-model")
    monkeypatch.setattr(
        "app.experiments.e006.NvidiaNimProvider",
        lambda *_args, **_kwargs: pytest.fail("offline preparation must not construct NVIDIA provider"),
    )
    db, manifest = tmp_path / "e006.sqlite3", tmp_path / "manifest.json"
    prepared = await prepare_e006(
        db_path=db, manifest_path=manifest,
        mock_session_id="c" * 32, real_session_id="d" * 32,
    )
    assert prepared["inference"]["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
    with pytest.raises(RuntimeError, match="must both be new"):
        await prepare_e006(db_path=db, manifest_path=tmp_path / "other.json")


@pytest.mark.asyncio
async def test_real_run_requires_tty_before_authorization_or_provider_admission(tmp_path, monkeypatch):
    db, manifest_path = tmp_path / "e006.sqlite3", tmp_path / "prepared.json"
    await prepare_e006(
        db_path=db, manifest_path=manifest_path,
        mock_session_id="e" * 32, real_session_id="f" * 32,
    )
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(isatty=lambda: False))
    with pytest.raises(RuntimeError, match="interactive local terminal"):
        await run_e006(
            __import__("app.config", fromlist=["Settings"]).Settings(_env_file=None),
            db_path=db, manifest_path=manifest_path,
        )
    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT authorization_state, execution_state, calls_reserved FROM experiment_budgets "
            "WHERE experiment_id=? AND agent_id=?", (EXPERIMENT_ID, AGENT_ID),
        ).fetchone()
    assert row == ("blocked", "prepared", 0)


@pytest.mark.asyncio
async def test_manifest_scope_tampering_is_rejected(tmp_path):
    db, path = tmp_path / "e006.sqlite3", tmp_path / "prepared.json"
    await prepare_e006(
        db_path=db, manifest_path=path,
        mock_session_id="1" * 32, real_session_id="2" * 32,
    )
    original = json.loads(path.read_text(encoding="utf-8"))
    tampered = {**original, "learning_continuity_id": "other-experiment"}
    path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(MemoryStoreError, match="fixed experiment scope"):
        _load_manifest(path, db)


@pytest.mark.asyncio
async def test_wrong_endpoint_fails_before_authorization(tmp_path, monkeypatch):
    db, manifest_path = tmp_path / "e006.sqlite3", tmp_path / "prepared.json"
    await prepare_e006(
        db_path=db, manifest_path=manifest_path,
        mock_session_id="3" * 32, real_session_id="4" * 32,
    )
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(isatty=lambda: True))
    settings = __import__("app.config", fromlist=["Settings"]).Settings.model_construct(
        nvidia_base_url="https://example.invalid/v1",
    )
    with pytest.raises(MemoryStoreError, match="endpoint"):
        await run_e006(settings, db_path=db, manifest_path=manifest_path)
    with sqlite3.connect(db) as connection:
        row = connection.execute(
            "SELECT authorization_state, execution_state, calls_reserved FROM experiment_budgets "
            "WHERE experiment_id=? AND agent_id=?", (EXPERIMENT_ID, AGENT_ID),
        ).fetchone()
    assert row == ("blocked", "prepared", 0)


@pytest.mark.asyncio
async def test_read_only_snapshot_restores_learning_and_never_starts_cycles(tmp_path):
    db, path = tmp_path / "e006.sqlite3", tmp_path / "prepared.json"
    manifest = await prepare_e006(
        db_path=db, manifest_path=path,
        mock_session_id="5" * 32, real_session_id="6" * 32,
    )
    store = await SQLiteMemoryStore.open(
        db, agent_id=AGENT_ID, session_id=manifest["real_session_id"],
        learning_continuity_id=CONTINUITY_ID,
    )
    try:
        await _assert_prepared_state(store, manifest)
        from app.live.events import LiveEventHub

        hub = LiveEventHub()
        snapshot = _E006Snapshot(store, _phase_b_world(manifest), hub)
        before = await snapshot.snapshot_payload(manifest["real_session_id"])
        after = await snapshot.snapshot_payload(manifest["real_session_id"])
        assert before == after
        assert all(obj["object_id"] != "water-01" for obj in before["objects"])
        assert before["spatial"] == before["spatial_memory"]
        assert any(place["object_id"] == "water-01" for place in before["spatial"]["known_places"])
        remembered = next(
            place for place in before["spatial_memory"]["known_places"]
            if place["object_id"] == "water-01"
        )
        assert remembered["availability_currently_known"] is False
        assert remembered["availability"] is None
        assert remembered["last_observed_availability"] is None
        assert "resource" not in remembered["known_state"]
        assert "apparent_state" not in remembered["known_state"]
        assert "quantity" not in json.dumps(remembered, ensure_ascii=False)
        assert {item["type"] for item in before["learning"]["knowledge"]} >= {
            "semantic", "procedural",
        }
        assert {item["type"] for item in before["learning"]["recovered"]["semantic"]} == {"semantic"}
        assert {item["type"] for item in before["learning"]["recovered"]["procedural"]} == {"procedural"}
        assert before["active_goal"]["goal_type"] == "hydration"
        assert before["current_goal"] == before["active_goal"]["objective"]
        assert before["motivations"][0]["kind"] == "hydration"
        assert before["learning"]["recent_experiences"]
        assert {item["session_id"] for item in before["learning"]["recent_experiences"]} == {
            manifest["mock_session_id"],
        }
        assert await store.list_cognitive_cycles(limit=5, session_id=manifest["real_session_id"]) == []
        budget = await store.call_budget_state(EXPERIMENT_ID)
        assert budget["authorization_state"] == "blocked" and budget["calls_reserved"] == 0
    finally:
        await store.suspend_prepared_session(EXPERIMENT_ID)


@pytest.mark.asyncio
async def test_first_cognitive_context_has_learning_and_spatial_memory_but_no_hidden_water(tmp_path):
    db, path = tmp_path / "e006.sqlite3", tmp_path / "prepared.json"
    manifest = await prepare_e006(
        db_path=db, manifest_path=path,
        mock_session_id="7" * 32, real_session_id="8" * 32,
    )
    validation_sid = "9" * 32
    store = await SQLiteMemoryStore.open(
        db, agent_id=AGENT_ID, session_id=validation_sid,
        learning_continuity_id=CONTINUITY_ID,
    )
    provider = ScriptedMockProvider([json.dumps({
        "objective": "Review the surroundings.",
        "action": {"kind": "observe", "parameters": {}},
        "operational_rationale": "Observe the currently available surroundings.",
        "hypothesis": None,
    })])
    try:
        initial_goal = manifest["phase_b_initial_goal"]
        await store.activate_cognitive_goal(
            goal_id="e006-context-check", goal_type="hydration", origin="internal",
            objective=initial_goal["objective"], intensity=initial_goal["intensity"],
            priority=initial_goal["priority"], satisfaction=initial_goal["satisfaction"],
            tick=0, reason="temporary context verification", previous_status="candidate",
        )
        runtime = CognitiveOrchestrator(
            _phase_b_world(manifest), store, provider, Settings.model_construct(),
            experiment_id=EXPERIMENT_ID, persist_provider_context=True,
        )
        cycles = await runtime.run_limited(1)
        assert len(cycles) == 1 and cycles[0].status == "completed"
        context = json.loads(provider.prompts[0].partition("CONTEXTO:\n")[2])
        assert context["active_goal"]["goal_type"] == "hydration"
        assert context["perception"]["biology"]["thirst"] == 80
        assert all(obj["object_ref"]["object_id"] != "water-01"
                   for obj in context["perception"]["visible_objects"])
        assert "quantity" not in json.dumps(context["perception"], ensure_ascii=False)
        remembered = context["spatial_memory"]["remembered_places_outside_current_perception"]
        assert any(item["object_id"] == "water-01" and item["source"] == "spatial_memory"
                   for item in remembered)
        assert all("quantity" not in json.dumps(item, ensure_ascii=False) for item in remembered)
        assert {item["type"] for item in context["learning"]["semantic"]} >= {"semantic"}
        assert {item["type"] for item in context["learning"]["procedural"]} >= {"procedural"}
        assert context["recent_experiences"]
        assert cycles[0].context_metrics["context_chars"] <= cycles[0].context_metrics["context_limit_chars"]
    finally:
        await store.close()
