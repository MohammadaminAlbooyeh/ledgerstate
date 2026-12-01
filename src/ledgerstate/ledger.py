"""The :class:`Ledger` — the read/write facade over an event store.

``current_state`` is derived by replaying events (or a snapshot plus tail),
never by reading a mutable status column. ``apply`` validates a transition
against the current state *before* appending, so illegal transitions never
reach the log.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from .event import Event
from .reducer import ReducerRegistry, default_registry
from .snapshot import Snapshot, SnapshotPolicy, replay_from_snapshot
from .stores.base import EventRecord, EventStore


class Ledger:
    """An event-sourced aggregate handle bound to one store and aggregate id."""

    def __init__(
        self,
        store: EventStore,
        aggregate_id: str,
        *,
        registry: ReducerRegistry | None = None,
        initial_state: Callable[[], Any] | None = None,
        snapshot_policy: SnapshotPolicy | None = None,
    ) -> None:
        self.store = store
        self.aggregate_id = aggregate_id
        self.registry = registry or default_registry
        self._initial_state = initial_state or self.registry.initial_state
        self.snapshot_policy = snapshot_policy

        self._state: Any = None
        self._version = 0
        self._loaded = False

    def __repr__(self) -> str:
        return (
            f"Ledger(aggregate_id={self.aggregate_id!r}, "
            f"version={self._version}, loaded={self._loaded})"
        )

    def _load(self) -> None:
        if self._loaded:
            return
        self._state = replay_from_snapshot(
            self.store,
            self.aggregate_id,
            self.registry,
            self._initial_state(),
        )
        self._version = self.store.latest_version(self.aggregate_id)
        self._loaded = True

    @property
    def current_state(self) -> Any:
        """The aggregate's state, replayed from the log on first access."""
        self._load()
        return self._state

    @property
    def version(self) -> int:
        """The version of the last applied event (``0`` if none)."""
        self._load()
        return self._version

    def _commit(self, state: Any, version: int) -> None:
        self._state = state
        self._version = version
        self._loaded = True
        if self.snapshot_policy is not None and self.snapshot_policy.should_take(version):
            self.store.save_snapshot(
                Snapshot(aggregate_id=self.aggregate_id, version=version, state=state)
            )

    def apply(self, event: Event, *, expected_version: int | None = None) -> Any:
        """Validate and append a single event, returning the new state.

        Raises :class:`~ledgerstate.errors.InvalidTransition` (or any error the
        reducer raises) before touching the store, and
        :class:`~ledgerstate.errors.ConcurrencyError` if another writer
        appended first.
        """
        new_state = self.registry.apply(self.current_state, event)
        expected = self._version if expected_version is None else expected_version
        records = self.store.append(self.aggregate_id, [event], expected_version=expected)
        self._commit(new_state, records[-1].version)
        return new_state

    def apply_many(self, events: Sequence[Event], *, expected_version: int | None = None) -> Any:
        """Validate a batch in order, then append it atomically.

        If any event in the batch is invalid, nothing is written.
        """
        batch = list(events)
        if not batch:
            return self.current_state

        state = self.current_state
        for event in batch:
            state = self.registry.apply(state, event)

        expected = self._version if expected_version is None else expected_version
        records = self.store.append(self.aggregate_id, batch, expected_version=expected)
        self._commit(state, records[-1].version)
        return state

    def replay(self, upto: int | None = None) -> Any:
        """Recompute state from zero, optionally stopping at ``upto``.

        Always replays every event (ignoring snapshots), which makes it useful
        as an independent check that snapshots are correct.
        """
        state = self._initial_state()
        for record in self.store.load(self.aggregate_id):
            if upto is not None and record.version > upto:
                break
            state = self.registry.apply(state, record.to_event())
        return state

    def history(self) -> list[EventRecord]:
        """Return every stored record for this aggregate, oldest first."""
        return self.store.load(self.aggregate_id)

    def refresh(self) -> Any:
        """Forget cached state and reload from the store."""
        self._state = None
        self._version = 0
        self._loaded = False
        return self.current_state
