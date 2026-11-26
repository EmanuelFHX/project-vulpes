"""Export the persisted E-003 Phase B audit as a read-only Godot replay JSON."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

EXPERIMENT_ID = "E-003-phase-B"
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE = ROOT / "data" / "experiments" / "E-003-phase-B.sqlite3"
DEFAULT_OUTPUT = ROOT / "godot" / "data" / "e003_phase_b_replay.json"
logger = logging.getLogger(__name__)

# Static art layout matches RAP-003 defaults. Action, perception and discovery history
# always come from SQLite. This list contains no physical/hidden properties.
RAP003_VISUAL_LAYOUT: tuple[dict[str, Any], ...] = (
    {
        "object_id": "stone-01", "kind": "stone", "x": 3.0, "y": 0.0,
        "appearance": "Objeto cinza, irregular e baixo.",
    },
    {
        "object_id": "tree-01", "kind": "tree", "x": 5.0, "y": 2.5,
        "appearance": "Forma alta com tronco marrom e copa verde.",
    },
    {
        "object_id": "bush-01", "kind": "bush", "x": 2.0, "y": -3.0,
        "appearance": "Volume verde e denso próximo ao solo.",
    },
    {
        "object_id": "structure-01", "kind": "structure", "x": -4.0, "y": 0.0,
        "appearance": "Volume retangular marrom com uma abertura escura.",
    },
)


class ReplayExportError(RuntimeError):
    """The E-003 database lacks a complete, safe replay record."""


def _position_record(position: dict[str, Any]) -> dict[str, dict[str, float]]:
    x = float(position["x"])
    y = float(position["y"])
    return {
        "python_2d": {"x": x, "y": y},
        "godot_3d": {"x": x, "y": 0.0, "z": y},
    }


def _perception_state(state: dict[str, Any] | None) -> dict[str, Any] | None:
    if state is None:
        return None
    return {
        "tick": state["tick"],
        "fox_position": _position_record(state["fox_position"]),
        "fox_heading_degrees": state["fox_heading_degrees"],
        "visible_objects": [
            {
                "object_id": item["object_ref"]["object_id"],
                "distance_m": item["distance_m"],
                "bearing_degrees": item["bearing_degrees"],
                "appearance": item["appearance"],
                "apparent_properties": item["apparent_properties"],
                "apparent_state": item["apparent_state"],
                "discovered_properties": item["discovered_properties"],
            }
            for item in state["visible_objects"]
        ],
    }


def _connect_read_only(database_path: Path) -> sqlite3.Connection:
    resolved = database_path.resolve()
    if not resolved.is_file():
        raise ReplayExportError("E-003 Phase B database does not exist.")
    connection = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


def build_replay(database_path: Path = DEFAULT_DATABASE) -> dict[str, Any]:
    """Read the experiment database without writes and build a minimal replay document."""
    try:
        with _connect_read_only(database_path) as connection:
            budget_row = connection.execute(
                """SELECT experiment_id,agent_id,session_id,max_calls,calls_reserved,status
                FROM experiment_budgets WHERE experiment_id=?""",
                (EXPERIMENT_ID,),
            ).fetchone()
            if budget_row is None or budget_row["calls_reserved"] != 3:
                raise ReplayExportError("E-003 Phase B does not contain its complete three-call budget.")

            cycles = connection.execute(
                """SELECT cycle_id,session_id,agent_id,started_at,payload_json
                FROM cognitive_cycles WHERE experiment_id=? ORDER BY started_at,cycle_id""",
                (EXPERIMENT_ID,),
            ).fetchall()
            if len(cycles) != 3:
                raise ReplayExportError("E-003 Phase B replay requires exactly three persisted cycles.")

            cycle_ids = [row["cycle_id"] for row in cycles]
            if any(row["session_id"] != budget_row["session_id"] for row in cycles):
                raise ReplayExportError("Cycle session does not match the E-003 budget session.")

            placeholders = ",".join("?" for _ in cycle_ids)
            event_rows = connection.execute(
                f"""SELECT event_id,cycle_id,kind,tick,object_id,payload_json
                FROM action_events WHERE cycle_id IN ({placeholders})
                ORDER BY tick,event_id""",
                tuple(cycle_ids),
            ).fetchall()
            events_by_cycle: dict[str, list[dict[str, Any]]] = {cycle_id: [] for cycle_id in cycle_ids}
            event_cycle_ids: dict[str, str] = {}
            for row in event_rows:
                event_cycle_ids[row["event_id"]] = row["cycle_id"]
                raw_payload = json.loads(row["payload_json"])
                # Export only known, observable movement coordinates. Event payloads are
                # not trusted as a channel for arbitrary simulator internals.
                safe_payload: dict[str, Any] = {}
                if row["kind"] == "approach":
                    for key in ("from", "to"):
                        point = raw_payload.get(key)
                        if isinstance(point, dict) and {"x", "y"}.issubset(point):
                            safe_payload[key] = {"x": float(point["x"]), "y": float(point["y"])}
                events_by_cycle[row["cycle_id"]].append({
                    "event_id": row["event_id"],
                    "kind": row["kind"],
                    "tick": row["tick"],
                    "object_id": row["object_id"],
                    "payload": safe_payload,
                })

            discovery_rows = connection.execute(
                f"""SELECT discovery_id,source_event_id,object_id,property_key,
                    property_value,description,tick FROM discoveries
                    WHERE source_event_id IN ({','.join('?' for _ in event_cycle_ids)})
                    ORDER BY tick,discovery_id""",
                tuple(event_cycle_ids),
            ).fetchall() if event_cycle_ids else []
            discoveries_by_cycle: dict[str, list[dict[str, Any]]] = {
                cycle_id: [] for cycle_id in cycle_ids
            }
            for row in discovery_rows:
                cycle_id = event_cycle_ids[row["source_event_id"]]
                discoveries_by_cycle[cycle_id].append({
                    "discovery_id": row["discovery_id"],
                    "source_event_id": row["source_event_id"],
                    "object_id": row["object_id"],
                    "property": {
                        "property_key": row["property_key"],
                        "value": row["property_value"],
                        "description": row["description"],
                    },
                    "tick": row["tick"],
                })

            replay_cycles: list[dict[str, Any]] = []
            for ordinal, row in enumerate(cycles, start=1):
                payload = json.loads(row["payload_json"])
                if payload.get("status") != "completed":
                    raise ReplayExportError("E-003 Phase B contains a non-completed cycle.")
                action_parameters = payload.get("action_parameters", {})
                target = action_parameters.get("target") or {}
                position = action_parameters.get("position")
                replay_cycles.append({
                    "ordinal": ordinal,
                    "cycle_id": row["cycle_id"],
                    "timestamp": row["started_at"],
                    "objective": payload.get("objective"),
                    "perception": _perception_state(payload.get("perception")),
                    "action": {
                        "kind": payload.get("action_kind"),
                        "target_id": target.get("object_id"),
                        "position": _position_record(position) if position else None,
                    },
                    "result": {
                        "status": payload.get("result_status"),
                        "error_code": payload.get("result_error_code"),
                        "error": payload.get("result_error"),
                        "perception": _perception_state(payload.get("result_perception")),
                        "discoveries": discoveries_by_cycle[row["cycle_id"]],
                    },
                    "events": events_by_cycle[row["cycle_id"]],
                })

            attempts = connection.execute(
                """SELECT ordinal,outcome FROM experiment_call_attempts
                WHERE experiment_id=? ORDER BY ordinal""",
                (EXPERIMENT_ID,),
            ).fetchall()
            if len(attempts) != 3 or any(item["outcome"] != "succeeded" for item in attempts):
                raise ReplayExportError("E-003 Phase B call-attempt audit is incomplete or failed.")

            return {
                "schema_version": 1,
                "experiment_id": EXPERIMENT_ID,
                "session_id": budget_row["session_id"],
                "source": {
                    "timeline": "SQLite cognitive_cycles, action_events and discoveries",
                    "scene_layout": "RAP-003 default clearing layout; presentation geometry only",
                },
                "coordinate_mapping": {
                    "python_x": "godot_x",
                    "python_y": "godot_z",
                    "godot_y": "terrain_height",
                },
                "scene_objects": [
                    {
                        "object_id": item["object_id"],
                        "kind": item["kind"],
                        "position": _position_record({"x": item["x"], "y": item["y"]}),
                        "appearance": item["appearance"],
                        "visual_only_layout": True,
                    }
                    for item in RAP003_VISUAL_LAYOUT
                ],
                "cycles": replay_cycles,
            }
    except sqlite3.Error as exc:
        logger.error("Replay export failed (sqlite type=%s).", type(exc).__name__)
        raise ReplayExportError("Read-only E-003 database query failed.") from None
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        logger.error("Replay export data invalid (type=%s).", type(exc).__name__)
        raise ReplayExportError("E-003 replay data is malformed or incomplete.") from None


def export_replay(
    database_path: Path = DEFAULT_DATABASE,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Build and write the versioned JSON; the source SQLite connection is read-only."""
    replay = build_replay(database_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(replay, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return replay


if __name__ == "__main__":
    document = export_replay()
    print(f"Exported {len(document['cycles'])} persisted E-003 cycles to {DEFAULT_OUTPUT}")
