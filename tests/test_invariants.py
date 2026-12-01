"""Property tests for the core guarantee.

Replaying any valid prefix of an aggregate's event sequence must reproduce the
exact state that existed at that point in time.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from hypothesis import given, settings
from hypothesis import strategies as st

from ledgerstate import Event, InvalidTransition, Ledger, ReducerRegistry
from ledgerstate.stores import InMemoryEventStore


@dataclass(frozen=True)
class InvState:
    status: str = "new"
    trail: tuple[str, ...] = ()


@dataclass(frozen=True)
class InvCreated(Event):
    event_type = "inv.Created"

    seq: int


@dataclass(frozen=True)
class InvActivated(Event):
    event_type = "inv.Activated"

    seq: int


@dataclass(frozen=True)
class InvDispensed(Event):
    event_type = "inv.Dispensed"

    seq: int


@dataclass(frozen=True)
class InvExpired(Event):
    event_type = "inv.Expired"

    seq: int


@dataclass(frozen=True)
class InvCancelled(Event):
    event_type = "inv.Cancelled"

    seq: int


EVENT_TYPES = [
    InvCreated,
    InvActivated,
    InvDispensed,
    InvExpired,
    InvCancelled,
]

FACTORIES = {cls.event_type: cls for cls in EVENT_TYPES}

ALLOWED: dict[str, list[str]] = {
    "new": [InvCreated.event_type],
    "created": [InvActivated.event_type, InvCancelled.event_type],
    "active": [InvDispensed.event_type, InvCancelled.event_type],
    "dispensed": [InvExpired.event_type],
    "expired": [],
    "cancelled": [],
}

NEXT_STATUS = {
    InvCreated.event_type: "created",
    InvActivated.event_type: "active",
    InvDispensed.event_type: "dispensed",
    InvExpired.event_type: "expired",
    InvCancelled.event_type: "cancelled",
}


def _transition(state: InvState, event: Event) -> InvState:
    if event.event_type not in ALLOWED[state.status]:
        raise InvalidTransition(f"{event.event_type} is not valid while {state.status!r}")
    return replace(
        state,
        status=NEXT_STATUS[event.event_type],
        trail=state.trail + (event.event_type,),
    )


def build_registry() -> ReducerRegistry:
    registry = ReducerRegistry(initial_state=InvState)
    for event_type in FACTORIES:
        registry.register(event_type, _transition)
    return registry


@st.composite
def valid_event_sequences(draw: st.DrawFn) -> list[Event]:
    events: list[Event] = []
    status = "new"
    steps = draw(st.integers(min_value=0, max_value=12))
    for seq in range(steps):
        allowed = ALLOWED[status]
        if not allowed:
            break
        event_type = allowed[draw(st.integers(min_value=0, max_value=len(allowed) - 1))]
        events.append(FACTORIES[event_type](seq=seq))
        status = NEXT_STATUS[event_type]
    return events


@settings(max_examples=75, deadline=None)
@given(events=valid_event_sequences())
def test_every_valid_prefix_reproduces_history(events: list[Event]) -> None:
    store = InMemoryEventStore()
    ledger = Ledger(store, "aggregate-1", registry=build_registry())

    captured = [ledger.apply(event) for event in events]

    for version, expected in enumerate(captured, start=1):
        assert ledger.replay(upto=version) == expected

    fresh = Ledger(store, "aggregate-1", registry=build_registry())
    expected_final = captured[-1] if captured else InvState()
    assert fresh.current_state == expected_final
    assert fresh.replay() == expected_final
    assert fresh.version == len(events)
    assert len(store.load("aggregate-1")) == len(events)


@settings(max_examples=50, deadline=None)
@given(events=valid_event_sequences())
def test_disallowed_events_on_terminal_or_current_state_are_rejected(
    events: list[Event],
) -> None:
    store = InMemoryEventStore()
    ledger = Ledger(store, "aggregate-1", registry=build_registry())

    state = InvState()
    for event in events:
        state = ledger.apply(event)

    allowed = set(ALLOWED[state.status])
    version_before = ledger.version

    for event_type, cls in FACTORIES.items():
        if event_type in allowed:
            continue
        with_try = cls(seq=999)
        assert event_type not in allowed
        try:
            ledger.apply(with_try)
        except InvalidTransition:
            pass
        else:  # pragma: no cover - a failing assertion is clearer than a bare fail
            raise AssertionError(f"{event_type} should have been rejected from {state.status!r}")

        assert ledger.version == version_before
        assert ledger.current_state == state
