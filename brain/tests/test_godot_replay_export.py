import json
import sqlite3

import pytest

from app.experiments.godot_replay_export import (
    EXPERIMENT_ID,
    ReplayExportError,
    build_replay,
    export_replay,
)


@pytest.fixture
def e003_database(tmp_path):
    path = tmp_path / "experiment.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE experiment_budgets (
            experiment_id TEXT, agent_id TEXT, session_id TEXT,
            max_calls INTEGER, calls_reserved INTEGER, status TEXT
        );
        CREATE TABLE cognitive_cycles (
            cycle_id TEXT, session_id TEXT, agent_id TEXT,
            started_at TEXT, payload_json TEXT, experiment_id TEXT
        );
        CREATE TABLE action_events (
            event_id TEXT, cycle_id TEXT, kind TEXT, tick INTEGER,
            object_id TEXT, payload_json TEXT
        );
        CREATE TABLE discoveries (
            discovery_id TEXT, source_event_id TEXT, object_id TEXT,
            property_key TEXT, property_value TEXT, description TEXT, tick INTEGER
        );
        CREATE TABLE experiment_call_attempts (
            experiment_id TEXT, ordinal INTEGER, outcome TEXT
        );
        """
    )
    session = "isolated-session"
    connection.execute(
        "INSERT INTO experiment_budgets VALUES (?, ?, ?, ?, ?, ?)",
        (EXPERIMENT_ID, "agent", session, 3, 3, "exhausted"),
    )
    empty_perception = {
        "tick": 0,
        "fox_position": {"x": 0, "y": 0},
        "fox_heading_degrees": 0,
        "visible_objects": [],
    }
    for index in range(3):
        payload = {
            "status": "completed",
            "objective": "observe",
            "perception": empty_perception,
            "action_kind": "wait",
            "action_parameters": {},
            "result_status": "succeeded",
            "result_perception": empty_perception,
        }
        connection.execute(
            "INSERT INTO cognitive_cycles VALUES (?, ?, ?, ?, ?, ?)",
            (f"cycle-{index}", session, "agent", f"2026-01-01T00:00:0{index}Z", json.dumps(payload), EXPERIMENT_ID),
        )
        connection.execute(
            "INSERT INTO experiment_call_attempts VALUES (?, ?, ?)",
            (EXPERIMENT_ID, index + 1, "succeeded"),
        )
    connection.commit()
    connection.close()
    return path


def test_export_replays_persisted_cycles_and_maps_coordinates(e003_database):
    replay = build_replay(e003_database)

    assert replay["experiment_id"] == EXPERIMENT_ID
    assert len(replay["cycles"]) == 3
    assert replay["cycles"][0]["perception"]["fox_position"]["godot_3d"] == {
        "x": 0.0, "y": 0.0, "z": 0.0
    }
    assert all(item["visual_only_layout"] for item in replay["scene_objects"])
    assert "reasoning_content" not in json.dumps(replay)
    assert "basalt" not in json.dumps(replay["cycles"][0]["perception"]).lower()


def test_exporter_does_not_modify_source_database(e003_database, tmp_path):
    before = e003_database.read_bytes()
    export_replay(e003_database, tmp_path / "replay.json")
    assert e003_database.read_bytes() == before


def test_export_rejects_incomplete_history(e003_database):
    with sqlite3.connect(e003_database) as connection:
        connection.execute("DELETE FROM cognitive_cycles WHERE cycle_id='cycle-2'")

    with pytest.raises(ReplayExportError, match="exactly three"):
        build_replay(e003_database)


def test_export_keeps_discovery_tied_to_its_source_event(e003_database):
    with sqlite3.connect(e003_database) as connection:
        connection.execute(
            "UPDATE cognitive_cycles SET payload_json=? WHERE cycle_id='cycle-1'",
            (json.dumps({
                "status": "completed", "objective": "inspect", "perception": None,
                "action_kind": "inspect", "action_parameters": {},
                "result_status": "succeeded", "result_perception": None,
            }),),
        )
        connection.execute(
            "INSERT INTO action_events VALUES (?, ?, ?, ?, ?, ?)",
            ("event-1", "cycle-1", "inspect", 1, "stone-01", "{}"),
        )
        connection.execute(
            "INSERT INTO discoveries VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("discovery-1", "event-1", "stone-01", "composition", "basalt", "Basalt", 1),
        )

    replay = build_replay(e003_database)
    discovery = replay["cycles"][1]["result"]["discoveries"][0]
    assert discovery["source_event_id"] == "event-1"
    assert discovery["property"]["value"] == "basalt"
    assert discovery["property"]["description"] == "Basalt"
