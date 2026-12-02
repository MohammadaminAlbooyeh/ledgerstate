"""Behavioral tests for PostgresEventStore against a real Postgres server.

Skipped unless ``LEDGERSTATE_POSTGRES_URL`` is set, e.g.
``postgresql+psycopg://postgres:postgres@localhost:5432/ledgerstate``.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("psycopg")

POSTGRES_URL = os.environ.get("LEDGERSTATE_POSTGRES_URL")
if not POSTGRES_URL:
    pytest.skip("LEDGERSTATE_POSTGRES_URL not set", allow_module_level=True)

from sqlalchemy import create_engine  # noqa: E402

from ledgerstate import ConcurrencyError, Event  # noqa: E402
from ledgerstate.snapshot import Snapshot  # noqa: E402
from ledgerstate.stores.postgres_store import PostgresEventStore  # noqa: E402


@dataclass(frozen=True)
class Added(Event):
    event_type = "store.pg.Added"

    value: int


@dataclass(frozen=True)
class SnapState:
    total: int


@pytest.fixture
def store():
    engine = create_engine(POSTGRES_URL, pool_size=10)
    store = PostgresEventStore(engine)
    store.drop_all()
    store.create_all()
    yield store
    store.drop_all()
    engine.dispose()


def test_append_and_load(store) -> None:
    records = store.append("agg-1", [Added(value=1), Added(value=2)])

    assert [r.version for r in records] == [1, 2]
    assert [r.to_event() for r in store.load("agg-1")] == [Added(value=1), Added(value=2)]
    assert [r.version for r in store.load("agg-1", after_version=1)] == [2]
    assert store.latest_version("agg-1") == 2


def test_expected_version_conflict_writes_nothing(store) -> None:
    store.append("agg-1", [Added(value=1)])

    with pytest.raises(ConcurrencyError):
        store.append("agg-1", [Added(value=2)], expected_version=0)

    assert [r.to_event() for r in store.load("agg-1")] == [Added(value=1)]


def test_aggregates_are_isolated(store) -> None:
    store.append("agg-1", [Added(value=1)])
    store.append("agg-2", [Added(value=2)])

    assert store.latest_version("agg-1") == 1
    assert store.latest_version("agg-2") == 1
    assert store.latest_version("missing") == 0


def test_snapshot_roundtrip(store) -> None:
    store.save_snapshot(Snapshot(aggregate_id="agg-1", version=2, state=SnapState(total=3)))
    store.save_snapshot(Snapshot(aggregate_id="agg-1", version=4, state=SnapState(total=9)))

    loaded = store.load_snapshot("agg-1")
    assert loaded is not None
    assert loaded.version == 4
    assert loaded.state == SnapState(total=9)
    assert store.load_snapshot("missing") is None


def _race(store, aggregate_id: str, expected_version: int, workers: int = 8):
    barrier = threading.Barrier(workers)
    results: list[str] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        barrier.wait()
        try:
            store.append(aggregate_id, [Added(value=i)], expected_version=expected_version)
            outcome = "ok"
        except ConcurrencyError:
            outcome = "conflict"
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_concurrent_first_append_exactly_one_wins(store) -> None:
    results = _race(store, "agg-new", expected_version=0)

    assert results.count("ok") == 1
    assert results.count("conflict") == len(results) - 1
    assert store.latest_version("agg-new") == 1


def test_concurrent_append_to_existing_aggregate_exactly_one_wins(store) -> None:
    store.append("agg-1", [Added(value=0)])

    results = _race(store, "agg-1", expected_version=1)

    assert results.count("ok") == 1
    assert store.latest_version("agg-1") == 2
