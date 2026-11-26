import pytest

from app.experiments.biological_demo import run_demo


@pytest.mark.asyncio
async def test_offline_demo_exercises_and_persists_biological_effects(tmp_path):
    records = await run_demo(tmp_path / "throwaway-biology.sqlite3")
    steps = {record["step"]: record for record in records}
    assert set(steps) >= {"initial", "time_passage", "approach_water", "drink",
                          "approach_food", "eat", "rest", "persisted"}
    initial = steps["initial"]["state"]["biology"]
    assert (initial["health"], initial["energy"], initial["hunger"], initial["thirst"]) == (100, 100, 20, 25)
    assert steps["time_passage"]["state"]["biology"]["hunger"] > initial["hunger"]
    assert steps["approach_water"]["biological_transition"]["delta"]["energy"] < 0
    assert steps["drink"]["biological_transition"]["state_after"]["thirst"] < steps["drink"]["biological_transition"]["state_before"]["thirst"]
    assert steps["eat"]["biological_transition"]["state_after"]["hunger"] < steps["eat"]["biological_transition"]["state_before"]["hunger"]
    assert steps["rest"]["state"]["biology"]["energy"] > steps["eat"]["state"]["biology"]["energy"]
    assert steps["persisted"]["biological_event_count"] >= 6
