from __future__ import annotations

import threading
from dataclasses import dataclass, replace

from ledgerstate import ConcurrencyError, Event, Ledger, ReducerRegistry
from ledgerstate.stores import InMemoryEventStore


@dataclass(frozen=True)
class ConcState:
    label: str = "empty"


@dataclass(frozen=True)
class ConcCreated(Event):
    event_type = "conc.Created"

    label: str


def _created(state: ConcState, event: ConcCreated) -> ConcState:
    return replace(state, label=event.label)


def build_registry() -> ReducerRegistry:
    registry = ReducerRegistry(initial_state=ConcState)
    registry.register(ConcCreated.event_type, _created)
    return registry


class _Outcome:
    def __init__(self) -> None:
        self.succeeded = 0
        self.conflicts = 0
        self.errors: list[BaseException] = []
        self._lock = threading.Lock()

    def record(self, error: BaseException | None) -> None:
        with self._lock:
            if error is None:
                self.succeeded += 1
            elif isinstance(error, ConcurrencyError):
                self.conflicts += 1
            else:
                self.errors.append(error)


def _race(ledgers: list[Ledger]) -> _Outcome:
    outcome = _Outcome()
    barrier = threading.Barrier(len(ledgers))

    def run(index: int) -> None:
        ledger = ledgers[index]
        event = ConcCreated(label=f"writer-{index}")
        barrier.wait(timeout=5)
        try:
            ledger.apply(event, expected_version=0)
        except BaseException as exc:  # noqa: BLE001 - captured for the assertion
            outcome.record(exc)
        else:
            outcome.record(None)

    threads = [threading.Thread(target=run, args=(index,)) for index in range(len(ledgers))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    return outcome


def test_two_appends_racing_on_the_same_aggregate_leave_one_event() -> None:
    store = InMemoryEventStore()
    registry = build_registry()

    ledgers = [Ledger(store, "aggregate-1", registry=registry) for _ in range(2)]
    for ledger in ledgers:
        assert ledger.version == 0  # both load before the race starts

    outcome = _race(ledgers)

    assert outcome.errors == []
    assert outcome.succeeded == 1
    assert outcome.conflicts == 1
    assert store.latest_version("aggregate-1") == 1
    assert len(store.load("aggregate-1")) == 1


def test_many_appends_racing_leave_exactly_one_winner() -> None:
    store = InMemoryEventStore()
    registry = build_registry()

    ledgers = [Ledger(store, "aggregate-1", registry=registry) for _ in range(8)]
    for ledger in ledgers:
        assert ledger.version == 0

    outcome = _race(ledgers)

    assert outcome.errors == []
    assert outcome.succeeded == 1
    assert outcome.conflicts == 7
    assert len(store.load("aggregate-1")) == 1


def test_loser_can_refresh_and_retry() -> None:
    store = InMemoryEventStore()
    registry = build_registry()

    winner = Ledger(store, "aggregate-1", registry=registry)
    loser = Ledger(store, "aggregate-1", registry=registry)
    assert loser.version == 0

    winner.apply(ConcCreated(label="winner"), expected_version=0)

    try:
        loser.apply(ConcCreated(label="loser"), expected_version=0)
    except ConcurrencyError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected the stale append to lose")

    assert loser.version == 0
    loser.refresh()
    assert loser.version == 1
    assert loser.current_state == ConcState(label="winner")
