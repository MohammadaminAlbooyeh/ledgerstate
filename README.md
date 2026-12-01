# ledgerstate

**Event-sourced state machines for Python.** Store the events, derive the state.

Instead of overwriting a `status` column and hoping a separate audit log stays
in sync, `ledgerstate` appends immutable events to a log and computes current
state by replaying them through a reducer. History and state become the same
thing, so they can never disagree.

```python
from dataclasses import dataclass, replace

from ledgerstate import Event, InvalidTransition, Ledger, ReducerRegistry
from ledgerstate.stores import InMemoryEventStore


@dataclass(frozen=True)
class OrderState:
    status: str = "new"


@dataclass(frozen=True)
class Created(Event):
    event_type = "order.Created"
    item: str


@dataclass(frozen=True)
class Activated(Event):
    event_type = "order.Activated"


def created(state: OrderState, event: Created) -> OrderState:
    if state.status != "new":
        raise InvalidTransition("order already exists")
    return replace(state, status="created")


def activated(state: OrderState, event: Activated) -> OrderState:
    if state.status != "created":
        raise InvalidTransition(f"cannot activate while {state.status!r}")
    return replace(state, status="active")


registry = ReducerRegistry(initial_state=OrderState)
registry.register(Created.event_type, created)
registry.register(Activated.event_type, activated)

store = InMemoryEventStore()
ledger = Ledger(store, "order-1", registry=registry)

ledger.apply(Created(item="book"))
ledger.apply(Activated())

assert ledger.current_state.status == "active"
assert len(ledger.history()) == 2
assert ledger.replay() == ledger.current_state
```

## Why

A mutable `status` field plus a hand-maintained audit table drifts: one code
path updates the column and forgets to log, or the other way around. When
someone asks *"what was this entity's state at 2:14pm last Tuesday, and who
changed it?"* the honest answer is often "we don't know".

`ledgerstate` makes the answer structural:

1. **Store only events.** Every change is an immutable row. There is no status
   column to update.
2. **Derive state with a reducer.** `(state, event) -> new_state` is also the
   transition table; illegal events raise `InvalidTransition` *before* anything
   is written.
3. **History and state are one thing.** Live state is just one view of the log.
4. **Snapshot only for speed.** Replaying from a snapshot is verified to equal
   replaying from zero, so it can never change the result — only the cost.

This matters most in regulated or audit-sensitive domains (healthcare, fintech,
anything with compliance requirements) where proving what happened is the
requirement, not a nice-to-have.

## Install

```bash
pip install ledgerstate
```

Optional backends:

```bash
pip install 'ledgerstate[sqlalchemy]'   # SQLAlchemy Core store
pip install 'ledgerstate[postgres]'     # Postgres store with append locking
```

Python 3.10+. MIT licensed. The core package has no database dependency.

## The guarantee

> Replaying any valid prefix of an aggregate's event sequence always reproduces
> the exact state that existed at that point in time.

This is checked on every commit with Hypothesis-generated event sequences,
across every registered reducer and every prefix length, rather than asserted
once in a hand-picked unit test.

## Layout

```
src/ledgerstate/      core library (Event, Ledger, reducers, snapshots, stores)
tests/                unit tests, property tests, store tests
docs/                 concepts and how-tos
examples/             a full prescription lifecycle example
```

## Documentation

- [Event sourcing 101](docs/event-sourcing-101.md)
- [Defining a reducer](docs/defining-a-reducer.md)
- [Snapshots](docs/snapshots.md)
- [Writing a store backend](docs/writing-a-store-backend.md)

## Status

`0.1.0` — early, but the core guarantee and the in-memory + SQLAlchemy +
Postgres stores are in place.

## License

MIT. See [LICENSE](LICENSE).
