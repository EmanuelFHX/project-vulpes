from datetime import UTC, datetime

import pytest
import pytest_asyncio

from app.cognition.models import CycleRecord
from app.memory.sqlite_store import SQLiteMemoryStore
from app.observability.existence_diary import existence_diary
from app.simulation.world import create_biological_clearing


@pytest_asyncio.fixture
async def store(tmp_path):
    value = await SQLiteMemoryStore.open(tmp_path / "diary.sqlite3")
    yield value
    await value.close()


@pytest.mark.asyncio
async def test_diary_is_derived_ordered_and_keeps_provenance(store):
    cycle = CycleRecord(
        agent_id=store.agent_id, session_id=store.session_id,
        started_at=datetime(2026, 1, 1, tzinfo=UTC), completed_at=datetime(2026, 1, 1, 0, 1, tzinfo=UTC),
        status="completed", action_kind="wait", result_status="succeeded", perception_tick=1,
        perception=create_biological_clearing().perceive(),
        simulation_time={"day": 4},
    )
    await store.save_cognitive_cycle(cycle)
    await store.activate_cognitive_goal(
        goal_id="goal-1", goal_type="hydration", origin="internal", objective="Beber água",
        intensity=70, priority=70, satisfaction={}, tick=1, reason="sede registrada",
    )
    result = create_biological_clearing().execute({"kind": "wait", "parameters": {"ticks": 1}})
    await store.record_action_result(result)

    entries = await existence_diary(store)
    assert [entry.source for entry in entries] == ["cycle", "goal_transition", "biology"]
    assert [entry.occurred_at for entry in entries] == sorted(entry.occurred_at for entry in entries)
    assert entries[0].source_id == str(cycle.cycle_id)
    assert entries[0].text == "A raposa aguardou por um intervalo."
    assert entries[0].day == 4
    assert entries[1].evidence["goal_id"] == "goal-1"
    assert entries[1].evidence["objective"] == "Beber água"
    assert entries[2].evidence["action_id"]
    assert (await existence_diary(store, day=4)) == [entries[0]]
    assert await existence_diary(store, day=5) == []


@pytest.mark.asyncio
async def test_diary_does_not_invent_day_and_rejects_other_session(store):
    result = create_biological_clearing().execute({"kind": "wait", "parameters": {"ticks": 1}})
    await store.record_action_result(result)
    entries = await existence_diary(store)
    assert entries
    assert all(entry.day is None for entry in entries)
    assert await existence_diary(store, day=1) == []
    with pytest.raises(ValueError, match="active session"):
        await existence_diary(store, session_id="another-session")


@pytest.mark.asyncio
async def test_diary_does_not_treat_boolean_as_virtual_day(store):
    cycle = CycleRecord(
        agent_id=store.agent_id, session_id=store.session_id,
        started_at=datetime(2026, 1, 1, tzinfo=UTC), status="completed",
        action_kind="wait", perception_tick=1,
        perception=create_biological_clearing().perceive(), simulation_time={"day": True},
    )
    await store.save_cognitive_cycle(cycle)
    entries = await existence_diary(store, day=1)
    assert entries == []
