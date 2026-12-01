"""ledgerstate: event-sourced state machines for Python.

Store the events, derive the state::

    from ledgerstate import Ledger, Event, reducer
    from ledgerstate.stores import InMemoryEventStore

The public API is deliberately small: :class:`Event`, :class:`Ledger`, the
:func:`reducer` decorator, and the errors below.
"""

from __future__ import annotations

from .errors import (
    ConcurrencyError,
    DuplicateEventType,
    InvalidTransition,
    LedgerStateError,
    SnapshotError,
    UnknownEventType,
)
from .event import Event, event_from_payload, registered_event_types
from .ledger import Ledger
from .reducer import ReducerRegistry, default_registry, reducer
from .snapshot import Snapshot, SnapshotPolicy
from .stores import EventRecord, EventStore, InMemoryEventStore

__version__ = "0.1.0"

__all__ = [
    "ConcurrencyError",
    "DuplicateEventType",
    "Event",
    "EventRecord",
    "EventStore",
    "InMemoryEventStore",
    "InvalidTransition",
    "Ledger",
    "LedgerStateError",
    "ReducerRegistry",
    "Snapshot",
    "SnapshotError",
    "SnapshotPolicy",
    "UnknownEventType",
    "__version__",
    "default_registry",
    "event_from_payload",
    "reducer",
    "registered_event_types",
]
