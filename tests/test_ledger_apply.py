from __future__ import annotations

from dataclasses import dataclass, replace

import pytest

from ledgerstate import (
    Event,
    InvalidTransition,
    Ledger,
    ReducerRegistry,
    UnknownEventType,
)
from ledgerstate.stores import InMemoryEventStore


@dataclass(frozen=True)
class OrderState:
    status: str = "new"
    item: str | None = None


@dataclass(frozen=True)
class Created(Event):
    event_type = "apply.Created"

    item: str


@dataclass(frozen=True)
class Activated(Event):
    event_type = "apply.Activated"


@dataclass(frozen=True)
class Cancelled(Event):
    event_type = "apply.Cancelled"


@dataclass(frozen=True)
class Shipped(Event):
    event_type = "apply.Shipped"


def _created(state: OrderState, event: Created) -> OrderState:
    if state.status != "new":
        raise InvalidTransition(f"cannot create while {state.status!r}")
    return OrderState(status="created", item=event.item)


def _activated(state: OrderState, event: Activated) -> OrderState:
    if state.status != "created":
        raise InvalidTransition(f"cannot activate while {state.status!r}")
    return replace(state, status="active")


def _cancelled(state: OrderState, event: Cancelled) -> OrderState:
    if state.status in {"new", "cancelled"}:
        raise InvalidTransition(f"cannot cancel while {state.status!r}")
    return replace(state, status="cancelled")


def build_registry() -> ReducerRegistry:
    registry = ReducerRegistry(initial_state=OrderState)
    registry.register(Created.event_type, _created)
    registry.register(Activated.event_type, _activated)
    registry.register(Cancelled.event_type, _cancelled)
    return registry


@pytest.fixture
def store() -> InMemoryEventStore:
    return InMemoryEventStore()


@pytest.fixture
def ledger(store: InMemoryEventStore) -> Ledger:
    return Ledger(store, "order-1", registry=build_registry())


def test_valid_transitions_update_state(ledger: Ledger) -> None:
    assert ledger.current_state == OrderState()

    state = ledger.apply(Created(item="book"))
    assert state == OrderState(status="created", item="book")

    state = ledger.apply(Activated())
    assert state == OrderState(status="active", item="book")
    assert ledger.version == 2


def test_invalid_transition_raises_and_writes_nothing(ledger: Ledger, store) -> None:
    with pytest.raises(InvalidTransition):
        ledger.apply(Activated())

    assert store.load("order-1") == []
    assert ledger.current_state == OrderState()
    assert ledger.version == 0


def test_ledger_stays_usable_after_a_rejected_transition(ledger: Ledger) -> None:
    with pytest.raises(InvalidTransition):
        ledger.apply(Cancelled())

    ledger.apply(Created(item="pen"))
    assert ledger.current_state.status == "created"


def test_unknown_event_type_is_rejected_before_writing(ledger: Ledger, store) -> None:
    with pytest.raises(UnknownEventType):
        ledger.apply(Shipped())

    assert store.load("order-1") == []
    assert ledger.version == 0


def test_apply_many_is_atomic(ledger: Ledger, store) -> None:
    with pytest.raises(InvalidTransition):
        ledger.apply_many([Created(item="book"), Activated(), Activated()])

    assert store.load("order-1") == []
    assert ledger.version == 0

    state = ledger.apply_many([Created(item="book"), Activated()])
    assert state.status == "active"
    assert [record.event_type for record in store.load("order-1")] == [
        Created.event_type,
        Activated.event_type,
    ]


def test_apply_many_empty_is_a_noop(ledger: Ledger, store) -> None:
    assert ledger.apply_many([]) == OrderState()
    assert store.load("order-1") == []


def test_second_ledger_instance_sees_the_same_state(store: InMemoryEventStore) -> None:
    first = Ledger(store, "order-1", registry=build_registry())
    first.apply(Created(item="book"))

    second = Ledger(store, "order-1", registry=build_registry())
    assert second.current_state == first.current_state
    assert second.version == 1


def test_aggregates_are_isolated(store: InMemoryEventStore) -> None:
    registry = build_registry()
    first = Ledger(store, "order-1", registry=registry)
    second = Ledger(store, "order-2", registry=registry)

    first.apply(Created(item="book"))

    assert second.current_state == OrderState()
    assert second.version == 0
