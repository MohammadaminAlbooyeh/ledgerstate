from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from ledgerstate import ConcurrencyError, Event  # noqa: E402
from ledgerstate.snapshot import Snapshot  # noqa: E402
from ledgerstate.stores.sqlalchemy_store import SQLAlchemyEventStore  # noqa: E402


@dataclass(frozen=True)
class Added(Event):
    event_type = "store.sql.Added"

    value: int


@dataclass(frozen=True)
class SnapState:
    total: int
    note: str


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    yield engine
    engine.dispose()


@pytest.fixture
def store(engine):
    store = SQLAlchemyEventStore(engine)
    store.create_all()
    return store


def test_append_and_load(store) -> None:
    records = store.append("agg-1", [Added(value=1), Added(value=2)])

    assert [record.version for record in records] == [1, 2]
    loaded = store.load("agg-1")
    assert [record.version for record in loaded] == [1, 2]
    assert [record.to_event() for record in loaded] == [Added(value=1), Added(value=2)]
    assert store.latest_version("agg-1") == 2


def test_load_after_version(store) -> None:
    store.append("agg-1", [Added(value=1), Added(value=2), Added(value=3)])

    assert [record.version for record in store.load("agg-1", after_version=1)] == [2, 3]


def test_expected_version_conflict_writes_nothing(store) -> None:
    store.append("agg-1", [Added(value=1)])

    with pytest.raises(ConcurrencyError):
        store.append("agg-1", [Added(value=2)], expected_version=0)

    assert [record.to_event() for record in store.load("agg-1")] == [Added(value=1)]


def test_aggregates_are_isolated(store) -> None:
    store.append("agg-1", [Added(value=1)])
    store.append("agg-2", [Added(value=2)])

    assert store.latest_version("agg-1") == 1
    assert store.latest_version("agg-2") == 1
    assert store.latest_version("missing") == 0


def test_snapshot_roundtrip_and_replacement(store) -> None:
    first = Snapshot(
        aggregate_id="agg-1",
        version=2,
        state=SnapState(total=3, note="first"),
        created_at=datetime.now(timezone.utc),
    )
    store.save_snapshot(first)

    loaded = store.load_snapshot("agg-1")
    assert loaded is not None
    assert loaded.aggregate_id == "agg-1"
    assert loaded.version == 2
    assert loaded.state == SnapState(total=3, note="first")
    assert isinstance(loaded.state, SnapState)

    second = Snapshot(
        aggregate_id="agg-1",
        version=4,
        state=SnapState(total=10, note="second"),
    )
    store.save_snapshot(second)

    replaced = store.load_snapshot("agg-1")
    assert replaced is not None
    assert replaced.version == 4
    assert replaced.state == SnapState(total=10, note="second")


def test_snapshot_missing_returns_none(store) -> None:
    assert store.load_snapshot("missing") is None


def test_events_are_visible_to_a_second_store_instance(engine, store) -> None:
    store.append("agg-1", [Added(value=1)])

    other = SQLAlchemyEventStore(engine)
    assert other.latest_version("agg-1") == 1
    assert other.load("agg-1")[0].to_event() == Added(value=1)


def test_create_all_is_idempotent(store) -> None:
    store.create_all()
    store.append("agg-1", [Added(value=1)])
    assert store.latest_version("agg-1") == 1
