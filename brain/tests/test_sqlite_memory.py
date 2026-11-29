import asyncio
import sqlite3
from pathlib import Path

import pytest
import pytest_asyncio

from app.memory.integration import MemoryCommitError, PersistentSimulation
from app.memory.models import MemoryType
from app.memory.sqlite_store import (
    DatabaseCorruptionError,
    MemoryStoreError,
    SQLiteMemoryStore,
)
from app.schemas.contracts import ActionErrorCode, ActionStatus, WorldPosition
from app.simulation.world import create_biological_clearing, create_experimental_clearing


@pytest_asyncio.fixture
async def store(tmp_path: Path):
    value = await SQLiteMemoryStore.open(tmp_path / "memory.sqlite3")
    yield value
    await value.close()


def _observe(world):
    return world.execute({"kind": "observe"})


def _inspect_stone():
    world = create_experimental_clearing(fox_position=WorldPosition(x=2, y=0))
    result = world.execute(
        {"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}}
    )
    assert result.status == ActionStatus.SUCCEEDED
    return result


async def _count(store: SQLiteMemoryStore, table: str) -> int:
    allowed = {"action_events", "biological_events", "discoveries", "memories", "beliefs",
               "known_locations", "spatial_places", "spatial_places_scoped", "spatial_observations"}
    assert table in allowed
    async with store._lock:
        async with store._db.execute(f"SELECT count(*) FROM {table}") as cursor:
            row = await cursor.fetchone()
    return int(row[0])


async def test_database_creation_and_versioned_schema(store: SQLiteMemoryStore) -> None:
    assert store.database_path.endswith("memory.sqlite3")
    assert await store.schema_version() == 13
    assert await _count(store, "action_events") == 0
    assert await _count(store, "discoveries") == 0
    async with store._lock:
        async with store._db.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ) as cursor:
            rows = await cursor.fetchall()
    assert [row[0] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]
    await store._migrate()
    assert await store.schema_version() == 13
    assert await _count(store, "biological_events") == 0


async def test_v11_spatial_scope_migration_is_additive_idempotent_and_rolls_back(
    tmp_path: Path, monkeypatch,
) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v11-spatial.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 11)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-v11-fox")
    await legacy.close()
    migrations = sqlite_module._MIGRATIONS.copy()
    broken = migrations.copy()
    broken[12] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", broken)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 12)
    with pytest.raises(MemoryStoreError, match="migration failed"):
        await SQLiteMemoryStore.open(path, agent_id="legacy-v11-fox")
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 11
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='spatial_places'"
        ).fetchone() is not None
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='spatial_places_scoped'"
        ).fetchone() is None
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    upgraded = await SQLiteMemoryStore.open(path, agent_id="legacy-v11-fox")
    try:
        assert await upgraded.schema_version() == 12
        assert await _count(upgraded, "spatial_places_scoped") == 0
        await upgraded._migrate()
        assert await upgraded.schema_version() == 12
    finally:
        await upgraded.close()


async def test_v12_behavior_profile_migration_is_additive_and_idempotent(
    tmp_path: Path, monkeypatch,
) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v12-behavior.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 12)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-v12-fox")
    await legacy.close()
    migrations = sqlite_module._MIGRATIONS.copy()
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 13)
    broken = migrations.copy()
    broken[13] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", broken)
    with pytest.raises(MemoryStoreError, match="migration failed"):
        await SQLiteMemoryStore.open(path, agent_id="legacy-v12-fox")
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 12
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='behavior_profiles'"
        ).fetchone() is None
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    upgraded = await SQLiteMemoryStore.open(path, agent_id="legacy-v12-fox")
    try:
        assert await upgraded.schema_version() == 13
        async with upgraded._lock:
            async with upgraded._db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'behavior_%'"
            ) as cursor:
                names = {row[0] for row in await cursor.fetchall()}
        assert {"behavior_profiles", "behavior_processed_experiences", "behavior_processed_cycles",
                "behavior_adjustments"} <= names
        await upgraded._migrate()
        assert await upgraded.schema_version() == 13
    finally:
        await upgraded.close()


async def test_v9_learning_migration_is_additive_idempotent_and_rolls_back(tmp_path: Path, monkeypatch) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v9-learning.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 9)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-learning-fox")
    await legacy.record_action_result(_observe(create_experimental_clearing()))
    await legacy.close()

    migrations = sqlite_module._MIGRATIONS.copy()
    broken = migrations.copy()
    broken[10] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", broken)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 10)
    with pytest.raises(MemoryStoreError, match="migration failed"):
        await SQLiteMemoryStore.open(path, agent_id="legacy-learning-fox")
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 9
        assert connection.execute("SELECT count(*) FROM action_events").fetchone()[0] == 1
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='learned_knowledge'"
        ).fetchone() is None

    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    upgraded = await SQLiteMemoryStore.open(path, agent_id="legacy-learning-fox")
    try:
        assert await upgraded.schema_version() == 10
        assert await _count(upgraded, "action_events") == 1
        await upgraded._migrate()
        assert await upgraded.schema_version() == 10
    finally:
        await upgraded.close()


async def test_v10_spatial_migration_is_additive_idempotent_and_rolls_back(
    tmp_path: Path, monkeypatch,
) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v10-spatial.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 10)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-spatial-fox")
    await legacy.close()
    migrations = sqlite_module._MIGRATIONS.copy()
    broken = migrations.copy()
    broken[11] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", broken)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 11)
    with pytest.raises(MemoryStoreError, match="migration failed"):
        await SQLiteMemoryStore.open(path, agent_id="legacy-spatial-fox")
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 10
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='spatial_places'"
        ).fetchone() is None
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    upgraded = await SQLiteMemoryStore.open(path, agent_id="legacy-spatial-fox")
    try:
        assert await upgraded.schema_version() == 11
        await upgraded._migrate()
        assert await upgraded.schema_version() == 11
        assert await _count(upgraded, "spatial_places") == 0
    finally:
        await upgraded.close()


async def test_v5_budget_and_attempt_survive_v7_upgrade(tmp_path: Path, monkeypatch) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v5.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 5)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-fox")
    original_created_at = "2026-01-01T00:00:00+00:00"
    try:
        await legacy._db.execute(
            """INSERT INTO experiment_budgets
            (experiment_id,agent_id,session_id,max_calls,calls_reserved,status,created_at)
            VALUES ('LEGACY-BUDGET',?,?,3,1,'active',?)""",
            (legacy.agent_id, legacy.session_id, original_created_at),
        )
        await legacy._db.execute(
            """INSERT INTO experiment_call_attempts
            (experiment_id,ordinal,session_id,reserved_at,outcome)
            VALUES ('LEGACY-BUDGET',1,?,?,'succeeded')""",
            (legacy.session_id, original_created_at),
        )
    finally:
        await legacy.close()

    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 7)
    reopened = await SQLiteMemoryStore.open(path, agent_id="legacy-fox")
    try:
        assert await reopened.schema_version() == 7
        upgraded = await reopened.call_budget_state("LEGACY-BUDGET")
        assert upgraded["created_at"] == original_created_at
        assert upgraded["max_calls"] == 3
        assert upgraded["calls_reserved"] == 1
        assert upgraded["remaining"] == 2
        assert upgraded["execution_mode"] == "legacy"
        assert upgraded["authorization_state"] == "not_required"
        assert upgraded["execution_state"] == "not_supervised"
        assert len(upgraded["attempts"]) == 1
        assert upgraded["attempts"][0]["outcome"] == "succeeded"
    finally:
        await reopened.close()


async def test_v7_to_v8_migration_is_additive_idempotent_and_rolls_back(tmp_path: Path, monkeypatch) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v7.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 7)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-v7-fox")
    result = _observe(create_experimental_clearing())
    await legacy.record_action_result(result)
    await legacy.close()

    migrations = sqlite_module._MIGRATIONS.copy()
    failed = migrations.copy()
    failed[8] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", failed)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 8)
    with pytest.raises(MemoryStoreError, match="migration failed"):
        await SQLiteMemoryStore.open(path, agent_id="legacy-v7-fox")
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
        assert connection.execute("SELECT count(*) FROM action_events").fetchone()[0] == 1
        assert connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='biological_events'"
        ).fetchone() is None

    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    upgraded = await SQLiteMemoryStore.open(path, agent_id="legacy-v7-fox")
    try:
        assert await upgraded.schema_version() == 8
        assert await _count(upgraded, "action_events") == 1
        assert await _count(upgraded, "biological_events") == 0
        await upgraded._migrate()
        assert await upgraded.schema_version() == 8
    finally:
        await upgraded.close()


async def test_v8_to_v9_goal_migration_preserves_legacy_goal_and_rolls_back(tmp_path: Path, monkeypatch) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v8-goal.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 8)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-goal-fox")
    await legacy._db.execute(
        "INSERT INTO cognitive_goals(agent_id,session_id,objective,updated_at) VALUES (?,?,?,?)",
        (legacy.agent_id, legacy.session_id, "historic objective", "2026-01-01T00:00:00+00:00"),
    )
    migrations = sqlite_module._MIGRATIONS.copy()
    broken = migrations.copy()
    broken[9] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", broken)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 9)
    with pytest.raises(MemoryStoreError, match="migration failed"):
        await legacy._migrate()
    assert await legacy.schema_version() == 8
    columns = {row[1] for row in await legacy._fetchall("PRAGMA table_info(cognitive_goals)", ())}
    assert "goal_id" not in columns
    assert await legacy._fetchone(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='cognitive_goal_transitions'",
        (),
    ) is None

    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    upgraded = legacy
    await upgraded._migrate()
    try:
        assert await upgraded.schema_version() == 9
        assert await upgraded.current_goal() == "historic objective"
        state = await upgraded.current_goal_record()
        assert state["origin"] == "external"
        assert state["goal_type"] == "external"
        assert state["lifecycle"] == "active"
        assert state["goal_id"]
        assert await upgraded.goal_transitions() == []
        await upgraded._migrate()
        assert await upgraded.schema_version() == 9
    finally:
        await upgraded.close()


async def test_cognitive_goal_transitions_are_session_scoped_and_resumable(store: SQLiteMemoryStore) -> None:
    first = await store.activate_cognitive_goal(
        goal_id="hydration-1", goal_type="hydration", origin="internal",
        objective="Find and consume water until thirst is low", intensity=70, priority=70,
        satisfaction={"field": "thirst", "operator": "<=", "value": 25},
        tick=4, reason="thirst crossed activation threshold",
    )
    assert first["lifecycle"] == "active"
    assert await store.current_goal() == first["objective"]
    await store.activate_cognitive_goal(
        goal_id="rest-1", goal_type="rest", origin="internal",
        objective="Recover energy", intensity=80, priority=64,
        satisfaction={"field": "energy", "operator": ">=", "value": 70},
        tick=5, reason="critical energy need superseded hydration",
    )
    suspended = await store.suspended_goal_record("hydration")
    assert suspended["goal_id"] == "hydration-1"
    resumed = await store.activate_cognitive_goal(
        goal_id=suspended["goal_id"], goal_type="hydration", origin="internal",
        objective=suspended["objective"], intensity=72, priority=72,
        satisfaction=suspended["satisfaction"], tick=6,
        reason="hydration became relevant again", previous_status="suspended",
    )
    assert resumed["goal_id"] == "hydration-1"
    assert [event["to_lifecycle"] for event in await store.goal_transitions()] == [
        "active", "suspended", "active", "suspended", "active",
    ]

    other = await SQLiteMemoryStore.open(
        store.database_path, agent_id=store.agent_id, session_id="other-goal-session",
    )
    try:
        assert await other.current_goal_record() is None
        assert await other.goal_transitions() == []
    finally:
        await other.close()


async def test_v8_to_v9_goal_metadata_migration_is_additive_and_idempotent(tmp_path: Path, monkeypatch) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "legacy-v8-goals.sqlite3"
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 8)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-goal-fox")
    await legacy._db.execute(
        "INSERT INTO cognitive_goals(agent_id,session_id,objective,updated_at) VALUES (?,?,?,?)",
        (legacy.agent_id, legacy.session_id, "preserve this objective", "2026-01-01T00:00:00+00:00"),
    )
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 9)
    upgraded = legacy
    try:
        await upgraded._migrate()
        assert await upgraded.schema_version() == 9
        assert await upgraded.current_goal() == "preserve this objective"
        state = await upgraded.current_goal_record()
        assert state["origin"] == "external"
        assert state["goal_type"] == "external"
        assert state["lifecycle"] == "active"
        assert state["goal_id"]
        assert await upgraded.goal_transitions() == []
        await upgraded._migrate()
        assert await upgraded.schema_version() == 9
        assert await upgraded.current_goal() == "preserve this objective"
    finally:
        await upgraded.close()


async def test_cognitive_goal_lifecycle_is_persisted_and_session_scoped(store: SQLiteMemoryStore) -> None:
    active = await store.activate_cognitive_goal(
        goal_id="hydration-1", goal_type="hydration", origin="internal",
        objective="Find and consume water until thirst is low", intensity=70, priority=70,
        satisfaction={"field": "thirst", "operator": "<=", "value": 25},
        tick=4, reason="thirst crossed activation threshold",
    )
    assert active["lifecycle"] == "active"
    assert await store.current_goal() == active["objective"]

    rest = await store.activate_cognitive_goal(
        goal_id="rest-1", goal_type="rest", origin="internal",
        objective="Recover energy", intensity=80, priority=64,
        satisfaction={"field": "energy", "operator": ">=", "value": 70},
        tick=5, reason="critical energy need superseded hydration",
    )
    assert rest["goal_type"] == "rest"
    suspended = await store.suspended_goal_record("hydration")
    assert suspended["goal_id"] == "hydration-1"

    restored = await store.activate_cognitive_goal(
        goal_id=suspended["goal_id"], goal_type="hydration", origin="internal",
        objective=suspended["objective"], intensity=72, priority=72,
        satisfaction=suspended["satisfaction"], tick=6,
        reason="hydration became relevant again", previous_status="suspended",
    )
    assert restored["goal_id"] == "hydration-1"
    assert [event["to_lifecycle"] for event in await store.goal_transitions()] == [
        "active", "suspended", "active", "suspended", "active",
    ]

    other_session = await SQLiteMemoryStore.open(
        store.database_path, agent_id=store.agent_id, session_id="other-goal-session",
    )
    try:
        assert await other_session.current_goal_record() is None
        assert await other_session.goal_transitions() == []
    finally:
        await other_session.close()


async def test_existing_v6_budget_receives_execution_owner(tmp_path: Path, monkeypatch) -> None:
    from app.memory import sqlite_store as sqlite_module

    path = tmp_path / "existing-v6.sqlite3"
    migrations = sqlite_module._MIGRATIONS.copy()
    legacy_migrations = migrations.copy()
    legacy_migrations[6] = tuple(
        statement for statement in migrations[6] if "execution_owner" not in statement
    )
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", legacy_migrations)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 6)
    legacy = await SQLiteMemoryStore.open(path, agent_id="legacy-v6-fox")
    try:
        await legacy._db.execute(
            """INSERT INTO experiment_budgets
            (experiment_id,agent_id,session_id,max_calls,calls_reserved,status,created_at,
             execution_mode,max_cycles,authorization_state,execution_state)
            VALUES ('LEGACY-V6-BUDGET',?,?,1,0,'active',?,
                    'mock',1,'not_required','prepared')""",
            (legacy.agent_id, legacy.session_id, "2026-01-01T00:00:00+00:00"),
        )
    finally:
        await legacy.close()

    failed_migrations = migrations.copy()
    failed_migrations[7] = ("CREATE TABLE deliberately_invalid (",)
    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", failed_migrations)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 7)
    with pytest.raises(MemoryStoreError, match="migration failed") as migration_error:
        await SQLiteMemoryStore.open(path, agent_id="legacy-v6-fox")
    assert isinstance(migration_error.value.__cause__, sqlite3.DatabaseError)
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 6
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(experiment_budgets)")
        }
        assert "execution_owner" not in columns
        assert connection.execute(
            "SELECT experiment_id FROM experiment_budgets WHERE experiment_id='LEGACY-V6-BUDGET'"
        ).fetchone() == ("LEGACY-V6-BUDGET",)

    monkeypatch.setattr(sqlite_module, "_MIGRATIONS", migrations)
    monkeypatch.setattr(sqlite_module, "CURRENT_SCHEMA_VERSION", 7)
    reopened = await SQLiteMemoryStore.open(path, agent_id="legacy-v6-fox")
    try:
        state = await reopened.call_budget_state("LEGACY-V6-BUDGET")
        assert await reopened.schema_version() == 7
        assert state["execution_state"] == "prepared"
        assert state["execution_owner"] is None
        async with reopened._lock:
            async with reopened._db.execute(
                "SELECT version FROM schema_migrations WHERE version=7"
            ) as cursor:
                assert await cursor.fetchone() is not None
    finally:
        await reopened.close()


async def test_independent_connections_do_not_replay_initial_migrations(tmp_path: Path) -> None:
    path = tmp_path / "concurrent-schema.sqlite3"
    stores = await asyncio.gather(
        SQLiteMemoryStore.open(path, session_id="a" * 32),
        SQLiteMemoryStore.open(path, session_id="b" * 32),
    )
    try:
        assert [await store.schema_version() for store in stores] == [13, 13]
    finally:
        await asyncio.gather(*(store.close() for store in stores))


async def test_successful_action_event_is_persisted(store: SQLiteMemoryStore) -> None:
    result = _observe(create_experimental_clearing())
    assert await store.record_action_result(result) == 1
    experiences = await store.recent_experiences()
    assert len(experiences) == 1
    assert experiences[0].memory_type == MemoryType.EPISODIC
    assert experiences[0].evidence_event_id == result.events[0].event_id
    assert experiences[0].session_id == store.session_id
    assert await _count(store, "action_events") == 1


async def test_biological_transition_and_resource_are_persisted_per_session(store: SQLiteMemoryStore) -> None:
    world = create_biological_clearing()
    result = world.execute({"kind": "approach", "parameters": {
        "target": {"object_id": "water-01"},
    }})
    assert await store.record_action_result(result) == 1
    drank = world.execute({"kind": "drink", "parameters": {
        "target": {"object_id": "water-01"},
    }})
    assert await store.record_action_result(drank) == 0
    records = await store.recent_biological_events(10)
    assert await store.record_action_result(drank) == 0
    assert len(await store.recent_biological_events(10)) == len(records)
    assert any(row["kind"] == "resource.consumed" for row in records)
    transition = records[0]["payload"]["transition"]
    assert transition["state_before"]["thirst"] == 26.25
    assert transition["state_after"]["thirst"] < transition["state_before"]["thirst"]
    other = await SQLiteMemoryStore.open(store.database_path, agent_id="isolated-agent")
    try:
        assert await other.recent_biological_events() == []
    finally:
        await other.close()


async def test_goal_transition_window_returns_latest_records(store: SQLiteMemoryStore) -> None:
    await store.activate_cognitive_goal(
        goal_id="stable-goal", goal_type="exploration", origin="internal",
        objective="Explore", intensity=20, priority=20,
        satisfaction={"discovery_recorded": True}, tick=0, reason="initial",
    )
    goal = await store._fetchone(
        "SELECT * FROM cognitive_goals WHERE agent_id=? AND session_id=?",
        (store.agent_id, store.session_id),
    )
    async with store._transaction():
        for tick in range(105):
            await store._insert_goal_transition_unlocked(
                goal, from_lifecycle="active", to_lifecycle="active",
                reason=f"test transition {tick}", evidence={}, tick=tick + 1,
            )
    recent = await store.goal_transitions(limit=100)
    assert len(recent) == 100
    assert recent[0]["reason"] == "test transition 5"
    assert recent[-1]["reason"] == "test transition 104"


async def test_discovery_and_semantic_memory_keep_event_provenance(
    store: SQLiteMemoryStore,
) -> None:
    result = _inspect_stone()
    assert await store.record_action_result(result) == 1
    discoveries = await store.discoveries_for_object("stone-01")
    assert len(discoveries) == 1
    assert discoveries[0].discovery.discovery_id == result.discoveries[0].discovery_id
    assert discoveries[0].source_event_id == result.events[0].event_id
    facts = await store.confirmed_knowledge(object_id="stone-01")
    assert len(facts) == 1
    assert facts[0].memory_type == MemoryType.SEMANTIC
    assert facts[0].is_confirmed is True
    assert facts[0].payload["value"] == "basalto"


async def test_retrieval_is_scoped_to_agent(store: SQLiteMemoryStore) -> None:
    result = _observe(create_experimental_clearing())
    await store.record_action_result(result)
    assert len(await store.recent_experiences()) == 1
    other = await SQLiteMemoryStore.open(
        store.database_path, agent_id="other-fox", display_name="Outra raposa"
    )
    try:
        assert await other.recent_experiences() == []
        assert await other.confirmed_knowledge() == []
        assert await other.pending_hypotheses() == []
    finally:
        await other.close()


async def test_discoveries_can_be_retrieved_by_object(store: SQLiteMemoryStore) -> None:
    await store.record_action_result(_inspect_stone())
    assert len(await store.discoveries_for_object("stone-01")) == 1
    assert await store.discoveries_for_object("tree-01") == []


async def test_hypotheses_remain_pending_and_outside_confirmed_knowledge(
    store: SQLiteMemoryStore,
) -> None:
    hypothesis = await store.add_hypothesis(
        "A moita pode abrigar um animal.", 0.42, object_id="bush-01"
    )
    assert hypothesis.status.value == "pending"
    assert hypothesis.confidence == 0.42
    pending = await store.pending_hypotheses()
    assert [item.memory_id for item in pending] == [hypothesis.memory_id]
    assert await store.confirmed_knowledge() == []
    assert await _count(store, "beliefs") == 1


async def test_memories_and_discoveries_survive_reopening_database(
    store: SQLiteMemoryStore,
) -> None:
    path = store.database_path
    original_session = store.session_id
    await store.record_action_result(_inspect_stone())
    await store.add_hypothesis("Há algo sob a árvore.", 0.3)
    await store.close()

    reopened = await SQLiteMemoryStore.open(path)
    try:
        assert reopened.session_id != original_session
        assert len(await reopened.recent_experiences()) == 1
        assert len(await reopened.discoveries_for_object("stone-01")) == 1
        assert len(await reopened.confirmed_knowledge()) == 1
        assert len(await reopened.pending_hypotheses()) == 1
        # Memória volta; o estado físico da clareira é criado separadamente.
        assert create_experimental_clearing().tick == 0
    finally:
        await reopened.close()


async def test_replaying_same_event_is_idempotent(store: SQLiteMemoryStore) -> None:
    result = _inspect_stone()
    assert await store.record_action_result(result) == 1
    assert await store.record_action_result(result) == 0
    assert await _count(store, "action_events") == 1
    assert await _count(store, "discoveries") == 1
    expected_memories = 1 + len(result.discoveries) + len(result.state.visible_objects) + 1
    assert await _count(store, "memories") == expected_memories


async def test_event_and_discovery_writes_roll_back_together(store: SQLiteMemoryStore) -> None:
    result = _inspect_stone()
    async with store._lock:
        await store._db.execute(
            """CREATE TRIGGER fail_discovery BEFORE INSERT ON discoveries
            BEGIN SELECT RAISE(ABORT, 'injected test failure'); END"""
        )
    with pytest.raises(MemoryStoreError):
        await store.record_action_result(result)
    assert await _count(store, "action_events") == 0
    assert await _count(store, "discoveries") == 0
    assert await _count(store, "memories") == 0

    async with store._lock:
        await store._db.execute("DROP TRIGGER fail_discovery")
    assert await store.record_action_result(result) == 1
    assert await _count(store, "discoveries") == 1


async def test_rejected_action_does_not_change_world_or_cognitive_storage(
    store: SQLiteMemoryStore,
) -> None:
    world = create_experimental_clearing()
    integration = PersistentSimulation(world, store)
    before = world.internal_snapshot().model_dump_json()
    result = await integration.execute(
        {"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}}
    )
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.OUT_OF_REACH
    assert world.internal_snapshot().model_dump_json() == before
    assert await store.recent_experiences() == []
    assert await store.confirmed_knowledge() == []
    assert await store.known_locations() == []
    assert await store.record_action_result(result) == 0


async def test_persistence_never_copies_hidden_world_properties(store: SQLiteMemoryStore) -> None:
    await store.record_action_result(_inspect_stone())
    facts = await store.confirmed_knowledge()
    assert any("basalto" in item.content for item in facts)
    async with store._lock:
        async with store._db.execute(
            "SELECT content,payload_json FROM memories ORDER BY memory_id"
        ) as cursor:
            rows = await cursor.fetchall()
    serialized = " ".join(f"{row['content']} {row['payload_json']}" for row in rows)
    assert "pinheiro" not in serialized
    assert "madeira" not in serialized
    assert "hidden_properties" not in serialized
    locations = await store.known_locations()
    assert "structure-01" not in {item.object_id for item in locations}


async def test_retrieval_limits_are_validated_and_applied(store: SQLiteMemoryStore) -> None:
    world = create_experimental_clearing()
    for _ in range(4):
        result = world.execute({"kind": "wait", "parameters": {"ticks": 1}})
        await store.record_action_result(result)
    assert len(await store.recent_experiences(limit=2)) == 2
    assert len(await store.recent_experiences(limit=50_000)) == 4
    assert len(await store.known_locations(limit=1)) <= 1
    with pytest.raises(ValueError):
        await store.recent_experiences(limit=0)


async def test_agent_isolation_for_hypotheses_and_events(tmp_path: Path) -> None:
    path = tmp_path / "shared.sqlite3"
    fox_a = await SQLiteMemoryStore.open(path, agent_id="fox-a")
    fox_b = await SQLiteMemoryStore.open(path, agent_id="fox-b")
    try:
        await fox_a.record_action_result(_observe(create_experimental_clearing()))
        await fox_b.record_action_result(_observe(create_experimental_clearing()))
        await fox_a.add_hypothesis("A pista segue para leste.", 0.6)
        assert len(await fox_a.recent_experiences()) == 1
        assert len(await fox_b.recent_experiences()) == 1
        assert len(await fox_a.pending_hypotheses()) == 1
        assert await fox_b.pending_hypotheses() == []
        assert fox_a.session_id != fox_b.session_id
    finally:
        await fox_a.close()
        await fox_b.close()


async def test_corrupt_database_is_reported_without_deleting_file(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.sqlite3"
    original = b"preserve these invalid bytes"
    path.write_bytes(original)
    with pytest.raises(DatabaseCorruptionError):
        await SQLiteMemoryStore.open(path)
    assert path.read_bytes() == original


async def test_persistent_integration_surfaces_retryable_commit_failure(
    store: SQLiteMemoryStore,
) -> None:
    world = create_experimental_clearing()
    integration = PersistentSimulation(world, store)
    async with store._lock:
        await store._db.execute(
            "CREATE TRIGGER fail_event BEFORE INSERT ON action_events "
            "BEGIN SELECT RAISE(ABORT, 'injected test failure'); END"
        )
    with pytest.raises(MemoryCommitError) as error:
        await integration.execute({"kind": "observe"})
    assert error.value.action_result.status == ActionStatus.SUCCEEDED
    assert world.tick == 1
    assert await store.recent_experiences() == []
