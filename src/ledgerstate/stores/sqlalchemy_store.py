"""SQLAlchemy Core event store: an ``events`` table plus a ``snapshots`` table.

This backend works on any SQLAlchemy-supported database. It provides
optimistic concurrency through ``expected_version``; row-level locking for
concurrent appends on Postgres lives in
:class:`~ledgerstate.stores.postgres_store.PostgresEventStore`.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timezone
from typing import Any

try:  # pragma: no cover - import guard exercised by the test suite
    from sqlalchemy import (
        JSON,
        Column,
        DateTime,
        Integer,
        MetaData,
        String,
        Table,
        delete,
        func,
        insert,
        select,
    )
    from sqlalchemy.engine import Connection, Engine
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "the SQLAlchemy store requires the optional dependency: "
        "pip install 'ledgerstate[sqlalchemy]'"
    ) from exc

from ..errors import ConcurrencyError
from ..event import Event
from ..snapshot import Snapshot, state_from_payload, state_to_payload
from .base import EventRecord

metadata = MetaData()

events_table = Table(
    "events",
    metadata,
    Column("aggregate_id", String(255), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("event_type", String(255), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

snapshots_table = Table(
    "snapshots",
    metadata,
    Column("aggregate_id", String(255), primary_key=True),
    Column("version", Integer, nullable=False),
    Column("state", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


class SQLAlchemyEventStore:
    """An :class:`~ledgerstate.stores.base.EventStore` backed by SQLAlchemy Core."""

    def __init__(self, engine: Engine, *, metadata: MetaData | None = None) -> None:
        self.engine = engine
        if metadata is not None and metadata is not globals()["metadata"]:
            self.metadata = metadata
        else:
            self.metadata = globals()["metadata"]

    def create_all(self) -> None:
        """Create the ``events`` and ``snapshots`` tables if they do not exist."""
        self.metadata.create_all(self.engine)

    def drop_all(self) -> None:
        """Drop the library tables (test helper)."""
        self.metadata.drop_all(self.engine)

    def _acquire_append_lock(self, conn: Connection, aggregate_id: str) -> None:
        """Hook for backends that need a pessimistic lock before appending."""
        del conn, aggregate_id

    def _current_version(self, conn: Connection, aggregate_id: str) -> int:
        result = conn.execute(
            select(func.max(events_table.c.version)).where(
                events_table.c.aggregate_id == aggregate_id
            )
        ).scalar_one_or_none()
        return int(result or 0)

    def append(
        self,
        aggregate_id: str,
        events: Sequence[Event],
        expected_version: int | None = None,
    ) -> list[EventRecord]:
        batch = list(events)
        if not batch:
            return []

        with self.engine.begin() as conn:
            self._acquire_append_lock(conn, aggregate_id)
            current = self._current_version(conn, aggregate_id)
            if expected_version is not None and current != expected_version:
                raise ConcurrencyError(
                    f"aggregate {aggregate_id!r} is at version {current}, "
                    f"expected {expected_version}"
                )

            records: list[EventRecord] = []
            rows: list[dict[str, Any]] = []
            for offset, event in enumerate(batch, start=1):
                record = EventRecord.from_event(aggregate_id, current + offset, event)
                records.append(record)
                rows.append(
                    {
                        "aggregate_id": record.aggregate_id,
                        "version": record.version,
                        "event_type": record.event_type,
                        "payload": record.payload,
                        "created_at": record.created_at,
                    }
                )
            conn.execute(insert(events_table), rows)
            return records

    def load(self, aggregate_id: str, *, after_version: int = 0) -> list[EventRecord]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(events_table)
                .where(
                    events_table.c.aggregate_id == aggregate_id,
                    events_table.c.version > after_version,
                )
                .order_by(events_table.c.version)
            ).all()
        return [
            EventRecord(
                aggregate_id=row.aggregate_id,
                version=row.version,
                event_type=row.event_type,
                payload=row.payload,
                created_at=row.created_at,
            )
            for row in rows
        ]

    def latest_version(self, aggregate_id: str) -> int:
        with self.engine.connect() as conn:
            return self._current_version(conn, aggregate_id)

    def save_snapshot(self, snapshot: Snapshot) -> None:
        payload = state_to_payload(snapshot.state)
        with self.engine.begin() as conn:
            conn.execute(
                delete(snapshots_table).where(
                    snapshots_table.c.aggregate_id == snapshot.aggregate_id
                )
            )
            conn.execute(
                insert(snapshots_table).values(
                    aggregate_id=snapshot.aggregate_id,
                    version=snapshot.version,
                    state=payload,
                    created_at=snapshot.created_at,
                )
            )

    def load_snapshot(self, aggregate_id: str) -> Snapshot | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(snapshots_table).where(snapshots_table.c.aggregate_id == aggregate_id)
            ).first()
        if row is None:
            return None
        created_at = row.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        return Snapshot(
            aggregate_id=row.aggregate_id,
            version=row.version,
            state=state_from_payload(row.state),
            created_at=created_at,
        )
