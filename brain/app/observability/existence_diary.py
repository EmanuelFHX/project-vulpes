"""Read-only diary entries derived from persisted simulation records."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.memory.sqlite_store import SQLiteMemoryStore


@dataclass(frozen=True)
class DiaryEntry:
    session_id: str
    source: str
    source_id: str
    occurred_at: datetime
    tick: int
    text: str
    evidence: dict[str, Any]
    day: int | None = None
    simulation_time: dict[str, Any] | None = None


async def existence_diary(
    store: SQLiteMemoryStore, *, session_id: str | None = None, day: int | None = None,
    limit: int = 500,
) -> list[DiaryEntry]:
    """Build a chronological view of persisted cycles, goal transitions, and biology."""
    session_id = session_id or store.session_id
    if session_id != store.session_id:
        raise ValueError("SQLiteMemoryStore can read diary events only for its active session")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    if day is not None and (isinstance(day, bool) or not isinstance(day, int) or day < 1):
        raise ValueError("day must be a positive integer")

    cycles = await store.list_cognitive_cycles(limit=limit, session_id=session_id)
    cycle_days = {
        str(cycle.cycle_id): cycle.simulation_time.get("day")
        for cycle in cycles if cycle.simulation_time
        and type(cycle.simulation_time.get("day")) is int
    }
    cycle_times = {
        str(cycle.cycle_id): cycle.simulation_time
        for cycle in cycles if cycle.simulation_time
    }
    entries = [
        DiaryEntry(
            session_id=session_id, source="cycle", source_id=str(cycle.cycle_id),
            occurred_at=cycle.completed_at or cycle.started_at, tick=cycle.perception_tick,
            text=_cycle_diary_text(cycle),
            evidence={"status": cycle.status, "action_kind": cycle.action_kind,
                      "result_status": cycle.result_status},
            day=cycle_days.get(str(cycle.cycle_id)),
            simulation_time=cycle.simulation_time,
        )
        for cycle in cycles
    ]
    entries.extend(
        DiaryEntry(
            session_id=session_id, source="goal_transition", source_id=row["transition_id"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]), tick=row["tick"],
            text=f"Objetivo {row['objective']}: {row['to_lifecycle']} ({row['reason']})",
            evidence={"goal_id": row["goal_id"], "objective": row["objective"],
                      "from_lifecycle": row["from_lifecycle"],
                      "to_lifecycle": row["to_lifecycle"], "reason": row["reason"]},
            day=cycle_days.get(row.get("cycle_id")),
            simulation_time=cycle_times.get(row.get("cycle_id")),
        )
        for row in await store.goal_transitions(limit=limit)
    )
    entries.extend(
        DiaryEntry(
            session_id=session_id, source="biology", source_id=row["event_id"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]), tick=row["tick"],
            text=_biology_diary_text(row),
            evidence={"kind": row["kind"], "cycle_id": row["cycle_id"],
                      "action_id": row["action_id"], **row["payload"]},
            day=cycle_days.get(row["cycle_id"]),
            simulation_time=cycle_times.get(row["cycle_id"]),
        )
        for row in await store.recent_biological_events(limit=limit)
    )
    clock = await store.simulation_clock_record()
    if clock is not None:
        start_day = int(clock.get("start_day", 1))
        start_time_us = int(clock.get("start_time_us", 0))
        day_length_us = int(clock.get("day_length_us", 86_400_000_000))
        lifecycle_titles = {
            "temporary_collapse": "A raposa entrou em colapso temporário",
            "recovery_progress": "Recuperação em andamento",
            "recovered": "A raposa recuperou capacidade mínima de ação",
        }
        for row in await store.recent_existence_lifecycle_events(limit=limit):
            absolute_us = start_time_us + row["elapsed_after_us"]
            day_number = start_day + absolute_us // day_length_us
            time_us = absolute_us % day_length_us
            entries.append(DiaryEntry(
                session_id=session_id, source="lifecycle", source_id=row["transition_id"],
                occurred_at=datetime.fromisoformat(row["occurred_at"]), tick=row["tick"],
                text=lifecycle_titles.get(row["kind"], "Transição da existência registrada"),
                evidence={"kind": row["kind"], **row["payload"]},
                day=day_number,
                simulation_time={
                    "day": day_number,
                    "time_of_day": _format_time(time_us),
                    "time_of_day_microseconds": time_us,
                    "elapsed_simulation_microseconds": row["elapsed_after_us"],
                },
            ))
    entries.sort(key=_diary_sort_key)
    if day is not None:
        entries = [entry for entry in entries if entry.day == day]
    return entries[-limit:]


def _format_time(time_us: int) -> str:
    seconds = time_us // 1_000_000
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def _cycle_diary_text(cycle: Any) -> str:
    action = cycle.action_kind
    result = cycle.result_status
    if result == "succeeded":
        return {
            "approach": "A raposa concluiu um deslocamento.",
            "observe": "A raposa observou o ambiente.",
            "inspect": "A raposa concluiu uma investigação.",
            "eat": "A raposa concluiu uma alimentação.",
            "drink": "A raposa concluiu uma hidratação.",
            "rest": "A raposa concluiu um período de descanso.",
            "wait": "A raposa aguardou por um intervalo.",
        }.get(action, "A atividade foi concluída.")
    if result in {"rejected", "failed", "interrupted"}:
        return {
            "rejected": "A ação solicitada não foi executada.",
            "failed": "A ação foi interrompida antes da conclusão.",
            "interrupted": "A ação foi interrompida.",
        }[result]
    if cycle.status == "invalid_response":
        return "A decisão recebida não passou pela validação."
    if cycle.status == "provider_error":
        return "Não foi possível obter uma decisão do provedor."
    return "Um ciclo cognitivo foi encerrado sem ação confirmada."


def _diary_sort_key(item: DiaryEntry) -> tuple[Any, ...]:
    virtual = item.simulation_time or {}
    time_us = virtual.get("time_of_day_microseconds")
    if item.day is not None and type(time_us) is int:
        return 0, item.day, time_us, item.tick, item.occurred_at, item.source, item.source_id
    return 1, item.occurred_at, item.tick, item.source, item.source_id


def _biology_diary_text(row: dict[str, Any]) -> str:
    event_data = row.get("payload", {}).get("event", {}).get("data", {})
    life = event_data.get("continuous_life", {}) if isinstance(event_data, dict) else {}
    status = life.get("status") if isinstance(life, dict) else None
    if status == "COLLAPSED":
        return "A raposa entrou em colapso temporário"
    if status == "RECOVERING":
        return "A raposa continua em recuperação"
    if status in {"DEBILITATED", "EXHAUSTED"}:
        return f"Estado fisiológico: {status.lower()}"
    return f"Evento biológico registrado: {row['kind']}"
