from app.schemas.contracts import ActionStatus, WorldPosition
from app.simulation.world import create_biological_clearing, create_experimental_clearing


def _action(kind: str, **parameters):
    return {"kind": kind, "parameters": parameters}


def test_biological_scenario_does_not_change_historical_clearing():
    historical = create_experimental_clearing()
    biological = create_biological_clearing()
    assert historical.perceive().biology is None
    assert historical.perceive().resources == []
    initial_biology = biological.perceive().biology
    assert (initial_biology["health"], initial_biology["energy"],
            initial_biology["hunger"], initial_biology["thirst"]) == (100, 100, 20, 25)
    assert initial_biology["levels"]["hunger"] == "normal"
    assert {r["object_id"] for r in biological.perceive().resources} == {
        "water-01", "food-01",
    }


def test_world_updates_metabolism_once_for_action_and_wait_ticks():
    world = create_biological_clearing()
    initial = world.perceive().biology
    moved = world.execute(_action("approach", target={"object_id": "water-01"}))
    assert moved.status == ActionStatus.SUCCEEDED
    assert moved.biological_transition["ticks_advanced"] == 1
    assert moved.state.tick == 1
    assert moved.state.biology["hunger"] == initial["hunger"] + 1
    assert moved.state.biology["thirst"] == initial["thirst"] + 1.25
    assert moved.biological_transition["delta"]["energy"] < 0

    waited = world.execute(_action("wait", ticks=3))
    assert waited.state.tick == 4
    assert waited.biological_transition["ticks_advanced"] == 3
    assert waited.state.biology["hunger"] == initial["hunger"] + 4


def test_resource_consumption_is_visibility_range_and_stock_limited():
    world = create_biological_clearing()
    rejected = world.execute(_action("drink", target={"object_id": "water-01"}))
    assert rejected.status == ActionStatus.REJECTED
    assert world.perceive().biology["thirst"] == 25
    world.execute(_action("approach", target={"object_id": "water-01"}))
    consumed = world.execute(_action("drink", target={"object_id": "water-01"}))
    assert consumed.status == ActionStatus.SUCCEEDED
    assert consumed.biological_transition["resource_units_consumed"] == 1
    assert consumed.state.biology["thirst"] < 25
    for _ in range(3):
        world.execute(_action("drink", target={"object_id": "water-01"}))
    exhausted = world.execute(_action("drink", target={"object_id": "water-01"}))
    assert exhausted.status == ActionStatus.REJECTED


def test_food_rest_and_incapacitated_state_follow_backend_rules():
    world = create_biological_clearing()
    world.execute(_action("approach", target={"object_id": "food-01"}))
    before = world.perceive().biology
    ate = world.execute(_action("eat", target={"object_id": "food-01"}))
    assert ate.status == ActionStatus.SUCCEEDED
    assert ate.state.biology["hunger"] < before["hunger"] + 1
    world._biology = world._biology.model_copy(update={"energy": 40})
    rested = world.execute(_action("rest", ticks=2))
    assert rested.state.biology["energy"] == 55
    assert rested.biological_transition["resource_units_consumed"] == 0
    biology_event = next(event for event in rested.events if event.kind == "biology.changed")
    assert biology_event.data["resource_units_consumed"] == 0
    assert rested.state.biology["hunger"] == ate.state.biology["hunger"] + 2
    world._biology = world._biology.model_copy(update={"health": 0})
    position = world.perceive().fox_position
    disabled = world.execute(_action("approach", position=WorldPosition(x=0, y=0).model_dump()))
    assert disabled.status == ActionStatus.REJECTED
    wait = next(option for option in world.available_actions() if option.kind == "wait")
    assert not wait.available
    assert world.perceive().fox_position == position
