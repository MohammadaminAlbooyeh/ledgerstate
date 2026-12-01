"""Exceptions raised by :mod:`ledgerstate`.

All library errors inherit from :class:`LedgerStateError` so callers can catch
the whole family with a single ``except`` clause.
"""

from __future__ import annotations


class LedgerStateError(Exception):
    """Base class for every error raised by ledgerstate."""


class InvalidTransition(LedgerStateError):
    """Raised when an event is not valid for the current aggregate state.

    This is raised *before* anything is written to the event store, so an
    invalid transition can never make it into the log.
    """


class UnknownEventType(LedgerStateError):
    """Raised when an event type has no registered reducer."""


class DuplicateEventType(LedgerStateError):
    """Raised when two different event classes claim the same ``event_type``."""


class ConcurrencyError(LedgerStateError):
    """Raised when an append loses an optimistic-concurrency race.

    The caller expected the aggregate to be at a particular version, but
    another writer appended first.
    """


class SnapshotError(LedgerStateError):
    """Raised when a snapshot cannot be serialized or deserialized."""
