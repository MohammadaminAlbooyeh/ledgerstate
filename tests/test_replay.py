from __future__ import annotations

from dataclasses import dataclass, replace

from ledgerstate import Event, Ledger, ReducerRegistry
from ledgerstate.stores import InMemoryEventStore


@dataclass(frozen=True)
class CounterState:
    status: str = "new"
    count: int = 0


@dataclass(frozen=True)
class Started(Event):
    event_type = "replay.Started"


@dataclass(frozen=True)
class Incremented(Event):
    event_type = "replay.Incremented"

    by: int


@dataclass(frozen=True)
class Stopped(Event):
    event_type = "replay.Stopped"


def _started(state: CounterState, event: Started) -> CounterState:
    return replace(state, status="running")


def _incremented(state: CounterState, event: Incremented) -> CounterState:
    return replace(state, count=state.count + event.by)


def _stopped(state: CounterState, event: Stopped) -> CounterState:
    return replace(state, status="stopped")


def build_registry() -> ReducerRegistry:
    registry = ReducerRegistry(initial_state=CounterState)
    registry.register(Started.event_type, _started)
    registry.register(Incremented.event_type, _incremented)
    registry.register(Stopped.event_type, _stopped)
    return registry


def _seed(store: InMemoryEventStore) -> Ledger:
    ledger = Ledger(store, "counter-1", registry=build_registry())
    for event in [Started(), Incremented(by=2), Incremented(by=3), Stopped()]:
        ledger.apply(event)
    return ledger


def test_replay_from_zero_reproduces_live_state() -> None:
    store = InMemoryEventStore()
    live = _seed(store)

    fresh = Ledger(store, "counter-1", registry=build_registry())

    assert fresh.replay() == live.current_state
    assert fresh.current_state == live.current_state
    assert fresh.version == live.version == 4


def test_every_valid_prefix_reproduces_the_state_at_that_time() -> None:
    store = InMemoryEventStore()
    registry = build_registry()
    ledger = Ledger(store, "counter-1", registry=registry)

    captured = []
    for event in [Started(), Incremented(by=2), Incremented(by=3), Stopped()]:
        captured.append(ledger.apply(event))

    assert captured == [
        CounterState(status="running", count=0),
        CounterState(status="running", count=2),
        CounterState(status="running", count=5),
        CounterState(status="stopped", count=5),
    ]

    for version, expected in enumerate(captured, start=1):
        assert ledger.replay(upto=version) == expected


def test_replay_of_empty_stream_is_the_initial_state() -> None:
    store = InMemoryEventStore()
    ledger = Ledger(store, "missing", registry=build_registry())

    assert ledger.replay() == CounterState()
    assert ledger.replay(upto=10) == CounterState()
    assert ledger.current_state == CounterState()


def test_replay_does_not_mutate_the_ledger() -> None:
    store = InMemoryEventStore()
    live = _seed(store)
    before = live.current_state

    live.replay(upto=1)
    live.replay()

    assert live.current_state == before
