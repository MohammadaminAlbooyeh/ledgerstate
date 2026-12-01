# Defining a reducer

A reducer is the whole state machine: it maps the current state and an incoming
event to the next state, and refuses events that are illegal right now.

```python
def reduce(state: OrderState, event: Event) -> OrderState:
    ...
```

## Events

Events are frozen dataclasses. `event_type` is what gets persisted and is used
to find the class again while replaying.

```python
from dataclasses import dataclass
from ledgerstate import Event


@dataclass(frozen=True)
class Created(Event):
    event_type = "order.Created"
    item: str


@dataclass(frozen=True)
class Activated(Event):
    event_type = "order.Activated"
    activated_by: str
```

The default `to_payload()` / `from_payload()` handle flat dataclasses
(including `datetime`, `UUID`, and enums via `to_jsonable`). Override
`from_payload` if a field needs custom decoding.

## The reducer

Reducers must be pure: no I/O, no clocks, no globals. Return a new state
instead of mutating the old one.

```python
from dataclasses import replace
from ledgerstate import InvalidTransition


def created(state: OrderState, event: Created) -> OrderState:
    if state.status != "new":
        raise InvalidTransition("an order can only be created once")
    return OrderState(status="created", item=event.item)


def activated(state: OrderState, event: Activated) -> OrderState:
    if state.status != "created":
        raise InvalidTransition(f"cannot activate while {state.status!r}")
    return replace(state, status="active", activated_by=event.activated_by)
```

Raising `InvalidTransition` is important: `Ledger.apply` runs the reducer
*before* it appends, so nothing is written when a transition is rejected.

## Registering

A registry is the transition table. Give it an initial-state factory and one
handler per event type.

```python
from ledgerstate import ReducerRegistry

registry = ReducerRegistry(initial_state=OrderState)
registry.register(Created.event_type, created)
registry.register(Activated.event_type, activated)
```

Then bind a ledger to an aggregate:

```python
from ledgerstate import Ledger
from ledgerstate.stores import InMemoryEventStore

ledger = Ledger(InMemoryEventStore(), "order-1", registry=registry)
ledger.apply(Created(item="book"))
ledger.apply(Activated(activated_by="alice"))
```

## The decorator form

For module-level registration, use `@reducer` with the process-wide default
registry:

```python
from ledgerstate import reducer

@reducer("order.Created")
def created(state, event):
    ...
```

Prefer an explicit `ReducerRegistry` per bounded context (or per test) so event
types do not leak between domains.

## Rules of thumb

- **One handler per event type.** If two aggregates handle the same event
  differently, give them separate registries.
- **Validate, then transition.** Put the legality check first.
- **Keep state serializable.** Snapshots encode state; plain dataclasses of
  primitives, tuples, dicts, enums, and datetimes work out of the box.
- **Never branch on external input.** The reducer sees only `(state, event)`,
  which is what makes replay deterministic.
- **Reject loudly.** An unexpected state is a bug or an illegal sequence; raise
  `InvalidTransition` rather than silently ignoring it.

## Testing a transition table

Test valid transitions, invalid transitions (assert the store stayed empty),
and unknown event types. Then add a Hypothesis property test that builds valid
sequences and checks every prefix — see `tests/test_invariants.py`.
