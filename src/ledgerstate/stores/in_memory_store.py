"""A thread-safe, in-memory :class:`~ledgerstate.stores.base.EventStore`.

Useful for tests, prototypes, and trying the library without a database. The
data is lost when the process exits.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from threading import RLock

from ..errors import ConcurrencyError
from ..event import Event
from ..snapshot import Snapshot
from .base import EventRecord


class InMemoryEventStore:
    """An append-only event log that lives in a dict."""

    def __init__(self) -> None:
        self._events: dict[str, list[EventRecord]] = defaultdict(list)
        self._snapshots: dict[str, Snapshot] = {}
        self._lock = RLock()

    def append(
        self,
        aggregate_id: str,
        events: Sequence[Event],
        expected_version: int | None = None,
    ) -> list[EventRecord]:
        batch = list(events)
        with self._lock:
            stream = self._events[aggregate_id]
            current = len(stream)
            if expected_version is not None and current != expected_version:
                raise ConcurrencyError(
                    f"aggregate {aggregate_id!r} is at version {current}, "
                    f"expected {expected_version}"
                )
            records = [
                EventRecord.from_event(aggregate_id, current + offset + 1, event)
                for offset, event in enumerate(batch)
            ]
            stream.extend(records)
            return records

    def load(self, aggregate_id: str, *, after_version: int = 0) -> list[EventRecord]:
        with self._lock:
            stream = self._events.get(aggregate_id, ())
            return [record for record in stream if record.version > after_version]

    def latest_version(self, aggregate_id: str) -> int:
        with self._lock:
            stream = self._events.get(aggregate_id)
            return stream[-1].version if stream else 0

    def save_snapshot(self, snapshot: Snapshot) -> None:
        with self._lock:
            self._snapshots[snapshot.aggregate_id] = snapshot

    def load_snapshot(self, aggregate_id: str) -> Snapshot | None:
        with self._lock:
            return self._snapshots.get(aggregate_id)

    def all_aggregate_ids(self) -> list[str]:
        """Return every aggregate id with at least one event (test helper)."""
        with self._lock:
            return sorted(self._events)

    def clear(self) -> None:
        """Drop all events and snapshots (test helper)."""
        with self._lock:
            self._events.clear()
            self._snapshots.clear()
