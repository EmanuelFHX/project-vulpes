from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.perception.sensor import bearing_from
from app.schemas.contracts import ActionStatus, WorldPosition
from app.simulation.biology import BiologyConfig
from app.simulation.ecosystem import (
    ECOSYSTEM_ENVIRONMENT_ID,
    EXPECTED_IDS,
    FunctionalEcosystemManifest,
    load_functional_ecosystem,
)
from app.simulation.world import FOX_ID, create_world_from_3d_manifest
from app.simulation.world3d import Point3
from app.config import Settings
from app.experiments.live_demo import LiveDemoService
from app.live.events import LiveEventHub
from app.memory.sqlite_store import SQLiteMemoryStore
from app.api.routes import live_session_websocket


ROOT = Path(__file__).resolve().parents[2]
ECOSYSTEM_PATH = ROOT / "godot/data/ecosystem_initial_v1.json"


@pytest.fixture
def ecosystem():
    return load_functional_ecosystem(ECOSYSTEM_PATH)


def _point(manifest, position) -> WorldPosition:
    return manifest.python_position(position)


def _place_at_access(world, manifest, entity) -> None:
    fox = world._objects[FOX_ID]
    fox.position = _point(manifest, entity.interaction_position)
    fox.heading_degrees = bearing_from(fox.position, _point(manifest, entity.position))


def _action(kind: str, object_id: str) -> dict:
    return {"kind": kind, "parameters": {"target": {"object_id": object_id}}}


class _SnapshotSocket:
    def __init__(self, app) -> None:
        self.app = app
        self.client = SimpleNamespace(host="127.0.0.1")
        self.sent: list[dict] = []
        self.closed: list[tuple[int, str]] = []

    async def accept(self) -> None:
        pass

    async def send_json(self, value: dict) -> None:
        self.sent.append(value)

    async def receive(self) -> dict:
        await asyncio.sleep(0)
        return {"type": "websocket.disconnect"}

    async def close(self, code: int, reason: str = "") -> None:
        self.closed.append((code, reason))


def test_manifest_identity_population_and_access_anchors(ecosystem) -> None:
    bundle, world_manifest = ecosystem
    assert bundle.environment_id == ECOSYSTEM_ENVIRONMENT_ID
    assert bundle.geography_environment_id == "rap-world-001-geography-v2"
    assert bundle.coordinate_system == "godot_xz_to_python_xy_v2"
    assert len(bundle.objects) == 20
    assert {item.object_id for item in bundle.objects} == EXPECTED_IDS
    assert sum(item.category == "water" for item in bundle.objects) == 3
    assert sum(item.category == "food" for item in bundle.objects) == 4
    assert sum(item.category == "investigable" for item in bundle.objects) == 6
    assert sum(item.category == "structure" for item in bundle.objects) == 7
    assert world_manifest.environment_id == ECOSYSTEM_ENVIRONMENT_ID
    for item in bundle.objects:
        access = _point(world_manifest, item.interaction_position)
        assert world_manifest.contains_walkable(access.x, access.y), item.object_id
        assert world_manifest.segment_is_walkable(access, access, 0.35), item.object_id
    assert all(item.quantity == 8 for item in bundle.objects if item.category == "water")
    assert all(item.quantity == 5 for item in bundle.objects if item.category == "food")


def test_manifest_rejects_missing_duplicate_or_wrong_environment(ecosystem) -> None:
    bundle, _ = ecosystem
    data = bundle.model_dump(mode="json")
    with pytest.raises(ValueError):
        FunctionalEcosystemManifest.model_validate({**data, "environment_id": "rap-world-001-geography-v2"})
    duplicate = data["objects"].copy()
    duplicate[-1] = {**duplicate[-1], "object_id": duplicate[0]["object_id"]}
    with pytest.raises(ValueError):
        FunctionalEcosystemManifest.model_validate({**data, "objects": duplicate})
    with pytest.raises(ValueError):
        FunctionalEcosystemManifest.model_validate({**data, "objects": data["objects"][:-1]})


def test_agent_perception_does_not_receive_global_inventory_or_hidden_quantities(ecosystem) -> None:
    bundle, manifest = ecosystem
    world = create_world_from_3d_manifest(manifest, biology=BiologyConfig())
    public = world.perceive().model_dump(mode="json")
    operator = world.functional_entities_snapshot()
    assert len(operator) == 20
    assert len(public["visible_objects"]) < len(operator)
    assert "functional_entities" not in public
    assert all("quantity" not in obj for obj in public["visible_objects"])
    assert all("hidden_properties" not in obj for obj in public["visible_objects"])
    visible_ids = {item["object_ref"]["object_id"] for item in public["visible_objects"]}
    assert {item["object_id"] for item in public["resources"]} <= visible_ids


@pytest.mark.parametrize("resource_type,kind,initial,biology_field", [
    ("water", "drink", 8.0, "thirst"),
    ("food", "eat", 5.0, "hunger"),
])
def test_resource_consumption_is_authoritative_finite_and_preserves_biology(
    ecosystem, resource_type, kind, initial, biology_field
) -> None:
    bundle, manifest = ecosystem
    config = BiologyConfig(initial_thirst=80, initial_hunger=80)
    world = create_world_from_3d_manifest(manifest, biology=config)
    entity = next(item for item in bundle.objects if item.resource_type == resource_type)
    _place_at_access(world, manifest, entity)
    before = world.perceive().biology[biology_field]
    result = world.execute(_action(kind, entity.object_id))
    assert result.status == ActionStatus.SUCCEEDED
    assert world._objects[entity.object_id].state["quantity"] == initial - 1
    after = world.perceive().biology[biology_field]
    expected_restore = config.water_thirst_reduction_per_unit if kind == "drink" else config.food_hunger_reduction_per_unit
    expected_tick_rate = config.thirst_per_tick if kind == "drink" else config.hunger_per_tick
    assert after == max(0.0, before + expected_tick_rate - expected_restore)


def test_depletion_rejects_further_consumption_and_wait_does_not_regenerate(ecosystem) -> None:
    bundle, manifest = ecosystem
    world = create_world_from_3d_manifest(manifest, biology=BiologyConfig())
    entity = next(item for item in bundle.objects if item.object_id == "food-berries-01")
    _place_at_access(world, manifest, entity)
    for _ in range(5):
        assert world.execute(_action("eat", entity.object_id)).status == ActionStatus.SUCCEEDED
    before_tick = world.tick
    rejected = world.execute(_action("eat", entity.object_id))
    assert rejected.status == ActionStatus.REJECTED
    assert world._objects[entity.object_id].state["quantity"] == 0
    assert world.tick == before_tick
    assert world.execute({"kind": "wait", "parameters": {"ticks": 2}}).status == ActionStatus.SUCCEEDED
    assert world._objects[entity.object_id].state["quantity"] == 0


def test_inspection_reveals_properties_only_after_authorized_action(ecosystem) -> None:
    bundle, manifest = ecosystem
    world = create_world_from_3d_manifest(manifest, biology=BiologyConfig())
    entity = next(item for item in bundle.objects if item.object_id == "rock-01")
    _place_at_access(world, manifest, entity)
    before = world.perceive()
    target_before = next((item for item in before.visible_objects if item.object_ref.object_id == entity.object_id), None)
    if target_before is not None:
        assert target_before.discovered_properties == []
    result = world.execute(_action("inspect", entity.object_id))
    assert result.status in {ActionStatus.SUCCEEDED, ActionStatus.REJECTED}
    if result.status == ActionStatus.SUCCEEDED:
        assert result.discoveries
        assert all(discovery.object_ref.object_id == entity.object_id for discovery in result.discoveries)


@pytest.mark.parametrize("category,action,resource_type", [("water", "drink", "water"), ("food", "eat", "food")])
def test_every_resource_has_a_walkable_authorized_interaction_point(ecosystem, category, action, resource_type) -> None:
    bundle, manifest = ecosystem
    world = create_world_from_3d_manifest(manifest, biology=BiologyConfig())
    resources = [item for item in bundle.objects if item.category == category]
    assert len(resources) == (3 if category == "water" else 4)
    for entity in resources:
        _place_at_access(world, manifest, entity)
        result = world.execute(_action(action, entity.object_id))
        assert result.status == ActionStatus.SUCCEEDED, entity.object_id
        assert world._objects[entity.object_id].state["quantity"] == entity.quantity - 1


def test_all_twelve_investigable_and_structure_records_reveal_only_through_inspection(ecosystem) -> None:
    bundle, manifest = ecosystem
    world = create_world_from_3d_manifest(manifest, biology=BiologyConfig())
    targets = [item for item in bundle.objects if item.category in {"investigable", "structure"}]
    assert len(targets) == 13  # six objects and seven natural structures
    for entity in targets:
        _place_at_access(world, manifest, entity)
        before = world.perceive()
        seen = next((obj for obj in before.visible_objects if obj.object_ref.object_id == entity.object_id), None)
        if seen is not None:
            assert not seen.discovered_properties
        result = world.execute(_action("inspect", entity.object_id))
        assert result.status == ActionStatus.SUCCEEDED, entity.object_id
        assert result.discoveries, entity.object_id
        assert all(item.object_ref.object_id == entity.object_id for item in result.discoveries)


def test_disconnected_shelter_is_retained_without_fabricated_route(ecosystem) -> None:
    bundle, manifest = ecosystem
    shelter = next(item for item in bundle.objects if item.object_id == "rock-shelter-02")
    spawn = manifest.python_position(manifest.fox_spawn_markers[0])
    access = _point(manifest, shelter.interaction_position)
    assert manifest.contains_walkable(access.x, access.y)
    assert shelter.accessibility["connected_to_spawn_by_validated_grid"] is False
    assert not manifest.segment_is_walkable(spawn, access, 0.35)
    world = create_world_from_3d_manifest(manifest)
    assert not world._path_is_clear(spawn, access, world._objects[shelter.object_id])
    initial_position = world._objects[FOX_ID].position.model_copy(deep=True)
    rejected = world.execute({"kind": "approach", "parameters": {"target": {"object_id": shelter.object_id}}})
    assert rejected.status == ActionStatus.REJECTED
    assert world._objects[FOX_ID].position == initial_position
    assert shelter.object_id in {item.object_id for item in world.internal_snapshot().objects}
    assert shelter.object_id not in {item.object_ref.object_id for item in world.perceive().visible_objects}


def test_backend_rejects_direct_step_across_river_shore_mask(ecosystem) -> None:
    _, manifest = ecosystem
    start = WorldPosition(x=64.25, y=15.0)
    blocked = WorldPosition(x=64.5, y=15.0)
    height = manifest.height_at(start.x, start.y)
    assert height is not None and manifest.contains_walkable(start.x, start.y)
    assert not manifest.contains_walkable(blocked.x, blocked.y)
    trial_manifest = manifest.model_copy(update={
        "fox_spawn_markers": [Point3(x=start.x, y=height, z=-start.y)],
    })
    world = create_world_from_3d_manifest(trial_manifest)
    initial = world._objects[FOX_ID].position.model_copy(deep=True)
    result = world.execute({"kind": "approach", "parameters": {"position": blocked.model_dump()}})
    assert result.status == ActionStatus.REJECTED
    assert result.error_code.value == "blocked"
    assert world._objects[FOX_ID].position == initial


@pytest.mark.asyncio
async def test_spatial_memory_uses_only_the_effective_ecosystem_environment(ecosystem, tmp_path) -> None:
    bundle, manifest = ecosystem
    world = create_world_from_3d_manifest(manifest)
    store = await SQLiteMemoryStore.open(tmp_path / "spatial-ecosystem-disposable.sqlite3", agent_id="ecosystem-test")
    try:
        _place_at_access(world, manifest, next(item for item in bundle.objects if item.object_id == "water-river-01"))
        result = world.execute({"kind": "wait", "parameters": {"ticks": 1}})
        await store.record_action_result(result)
        current, _ = await store.spatial_context(
            ECOSYSTEM_ENVIRONMENT_ID, current_tick=world.tick, current_x=0, current_y=0,
        )
        historical_geo, _ = await store.spatial_context(
            "rap-world-001-geography-v2", current_tick=world.tick, current_x=0, current_y=0,
        )
        assert current["environment_id"] == ECOSYSTEM_ENVIRONMENT_ID
        assert current["known_places"]
        assert historical_geo["known_places"] == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_live_snapshot_reconciles_mutable_quantities_without_advancing_clock(tmp_path) -> None:
    service = LiveDemoService(
        Settings(_env_file=None), LiveEventHub(), tmp_path / "ecosystem-disposable.sqlite3",
        ECOSYSTEM_PATH,
    )
    session = await service.create_session("world3d", start_time="06:00")
    first = await service.snapshot_payload(session.session_id)
    assert first is not None
    assert first["spatial"]["environment_id"] == ECOSYSTEM_ENVIRONMENT_ID
    assert len(first["functional_entities"]) == 20
    assert first["simulation_time"]["revision"] == 0

    assert service.world is not None
    entity = next(item for item in service.world.internal_snapshot().objects if item.object_id == "water-lake-01")
    source = next(item for item in service.world._objects.values() if item.object_id == entity.object_id)
    source.state["quantity"] = 7.0  # Mock an already-confirmed authoritative consumption.

    recovered = await service.snapshot_payload(session.session_id)
    repeated = await service.snapshot_payload(session.session_id)
    assert recovered is not None and repeated is not None
    lake = next(item for item in recovered["functional_entities"] if item["object_id"] == "water-lake-01")
    repeated_lake = next(item for item in repeated["functional_entities"] if item["object_id"] == "water-lake-01")
    assert lake["initial_quantity"] == 8 and lake["quantity"] == 7
    assert repeated_lake["quantity"] == 7
    assert recovered["simulation_time"]["revision"] == first["simulation_time"]["revision"]
    await service.close()


@pytest.mark.asyncio
async def test_ecosystem_websocket_reconnect_returns_authoritative_resource_snapshot(tmp_path) -> None:
    hub = LiveEventHub()
    service = LiveDemoService(
        Settings(_env_file=None), hub, tmp_path / "ecosystem-ws-disposable.sqlite3", ECOSYSTEM_PATH,
    )
    session = await service.create_session("world3d", start_time="06:00")
    app = SimpleNamespace(state=SimpleNamespace(live_events=hub, live_demo=service))
    try:
        first = _SnapshotSocket(app)
        await live_session_websocket(first, session.session_id)
        initial = first.sent[0]["payload"]
        assert first.sent[0]["event_type"] == "session.snapshot"
        assert initial["spatial"]["environment_id"] == ECOSYSTEM_ENVIRONMENT_ID
        assert len(initial["functional_entities"]) == 20
        assert initial["simulation_time"]["revision"] == 0

        assert service.world is not None
        water = service.world._objects["water-river-01"]
        assert water.interaction_position is not None
        fox = service.world._objects[FOX_ID]
        fox.position = water.interaction_position.model_copy(deep=True)
        fox.heading_degrees = bearing_from(fox.position, water.position)
        queue = hub.subscribe(session.session_id)
        job = await service.start_run(session.session_id, cycles=2)
        await service._job_task
        assert service.job_state(session.session_id, job.job_id).status == "completed"
        assert service.provider is not None and service.provider.calls == 2
        assert service.world._objects["water-river-01"].state["quantity"] == 7
        events = [queue.get_nowait() for _ in range(queue.qsize())]
        consumed = next(event for event in events if event.event_type == "environment.resource.consumed")
        assert consumed.payload["event"]["data"]["remaining"] == 7
        second = _SnapshotSocket(app)
        await live_session_websocket(second, session.session_id)
        recovered = second.sent[0]["payload"]
        water_snapshot = next(item for item in recovered["functional_entities"] if item["object_id"] == "water-river-01")
        assert water_snapshot["initial_quantity"] == 8 and water_snapshot["quantity"] == 7
        assert recovered["simulation_time"]["revision"] == 2
        hub.unsubscribe(session.session_id, queue)
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_offline_live_backend_drinks_each_water_source(tmp_path) -> None:
    """Exercise the bounded supervised service with its real scripted offline provider."""
    service = LiveDemoService(
        Settings(_env_file=None), LiveEventHub(), tmp_path / "water-integration-disposable.sqlite3",
        ECOSYSTEM_PATH,
    )
    try:
        bundle, manifest = load_functional_ecosystem(ECOSYSTEM_PATH)
        for entity in (item for item in bundle.objects if item.resource_type == "water"):
            session = await service.create_session("world3d", start_time="06:00")
            assert service.world is not None
            _place_at_access(service.world, manifest, entity)
            service.world._biology.thirst = 80.0
            service._world3d_water_id = entity.object_id

            queue = service.events.subscribe(session.session_id)
            job = await service.start_run(session.session_id, cycles=2)
            assert service._job_task is not None
            await service._job_task

            assert service.job_state(session.session_id, job.job_id).status == "completed"
            assert service.provider is not None and service.provider.calls == 2
            assert service.world._objects[entity.object_id].state["quantity"] == 7.0
            biology_config = service.world._biology_config
            assert biology_config is not None
            assert service.world.perceive().biology["thirst"] == pytest.approx(
                80.0 + 2 * biology_config.thirst_per_tick - biology_config.water_thirst_reduction_per_unit
            )
            assert (await service.memory.simulation_clock_state())["revision"] == 2
            events = [queue.get_nowait() for _ in range(queue.qsize())]
            consumed = next(event for event in events if event.event_type == "environment.resource.consumed")
            assert consumed.payload["event"]["object_ref"]["object_id"] == entity.object_id
            assert consumed.payload["event"]["data"]["remaining"] == 7.0
            service.events.unsubscribe(session.session_id, queue)
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_backend_restart_creates_new_session_instead_of_resuming_world_state(tmp_path) -> None:
    database = tmp_path / "world-restart-disposable.sqlite3"
    first_service = LiveDemoService(
        Settings(_env_file=None), LiveEventHub(), database, ECOSYSTEM_PATH,
    )
    try:
        first_session = await first_service.create_session("world3d", start_time="06:00")
        assert first_service.world is not None
        bundle, geography = load_functional_ecosystem(ECOSYSTEM_PATH)
        water_entity = next(item for item in bundle.objects if item.object_id == "water-river-01")
        _place_at_access(
            first_service.world,
            geography,
            water_entity,
        )
        first_service.world._biology.thirst = 80.0
        first_service._world3d_water_id = "water-river-01"
        first_job = await first_service.start_run(first_session.session_id, cycles=2)
        assert first_service._job_task is not None
        await first_service._job_task
        assert first_service.job_state(first_session.session_id, first_job.job_id).status == "completed"
        assert first_service.world._objects["water-river-01"].state["quantity"] == 7.0
        assert (await first_service.memory.simulation_clock_state())["revision"] == 2
    finally:
        await first_service.close()

    restarted_service = LiveDemoService(
        Settings(_env_file=None), LiveEventHub(), database, ECOSYSTEM_PATH,
    )
    try:
        assert await restarted_service.snapshot_payload(first_session.session_id) is None
        restarted_session = await restarted_service.create_session("world3d", start_time="06:00")
        assert restarted_session.session_id != first_session.session_id
        assert restarted_service.world is not None
        assert restarted_service.world._objects["water-river-01"].state["quantity"] == 8.0
        assert (await restarted_service.memory.simulation_clock_state())["revision"] == 0
    finally:
        await restarted_service.close()
