"""Postgres-specific event store adding a pessimistic append lock.

Two concurrent appends to the same aggregate are serialized: the second waits
for the first to commit, then observes the new version and fails its
optimistic-concurrency check if it was built against stale state.
"""

from __future__ import annotations

try:  # pragma: no cover - import guard
    from sqlalchemy import desc, select, text
    from sqlalchemy.engine import Connection
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "the Postgres store requires the optional dependency: pip install 'ledgerstate[postgres]'"
    ) from exc

from .sqlalchemy_store import SQLAlchemyEventStore, events_table


class PostgresEventStore(SQLAlchemyEventStore):
    """A SQLAlchemy store that locks the aggregate's latest row before appending."""

    def _acquire_append_lock(self, conn: Connection, aggregate_id: str) -> None:
        row = conn.execute(
            select(events_table.c.version)
            .where(events_table.c.aggregate_id == aggregate_id)
            .order_by(desc(events_table.c.version))
            .limit(1)
            .with_for_update()
        ).first()

        if row is None:
            # No events yet, so there is no row to lock. Serialize concurrent
            # first appends with a transaction-scoped advisory lock keyed on the
            # aggregate id.
            conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:aggregate_id))"),
                {"aggregate_id": aggregate_id},
            )
