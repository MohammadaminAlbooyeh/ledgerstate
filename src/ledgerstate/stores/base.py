"""The :class:`EventStore` protocol and shared record types.

A backend only needs to implement five methods: ``append``, ``load``,
``latest_version``, ``save_snapshot`` and ``load_snapshot``. See
``docs/writing-a-store-backend.md`` for a walkthrough.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from ..event import Event
    from ..snapshot import Snapshot


@dataclass(frozen=True)
class EventRecord:
    """One immutable row in the event log."""

    aggregate_id: str
    version: int
    event_type: str
    payload: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_event(
        cls,
        aggregate_id: str,
        version: int,
        event: Event,
        created_at: datetime | None = None,
    ) -> EventRecord:
        """Build a record from a domain event."""
        return cls(
            aggregate_id=aggregate_id,
            version=version,
            event_type=event.event_type,
            payload=event.to_payload(),
            created_at=created_at or datetime.now(timezone.utc),
        )

    def to_event(self) -> Event:
        """Rebuild the domain event this record represents."""
        from ..event import event_from_payload

        return event_from_payload(self.event_type, self.payload)


@runtime_checkable
class EventStore(Protocol):
    """Persistence interface every backend must satisfy."""

    def append(
        self,
        aggregate_id: str,
        events: Sequence[Event],
        expected_version: int | None = None,
    ) -> list[EventRecord]:
        """Append ``events`` atomically.

        ``expected_version`` is the version the caller believes the aggregate
        is currently at (``0`` for a brand-new aggregate). If it does not match
        the stored version, raise
        :class:`~ledgerstate.errors.ConcurrencyError` and write nothing.
        """
        ...

    def load(self, aggregate_id: str, *, after_version: int = 0) -> list[EventRecord]:
        """Return events for ``aggregate_id`` with version greater than ``after_version``."""
        ...

    def latest_version(self, aggregate_id: str) -> int:
        """Return the highest stored version (``0`` if the aggregate has no events)."""
        ...

    def save_snapshot(self, snapshot: Snapshot) -> None:
        """Persist (or replace) the snapshot for ``snapshot.aggregate_id``."""
        ...

    def load_snapshot(self, aggregate_id: str) -> Snapshot | None:
        """Return the latest snapshot for ``aggregate_id``, if any."""
        ...
