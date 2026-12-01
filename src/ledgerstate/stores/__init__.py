"""Event store backends.

The in-memory backend has no optional dependencies. The SQLAlchemy and
Postgres backends are imported explicitly so that the core package stays
dependency-free::

    from ledgerstate.stores.sqlalchemy_store import SQLAlchemyEventStore
    from ledgerstate.stores.postgres_store import PostgresEventStore
"""

from .base import EventRecord, EventStore
from .in_memory_store import InMemoryEventStore

__all__ = ["EventRecord", "EventStore", "InMemoryEventStore"]
