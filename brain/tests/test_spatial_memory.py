from __future__ import annotations

import json

import pytest

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.base import ModelFinalResponse
from app.schemas.contracts import WorldPosition
from app.simulation.world import create_biological_clearing, create_experimental_clearing


class PromptProvider:
    provider_id = "offline.spatial-test"

    def __init__(self, response: dict) -> None:
        self.response = response
        self.prompts: list[str] = []

    async def complete(self, prompt: str) -> ModelFinalResponse:
        self.prompts.append(prompt)
        return ModelFinalResponse(final_response=json.dumps({
            "objective": "Explorar com base em lembranças",
            "action": self.response,
            "operational_rationale": "A opção foi fornecida pelo contexto.",
            "hypothesis": None,
        }))


@pytest.fixture
async def store(tmp_path):
    value = await SQLiteMemoryStore.open(tmp_path / "spatial.sqlite3", agent_id="spatial-fox")
    yield value
    await value.close()


@pytest.mark.asyncio
async def test_perception_creates_partial_map_and_visit_evidence(store):
    world = create_experimental_clearing()
    result = world.execute({"kind": "wait", "parameters": {"ticks": 1}})
    await store.record_action_result(result)

    spatial, metrics = await store.spatial_context(
        world.environment_id, current_tick=1, current_x=0, current_y=0,
    )
    known = {place["object_id"]: place for place in spatial["known_places"]}
    assert {"stone-01", "tree-01", "bush-01"} <= set(known)
    assert "structure-01" not in known
    assert spatial["visited_positions"] == [{"x": 0.0, "y": 0.0, "tick": 1}]
    assert known["stone-01"]["x"] == pytest.approx(3.0)
    assert known["stone-01"]["observation_count"] == 1
    assert metrics["candidates"] == 3

    await store.record_action_result(result)
    refreshed, _ = await store.spatial_context(
        world.environment_id, current_tick=1, current_x=0, current_y=0,
    )
    assert next(p for p in refreshed["known_places"] if p["object_id"] == "stone-01")[
        "observation_count"
    ] == 1


@pytest.mark.asyncio
async def test_spatial_memory_is_scoped_to_agent_and_environment(tmp_path):
    path = tmp_path / "shared-spatial.sqlite3"
    first = await SQLiteMemoryStore.open(
        path, agent_id="fox-a", session_id="spatial-session-a",
        learning_continuity_id="fox-lineage-a",
    )
    world = create_experimental_clearing()
    await first.record_action_result(world.execute({"kind": "wait", "parameters": {}}))
    await first.close()

    resumed = await SQLiteMemoryStore.open(
        path, agent_id="fox-a", session_id="spatial-session-b",
    )
    continued = await SQLiteMemoryStore.open(
        path, agent_id="fox-a", session_id="spatial-session-c",
        learning_continuity_id="fox-lineage-a",
    )
    other_agent = await SQLiteMemoryStore.open(
        path, agent_id="fox-b", session_id="spatial-session-d",
        learning_continuity_id="fox-lineage-a",
    )
    try:
        same_environment, _ = await resumed.spatial_context(
            "clearing-v1", current_tick=1, current_x=0, current_y=0,
        )
        continued_environment, _ = await continued.spatial_context(
            "clearing-v1", current_tick=1, current_x=0, current_y=0,
        )
        other_environment, _ = await resumed.spatial_context(
            "biological-clearing-v1", current_tick=1, current_x=0, current_y=0,
        )
        other_fox, _ = await other_agent.spatial_context(
            "clearing-v1", current_tick=1, current_x=0, current_y=0,
        )
        assert same_environment["known_places"] == []
        assert continued_environment["known_places"]
        assert other_environment["known_places"] == []
        assert other_fox["known_places"] == []
    finally:
        await resumed.close()
        await continued.close()
        await other_agent.close()


@pytest.mark.asyncio
async def test_spatial_continuity_is_explicit_and_does_not_leak_to_unlinked_sessions(tmp_path):
    path = tmp_path / "spatial-lineage.sqlite3"
    first = await SQLiteMemoryStore.open(
        path, agent_id="fox-lineage", session_id="lineage-session-a",
        learning_continuity_id="same-fox",
    )
    world = create_experimental_clearing()
    await first.record_action_result(world.execute({"kind": "wait", "parameters": {}}))
    await first.close()

    linked = await SQLiteMemoryStore.open(
        path, agent_id="fox-lineage", session_id="lineage-session-b",
        learning_continuity_id="same-fox",
    )
    newer_world = create_experimental_clearing(
        object_positions={"stone-01": WorldPosition(x=4, y=0)},
    )
    await linked.record_action_result(newer_world.execute({"kind": "wait", "parameters": {}}))
    unlinked = await SQLiteMemoryStore.open(
        path, agent_id="fox-lineage", session_id="lineage-session-c",
    )
    try:
        with pytest.raises(MemoryStoreError, match="continuity identity cannot be changed"):
            await SQLiteMemoryStore.open(
                path, agent_id="fox-lineage", session_id="lineage-session-b",
                learning_continuity_id="different-fox",
            )
        linked_map, _ = await linked.spatial_context(
            "clearing-v1", current_tick=1, current_x=0, current_y=0,
        )
        unlinked_map, _ = await unlinked.spatial_context(
            "clearing-v1", current_tick=1, current_x=0, current_y=0,
        )
        assert {item["object_id"] for item in linked_map["known_places"]} >= {
            "stone-01", "tree-01", "bush-01",
        }
        assert len({item["object_id"] for item in linked_map["known_places"]}) == len(
            linked_map["known_places"]
        )
        assert next(item for item in linked_map["known_places"]
                    if item["object_id"] == "stone-01")["x"] == pytest.approx(4.0)
        assert unlinked_map["known_places"] == []
    finally:
        await linked.close()
        await unlinked.close()


@pytest.mark.asyncio
async def test_stale_resource_is_not_claimed_current_and_hidden_changes_are_not_read(store):
    world = create_biological_clearing()
    observed = world.execute({"kind": "wait", "parameters": {"ticks": 1}})
    await store.record_action_result(observed)
    # Simulate an authoritative world change while the fox cannot perceive it.
    world._objects["water-01"].state["quantity"] = 0.0
    world._objects["fox-01"] = world._objects["fox-01"].model_copy(
        update={"position": WorldPosition(x=18, y=18)}, deep=True,
    )
    away = world.execute({"kind": "wait", "parameters": {"ticks": 30}})
    await store.record_action_result(away)
    spatial, _ = await store.spatial_context(
        world.environment_id, current_tick=31, current_x=18, current_y=18, max_age_ticks=10,
    )
    water = next(place for place in spatial["known_places"] if place["object_id"] == "water-01")
    assert water["stale"] is True
    assert water["availability"] is True
    assert water["last_observed_availability"] is True
    assert water["availability_currently_known"] is False
    assert water["known_state"]["resource"]["quantity"] == 4.0

    world._objects["fox-01"] = world._objects["fox-01"].model_copy(
        update={"position": WorldPosition(x=1.5, y=0.5)}, deep=True,
    )
    seen_again = world.execute({"kind": "observe", "parameters": {}})
    await store.record_action_result(seen_again)
    renewed, _ = await store.spatial_context(
        world.environment_id, current_tick=32, current_x=1.5, current_y=0.5,
    )
    refreshed = next(place for place in renewed["known_places"] if place["object_id"] == "water-01")
    assert refreshed["stale"] is False
    assert refreshed["availability"] is False
    assert refreshed["known_state"]["resource"]["quantity"] == 0.0


@pytest.mark.asyncio
async def test_large_spatial_map_is_ranked_bounded_and_serializable(store):
    async with store._lock:
        for index in range(75):
            await store._db.execute(
                """INSERT INTO spatial_places_scoped
                (agent_id,environment_id,session_id,object_id,object_kind,estimated_x,estimated_y,uncertainty_m,
                 first_observed_tick,last_observed_tick,observation_count,known_state_json,availability,
                 evidence_event_id,source_cycle_id,observed_at)
                VALUES (?,?,?,?,?,?,?,?,0,0,1,'{}',NULL,NULL,NULL,?)""",
                (store.agent_id, "clearing-v1", store.session_id, f"synthetic-{index:03d}", "object",
                 float(index), 0.0, 0.25, "2026-11-26T00:00:00+00:00"),
            )
        await store._db.commit()
    spatial, metrics = await store.spatial_context(
        "clearing-v1", current_tick=0, current_x=0, current_y=0, limit=5,
    )
    serialized = json.dumps(spatial, ensure_ascii=False)
    assert len(spatial["known_places"]) == 5
    assert metrics == {"candidates": 75, "selected": 5, "omitted": 70}
    assert "synthetic-000" in serialized
    assert "synthetic-074" not in serialized


@pytest.mark.asyncio
async def test_motivational_spatial_ranking_includes_old_relevant_records_beyond_200(store):
    async with store._lock:
        for index in range(220):
            await store._db.execute(
                """INSERT INTO spatial_places_scoped
                (agent_id,environment_id,session_id,object_id,object_kind,estimated_x,estimated_y,uncertainty_m,
                 first_observed_tick,last_observed_tick,observation_count,known_state_json,availability,
                 evidence_event_id,source_cycle_id,observed_at)
                VALUES (?,?,?,?,?,?,?,?,0,0,1,'{}',NULL,NULL,NULL,?)""",
                (store.agent_id, "clearing-v1", store.session_id, f"ordinary-{index:03d}", "object",
                 float(index), 0.0, 0.25, f"2026-11-{1 + index % 25:02d}T00:00:00+00:00"),
            )
        await store._db.execute(
            """INSERT INTO spatial_places_scoped
            (agent_id,environment_id,session_id,object_id,object_kind,estimated_x,estimated_y,uncertainty_m,
             first_observed_tick,last_observed_tick,observation_count,known_state_json,availability,
             evidence_event_id,source_cycle_id,observed_at)
            VALUES (?,?,?,?,?,?,?,?,0,0,1,'{}',1,NULL,NULL,?)""",
            (store.agent_id, "clearing-v1", store.session_id, "water-prior", "water",
             100.0, 100.0, 0.25, "2026-01-01T00:00:00+00:00"),
        )
        await store._db.commit()
    spatial, metrics = await store.spatial_context(
        "clearing-v1", current_tick=0, current_x=0, current_y=0,
        motivation="hydration", limit=1,
    )
    assert spatial["known_places"][0]["object_id"] == "water-prior"
    assert metrics == {"candidates": 221, "selected": 1, "omitted": 220}


@pytest.mark.asyncio
async def test_known_destination_context_navigates_by_short_validated_waypoint(store):
    first_world = create_experimental_clearing()
    await store.record_action_result(first_world.execute({"kind": "wait", "parameters": {}}))
    action = {"kind": "approach", "parameters": {
        "position": {"x": -7.0, "y": 0.0}, "memory_object_id": "stone-01",
    }}
    provider = PromptProvider(action)
    world = create_experimental_clearing(
        fox_position=WorldPosition(x=-10.0, y=0.0),
        object_positions={"stone-01": WorldPosition(x=3.0, y=0.0)},
    )
    runtime = CognitiveOrchestrator(world, store, provider, Settings(_env_file=None))
    cycle = await runtime.run_manual()
    context = json.loads(provider.prompts[0].split("CONTEXTO:\n", 1)[1])

    assert cycle.status == "completed"
    assert cycle.action_kind == "approach"
    assert cycle.result_status == "succeeded"
    remembered = context["spatial_memory"]["remembered_places_outside_current_perception"]
    assert any(place["object_id"] == "stone-01" and place["source"] == "spatial_memory"
               for place in remembered)
    option = next(option for option in context["available_actions"]
                  if option.get("memory_object_id") == "stone-01")
    assert option["position"] == action["parameters"]["position"]
    assert cycle.result_perception.fox_position == WorldPosition(x=-7.0, y=0.0)
    assert "stone-01" not in {
        obj.object_ref.object_id for obj in cycle.result_perception.visible_objects
    }


@pytest.mark.asyncio
async def test_spatial_live_events_are_published_once_after_persistence(store):
    emitted: list[tuple[str, dict]] = []
    provider = PromptProvider({"kind": "wait", "parameters": {"ticks": 1}})
    world = create_experimental_clearing()
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None),
        event_publisher=lambda _sid, kind, payload: emitted.append((kind, payload)),
    )
    cycle = await runtime.run_manual()
    names = [kind for kind, _ in emitted]
    assert cycle.status == "completed"
    assert names.count("spatial.observed") == 1
    assert names.count("spatial.updated") == 1
    for kind in ("spatial.observed", "spatial.updated"):
        payload = next(payload for name, payload in emitted if name == kind)
        assert payload["cycle_id"] == str(cycle.cycle_id)
        assert payload["spatial"]["environment_id"] == world.environment_id


def test_unremembered_and_overlong_navigation_are_rejected_atomically():
    world = create_experimental_clearing(
        object_positions={"stone-01": WorldPosition(x=10, y=10)},
    )
    before = world.internal_snapshot().model_dump_json()
    unknown = world.execute({"kind": "approach", "parameters": {
        "position": {"x": 3.0, "y": 0.0}, "memory_object_id": "stone-01",
    }})
    assert unknown.status.value == "rejected"
    assert world.internal_snapshot().model_dump_json() == before

    too_far = world.execute({"kind": "approach", "parameters": {
        "position": {"x": 4.0, "y": 0.0}, "memory_object_id": "stone-01",
    }}, known_destinations={"stone-01": WorldPosition(x=10, y=0)})
    assert too_far.status.value == "rejected"
    assert world.internal_snapshot().model_dump_json() == before


def test_exploration_waypoints_are_bounded_and_do_not_describe_hidden_objects():
    world = create_experimental_clearing()
    waypoints = world.exploration_waypoints()
    assert waypoints
    assert all(0 < ((point.x ** 2 + point.y ** 2) ** 0.5) <= world.navigation_step_m + 1e-6
               for point in waypoints)
    fox = world._objects["fox-01"]
    assert all(world._path_is_clear(fox.position, point, None) for point in waypoints)
