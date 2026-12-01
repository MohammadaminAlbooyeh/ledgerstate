from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from ledgerstate import ConcurrencyError, Event
from ledgerstate.snapshot import Snapshot
from ledgerstate.stores import EventStore, InMemoryEventStore


@dataclass(frozen=True)
class Added(Event):
    event_type = "store.mem.Added"

    value: int


@dataclass(frozen=True)
class SnapState:
    total: int


def test_implements_the_event_store_protocol() -> None:
    assert isinstance(InMemoryEventStore(), EventStore)


def test_append_assigns_sequential_versions() -> None:
    store = InMemoryEventStore()

    records = store.append("agg-1", [Added(value=1), Added(value=2)])

    assert [record.version for record in records] == [1, 2]
    assert [record.event_type for record in records] == [Added.event_type, Added.event_type]
    assert store.latest_version("agg-1") == 2


def test_load_returns_records_in_order_and_can_skip_prefix() -> None:
    store = InMemoryEventStore()
    store.append("agg-1", [Added(value=1), Added(value=2), Added(value=3)])

    assert [record.version for record in store.load("agg-1")] == [1, 2, 3]
    assert [record.version for record in store.load("agg-1", after_version=1)] == [2, 3]
    assert store.load("agg-1", after_version=99) == []


def test_records_roundtrip_back_to_events() -> None:
    store = InMemoryEventStore()
    event = Added(value=7)
    record = store.append("agg-1", [event])[0]

    assert record.to_event() == event


def test_expected_version_mismatch_writes_nothing() -> None:
    store = InMemoryEventStore()
    store.append("agg-1", [Added(value=1)])

    with pytest.raises(ConcurrencyError):
        store.append("agg-1", [Added(value=2)], expected_version=0)

    assert [record.version for record in store.load("agg-1")] == [1]


def test_expected_version_zero_requires_an_empty_stream() -> None:
    store = InMemoryEventStore()

    store.append("agg-1", [Added(value=1)], expected_version=0)
    with pytest.raises(ConcurrencyError):
        store.append("agg-1", [Added(value=2)], expected_version=0)


def test_aggregates_are_isolated() -> None:
    store = InMemoryEventStore()
    store.append("agg-1", [Added(value=1)])
    store.append("agg-2", [Added(value=2)])

    assert store.latest_version("agg-1") == 1
    assert store.latest_version("agg-2") == 1
    assert store.latest_version("missing") == 0
    assert store.all_aggregate_ids() == ["agg-1", "agg-2"]


def test_snapshot_roundtrip_and_replacement() -> None:
    store = InMemoryEventStore()
    first = Snapshot(
        aggregate_id="agg-1",
        version=2,
        state=SnapState(total=3),
        created_at=datetime.now(timezone.utc),
    )
    store.save_snapshot(first)
    assert store.load_snapshot("agg-1") == first

    second = Snapshot(
        aggregate_id="agg-1",
        version=4,
        state=SnapState(total=10),
        created_at=datetime.now(timezone.utc),
    )
    store.save_snapshot(second)

    assert store.load_snapshot("agg-1") == second
    assert store.load_snapshot("missing") is None


def test_clear_removes_everything() -> None:
    store = InMemoryEventStore()
    store.append("agg-1", [Added(value=1)])
    store.save_snapshot(Snapshot(aggregate_id="agg-1", version=1, state=SnapState(total=1)))

    store.clear()

    assert store.all_aggregate_ids() == []
    assert store.load_snapshot("agg-1") is None
