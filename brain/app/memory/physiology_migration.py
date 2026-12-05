"""Explicit, copy-only migration for a persistent V2 existence to physiology V3."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import argparse
from pathlib import Path

from app.simulation.biology_v2 import BiologyConfigV2
from app.simulation.continuous_life import ContinuousLifeState, LifeStatus, RecoveryOrigin
from app.simulation.ecosystem import load_world3d_scenario
from app.simulation.world import create_world_from_3d_manifest

V2_SUFFIX = "-physiology-v2"
V3_SUFFIX = "-continuous-life-v1"


def migrate_v2_existence_copy(source: str | Path, destination: str | Path, session_id: str) -> dict[str, object]:
    """Copy an existing DB, migrate one checkpoint in the copy, and never overwrite either path."""
    source_path = Path(source).resolve(strict=True)
    destination_path = Path(destination).resolve()
    if source_path == destination_path or destination_path.exists():
        raise ValueError("migration requires a new destination distinct from the source")
    if not source_path.is_file() or not session_id:
        raise ValueError("source database and session ID are required")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    source_db = sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True)
    target_db = sqlite3.connect(destination_path)
    try:
        source_db.backup(target_db)
        target_db.commit()
    finally:
        target_db.close()
        source_db.close()

    db = sqlite3.connect(destination_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        db.execute("BEGIN IMMEDIATE")
        checkpoint = db.execute(
            "SELECT * FROM world_checkpoints WHERE session_id=?", (session_id,)
        ).fetchone()
        clock = db.execute(
            "SELECT * FROM simulation_clocks WHERE session_id=?", (session_id,)
        ).fetchone()
        if checkpoint is None or clock is None or checkpoint["environment_id"] != clock["environment_id"]:
            raise ValueError("session must have a matching durable V2 checkpoint and clock")
        old_environment = checkpoint["environment_id"]
        if not old_environment.endswith(V2_SUFFIX):
            raise ValueError("only the explicit physiology V2 environment can be migrated")
        target_environment = old_environment + V3_SUFFIX
        if db.execute(
            "SELECT 1 FROM world_checkpoints WHERE environment_id=? AND session_id<>?",
            (target_environment, session_id),
        ).fetchone():
            raise ValueError("target environment identity already exists in this database")
        payload = json.loads(checkpoint["payload_json"])
        if payload.get("version") != 2 or payload.get("physiology_contract_version") != 2:
            raise ValueError("checkpoint payload is not physiology V2")
        if db.execute(
            "SELECT 1 FROM cognitive_cycles WHERE session_id=? AND status NOT IN ('completed','rejected','provider_error','invalid_response','interrupted') LIMIT 1",
            (session_id,),
        ).fetchone():
            raise ValueError("session has an unresolved cognitive cycle")

        biology = payload.get("biology")
        if not isinstance(biology, dict):
            raise ValueError("V2 checkpoint is missing biological state")
        levels = {key: float(biology[key]) for key in ("health", "energy", "hunger", "thirst")}
        if levels["health"] <= 0:
            life = ContinuousLifeState(
                **levels, status=LifeStatus.COLLAPSED, collapse_start_elapsed_us=0,
                previous_status=LifeStatus.COLLAPSED, collapse_count=1,
                recovery_origin=RecoveryOrigin(**levels),
            )
        else:
            status = (LifeStatus.DEBILITATED if levels["health"] <= 40 or max(levels["hunger"], levels["thirst"]) >= 90
                      else LifeStatus.EXHAUSTED if levels["energy"] <= 10 else LifeStatus.NORMAL)
            life = ContinuousLifeState(**levels, status=status)
        payload.update({
            "version": 3,
            "environment_id": target_environment,
            "physiology_contract_version": 3,
            "biology_contract_version": 2,
            "continuous_life": life.to_dict(),
        })

        scenario = Path(__file__).resolve().parents[3] / "godot" / "data" / "ecosystem_initial_v1.json"
        manifest, _ = load_world3d_scenario(scenario)
        manifest = manifest.model_copy(update={"environment_id": target_environment})
        world = create_world_from_3d_manifest(
            manifest, biology_v2=BiologyConfigV2(), continuous_life=True,
        )
        world.restore_checkpoint(payload)
        payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"), allow_nan=False)
        content_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        world_hash = world.content_fingerprint()

        state = json.loads(clock["state_json"])
        if state.get("environment_id") != old_environment or state.get("elapsed_us") != clock["elapsed_us"]:
            raise ValueError("simulation clock state failed integrity validation")
        state["environment_id"] = target_environment
        state_json = json.dumps(state, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":"), allow_nan=False)
        db.execute(
            "UPDATE world_checkpoints SET environment_id=?,content_hash=?,world_content_hash=?,payload_json=? WHERE session_id=?",
            (target_environment, content_hash, world_hash, payload_json, session_id),
        )
        db.execute(
            "UPDATE simulation_clocks SET environment_id=?,state_json=? WHERE session_id=?",
            (target_environment, state_json, session_id),
        )
        for table in ("spatial_places", "spatial_observations", "spatial_places_scoped"):
            conflict = db.execute(
                f"SELECT 1 FROM {table} WHERE agent_id=? AND environment_id=? AND session_id<>? LIMIT 1",
                (checkpoint["agent_id"], target_environment, session_id),
            ).fetchone()
            if conflict and table == "spatial_places":
                raise ValueError("agent-level spatial memory conflicts with target environment")
            db.execute(
                f"UPDATE {table} SET environment_id=? WHERE session_id=? AND environment_id=?",
                (target_environment, session_id, old_environment),
            )
        db.commit()
        return {
            "session_id": session_id, "source_environment_id": old_environment,
            "environment_id": target_environment, "tick": payload["tick"],
            "clock_elapsed_us": clock["elapsed_us"], "checkpoint_revision": checkpoint["revision"],
            "physiology": levels, "life_status": life.status.value,
            "real_operation_rows_preserved": db.execute(
                "SELECT COUNT(*) FROM persistent_real_operations WHERE session_id=?", (session_id,)
            ).fetchone()[0],
        }
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy a physiology V2 existence and migrate the copy to V3.")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--session", required=True)
    args = parser.parse_args()
    print(json.dumps(migrate_v2_existence_copy(args.source, args.destination, args.session),
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
