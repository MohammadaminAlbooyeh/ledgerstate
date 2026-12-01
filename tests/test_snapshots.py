from __future__ import annotations

import enum
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import pytest

from ledgerstate import Event, Ledger, ReducerRegistry, SnapshotPolicy
from ledgerstate.snapshot import (
    replay_from_snapshot,
    state_from_payload,
    state_to_payload,
)
from ledgerstate.stores import InMemoryEventStore


@dataclass(frozen=True)
class CounterState:
    status: str = "new"
    count: int = 0


@dataclass(frozen=True)
class Added(Event):
    event_type = "snap.Added"

    amount: int


def _added(state: CounterState, event: Added) -> CounterState:
    return replace(state, status="running", count=state.count + event.amount)


def build_registry() -> ReducerRegistry:
    registry = ReducerRegistry(initial_state=CounterState)
    registry.register(Added.event_type, _added)
    return registry


def _seed(store: InMemoryEventStore, policy: SnapshotPolicy, n: int = 5) -> Ledger:
    ledger = Ledger(store, "counter-1", registry=build_registry(), snapshot_policy=policy)
    for amount in range(1, n + 1):
        ledger.apply(Added(amount=amount))
    return ledger


def test_policy_boundaries() -> None:
    policy = SnapshotPolicy(every=2)

    assert not policy.should_take(0)
    assert not policy.should_take(1)
    assert policy.should_take(2)
    assert policy.should_take(4)
    assert not policy.should_take(5)

    disabled = SnapshotPolicy(every=None)
    assert not disabled.should_take(2)

    with pytest.raises(ValueError):
        SnapshotPolicy(every=0)


def test_snapshot_is_taken_at_the_configured_interval() -> None:
    store = InMemoryEventStore()
    _seed(store, SnapshotPolicy(every=2), n=5)

    snapshot = store.load_snapshot("counter-1")
    assert snapshot is not None
    assert snapshot.version == 4
    assert snapshot.state == CounterState(status="running", count=10)


def test_replay_from_snapshot_matches_replay_from_zero() -> None:
    store = InMemoryEventStore()
    live = _seed(store, SnapshotPolicy(every=2), n=5)
    snapshot = store.load_snapshot("counter-1")
    assert snapshot is not None

    reopened = Ledger(store, "counter-1", registry=build_registry())

    assert reopened.current_state == live.replay()
    assert reopened.current_state == live.current_state

    from_snapshot = replay_from_snapshot(store, "counter-1", build_registry(), CounterState())
    assert from_snapshot == live.replay()


def test_explicit_replay_ignores_snapshots() -> None:
    store = InMemoryEventStore()
    live = _seed(store, SnapshotPolicy(every=1), n=4)

    assert store.load_snapshot("counter-1") is not None
    assert live.replay() == live.current_state

    for version in range(1, 5):
        expected = CounterState(status="running", count=sum(range(1, version + 1)))
        assert live.replay(upto=version) == expected


def test_snapshot_replaces_previous_snapshot() -> None:
    store = InMemoryEventStore()
    _seed(store, SnapshotPolicy(every=2), n=6)

    snapshot = store.load_snapshot("counter-1")
    assert snapshot is not None
    assert snapshot.version == 6


class Colour(enum.Enum):
    RED = "red"


@dataclass(frozen=True)
class CodecState:
    status: str
    tags: tuple[str, ...]
    meta: dict[str, int]
    when: datetime
    colour: Colour


def test_state_codec_roundtrip() -> None:
    state = CodecState(
        status="running",
        tags=("a", "b"),
        meta={"x": 1},
        when=datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc),
        colour=Colour.RED,
    )

    decoded = state_from_payload(state_to_payload(state))

    assert decoded == state
    assert isinstance(decoded, CodecState)
    assert isinstance(decoded.tags, tuple)
    assert isinstance(decoded.colour, Colour)
