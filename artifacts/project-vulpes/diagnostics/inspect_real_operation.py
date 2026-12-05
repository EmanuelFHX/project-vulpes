import json
import re
import sqlite3
from pathlib import Path

DB = Path(__file__).with_name("025eefaaf0b64bf886ee72c3bd86de05-original-copy.sqlite3")
OP = "025eefaaf0b64bf886ee72c3bd86de05"
SESSION = "2f288330db254ae1aef7b54b2a6e9e20"


def safe(value):
    if isinstance(value, dict):
        return {
            key: ("[omitted]" if any(x in key.lower() for x in ("reasoning", "secret", "api_key", "credential", "context", "system"))
                  or ("prompt" in key.lower() and not key.lower().endswith("_tokens"))
                  else safe(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [safe(item) for item in value]
    if isinstance(value, str):
        value = re.sub(r"nvapi-[A-Za-z0-9_-]+", "[NVIDIA_KEY_REDACTED]", value)
        return re.sub(r"Bearer\s+\S+", "Bearer [redacted]", value)[:800]
    return value


with sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True) as db:
    db.row_factory = sqlite3.Row
    op = db.execute(
        "SELECT * FROM persistent_real_operations WHERE operation_id=?", (OP,)
    ).fetchone()
    print("OPERATION", json.dumps(safe(dict(op)), ensure_ascii=False, default=str))
    for row in db.execute(
        "SELECT * FROM persistent_real_attempts WHERE operation_id=? ORDER BY ordinal", (OP,)
    ):
        print("ATTEMPT", json.dumps(safe(dict(row)), ensure_ascii=False, default=str))
    for row in db.execute(
        "SELECT cycle_id,started_at,completed_at,status,payload_json,experiment_id "
        "FROM cognitive_cycles WHERE session_id=? ORDER BY started_at", (SESSION,)
    ):
        payload = json.loads(row["payload_json"]) if row["payload_json"] else None
        summary = {key: row[key] for key in ("cycle_id", "started_at", "completed_at", "status", "experiment_id")}
        summary.update({key: payload.get(key) for key in (
            "finish_reason", "response_length", "validation_error_type", "validation_fields",
            "provider_error_type", "result_error", "result_error_code", "result_status",
            "action_kind", "action_id", "action_parameters", "objective", "operational_rationale",
            "rejected_action_history", "strategic_plan_status", "strategic_plan_step",
            "token_usage", "context_metrics",
        )} if payload else {})
        print("CYCLE", json.dumps(safe(summary), ensure_ascii=False, default=str))
    for row in db.execute(
        "SELECT event_id,action_id,kind,status,tick,object_id,occurred_at,cycle_id,payload_json "
        "FROM action_events WHERE session_id=? ORDER BY occurred_at", (SESSION,)
    ):
        print("EVENT", json.dumps({**dict(row), "payload_json": safe(json.loads(row["payload_json"]))}, ensure_ascii=False))
    for table in ("world_checkpoints", "simulation_clocks", "simulation_time_advances", "strategic_plans"):
        cols = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
        rows = db.execute(f"SELECT * FROM {table} WHERE session_id=?", (SESSION,)).fetchall()
        for row in rows:
            item = dict(zip(cols, row))
            if table == "world_checkpoints" and item.get("payload_json"):
                checkpoint = json.loads(item["payload_json"])
                item["payload_json"] = {
                    "keys": sorted(checkpoint),
                    "world": safe(checkpoint.get("world")),
                    "objects_sample": safe(checkpoint.get("objects", [])[:2]),
                    "biology": safe(checkpoint.get("biology")),
                    "version": checkpoint.get("version"),
                    "physiology_contract_version": checkpoint.get("physiology_contract_version"),
                    "known_location_count": len(checkpoint.get("known_locations", [])),
                }
            elif "payload_json" in item and item["payload_json"]:
                item["payload_json"] = safe(json.loads(item["payload_json"]))
            print(table.upper(), json.dumps(item, ensure_ascii=False, default=str))
    for table in ("memories", "known_locations", "discoveries", "learned_knowledge",
                  "behavior_adjustments", "biological_events", "simulation_time_advances",
                  "action_events", "cognitive_goals"):
        columns = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
        key = "session_id" if "session_id" in columns else "agent_id" if "agent_id" in columns else None
        if key:
            row = db.execute(f"SELECT COUNT(*) FROM {table} WHERE {key}=?", (SESSION if key == "session_id" else "fox-persistent-world3d-v1",)).fetchone()
            print("COUNT", table, row[0])
    for row in db.execute(
        "SELECT memory_type,content,payload_json FROM memories WHERE session_id=? ORDER BY created_at",
        (SESSION,),
    ):
        print("MEMORY", json.dumps(safe(dict(row)), ensure_ascii=False))
