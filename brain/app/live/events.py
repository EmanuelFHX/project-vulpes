"""Versioned session event envelopes and non-blocking in-process fan-out."""

from __future__ import annotations

import asyncio
import threading
import time
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, Callable, Literal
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
        self._subscriber_sessions: dict[asyncio.Queue[LiveEvent | None], str] = {}
        self._playback_depths: dict[asyncio.Queue[LiveEvent | None], tuple[int, int, float]] = {}
        self._playback_reservations: dict[str, int] = defaultdict(int)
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
            self._subscriber_sessions[queue] = session_id
            if loop is not None:
                self._subscriber_loops[queue] = loop
        return queue

    def report_playback_depth(
        self, session_id: str, queue: asyncio.Queue[LiveEvent | None], pending: int,
        pending_virtual_us: int = 0,
    ) -> bool:
        if (type(pending) is not int or not 0 <= pending <= 128
                or type(pending_virtual_us) is not int or not 0 <= pending_virtual_us <= 604_800_000_000
                or (pending == 0 and pending_virtual_us != 0)):
            return False
        with self._lock:
            if self._subscriber_sessions.get(queue) != session_id:
                return False
            self._playback_depths[queue] = (pending, pending_virtual_us, time.monotonic())
            self._playback_reservations[session_id] = 0
            return True

    async def wait_for_playback_capacity(
        self, session_id: str, stop_event: asyncio.Event, deadline: float,
        waiting_changed: Callable[[bool], None] | None = None,
    ) -> bool:
        """Wait for the viewer to finish every timed action; reports have no action authority."""
        waiting = False
        while not stop_event.is_set():
            now = time.monotonic()
            with self._lock:
                active = [
                    depth for queue, (depth, _, reported_at) in tuple(self._playback_depths.items())
                    if self._subscriber_sessions.get(queue) == session_id and now - reported_at <= 3.0
                ]
                pending_virtual_us = [duration for queue, (_, duration, reported_at)
                                      in tuple(self._playback_depths.items())
                                      if self._subscriber_sessions.get(queue) == session_id
                                      and now - reported_at <= 3.0]
                for queue, (_, _, reported_at) in tuple(self._playback_depths.items()):
                    if now - reported_at > 3.0:
                        self._playback_depths.pop(queue, None)
                if not active:
                    self._playback_reservations.pop(session_id, None)
                effective_depth = max(active, default=0) + self._playback_reservations[session_id]
                if active and effective_depth == 0 and max(pending_virtual_us, default=0) == 0:
                    self._playback_reservations[session_id] += 1
                    ready = True
                else:
                    ready = not active
            if ready:
                if waiting and waiting_changed is not None:
                    waiting_changed(False)
                return True
            if now >= deadline:
                if waiting and waiting_changed is not None:
                    waiting_changed(False)
                return False
            if not waiting and waiting_changed is not None:
                waiting_changed(True)
            waiting = True
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=min(0.2, deadline - now))
            except TimeoutError:
                pass
        if waiting and waiting_changed is not None:
            waiting_changed(False)
        return False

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
            self._subscriber_sessions.pop(queue, None)
            self._playback_depths.pop(queue, None)
            if not subscribers:
                self._subscribers.pop(session_id, None)
                self._playback_reservations.pop(session_id, None)

