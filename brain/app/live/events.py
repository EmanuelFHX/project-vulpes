"""Versioned session event envelopes and non-blocking in-process fan-out."""

from __future__ import annotations

import asyncio
import threading
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import Field

from app.schemas.contracts import ContractModel


class LiveEvent(ContractModel):
    schema_version: Literal[1] = 1
    session_id: str = Field(min_length=1, max_length=64)
    stream_epoch: str = Field(default="legacy", min_length=1, max_length=64)
    event_id: str
    sequence: int = Field(ge=0)
    event_type: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)


class LiveEventHub:
    """Queues committed, session-scoped events without waiting for socket clients."""

    def __init__(self, *, queue_size: int = 256) -> None:
        self.queue_size = queue_size
        self.stream_epoch = uuid4().hex
        self._sequences: dict[str, int] = defaultdict(int)
        self._subscribers: dict[str, set[asyncio.Queue[LiveEvent | None]]] = defaultdict(set)
        self._subscriber_loops: dict[asyncio.Queue[LiveEvent | None], asyncio.AbstractEventLoop] = {}
        self._lock = threading.RLock()

    def last_sequence(self, session_id: str) -> int:
        with self._lock:
            return self._sequences[session_id]

    def make_snapshot(
        self, session_id: str, payload: dict[str, Any], *, sequence: int | None = None
    ) -> LiveEvent:
        snapshot_sequence = self.last_sequence(session_id) if sequence is None else sequence
        return LiveEvent(
            session_id=session_id,
            stream_epoch=self.stream_epoch,
            event_id=str(uuid5(NAMESPACE_URL, f"raposa-live:{self.stream_epoch}:{session_id}:snapshot:{snapshot_sequence}")),
            sequence=snapshot_sequence,
            event_type="session.snapshot",
            payload=payload,
        )

    def publish(self, session_id: str, event_type: str, payload: dict[str, Any]) -> LiveEvent:
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None
        with self._lock:
            sequence = self._sequences[session_id] + 1
            event = LiveEvent(
                session_id=session_id,
                stream_epoch=self.stream_epoch,
                event_id=str(uuid5(NAMESPACE_URL, f"raposa-live:{self.stream_epoch}:{session_id}:{sequence}")),
                sequence=sequence,
                event_type=event_type,
                payload=payload,
            )
            self._sequences[session_id] = sequence
            subscribers = tuple(self._subscribers[session_id])
            loops = {queue: self._subscriber_loops.get(queue) for queue in subscribers}
            # Schedule fan-out while holding the same lock as sequence allocation;
            # otherwise racing publishers could enqueue a higher sequence first.
            for queue, loop in loops.items():
                if loop is None or loop is current_loop:
                    self._enqueue(queue, event)
                elif not loop.is_closed():
                    loop.call_soon_threadsafe(self._enqueue, queue, event)
        return event

    def _enqueue(self, queue: asyncio.Queue[LiveEvent | None], event: LiveEvent) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            # Force the socket route to close; reconnecting starts from a fresh snapshot.
            while not queue.empty():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
            queue.put_nowait(None)

    def subscribe(self, session_id: str) -> asyncio.Queue[LiveEvent | None]:
        queue: asyncio.Queue[LiveEvent | None] = asyncio.Queue(maxsize=self.queue_size)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        with self._lock:
            self._subscribers[session_id].add(queue)
            if loop is not None:
                self._subscriber_loops[queue] = loop
        return queue

    def subscriber_count(self, session_id: str) -> int:
        with self._lock:
            return len(self._subscribers.get(session_id, ()))

    def unsubscribe(self, session_id: str, queue: asyncio.Queue[LiveEvent | None]) -> None:
        with self._lock:
            subscribers = self._subscribers.get(session_id)
            if subscribers is None:
                return
            subscribers.discard(queue)
            self._subscriber_loops.pop(queue, None)
            if not subscribers:
                self._subscribers.pop(session_id, None)

