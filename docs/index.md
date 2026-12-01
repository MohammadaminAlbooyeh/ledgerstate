# ledgerstate documentation

`ledgerstate` is an event-sourced state machine for Python. You append events
to a log; current state is derived by replaying them through reducers.

## Start here

| Page | What it covers |
| --- | --- |
| [Event sourcing 101](event-sourcing-101.md) | The problem this solves, and the model in one diagram. |
| [Defining a reducer](defining-a-reducer.md) | Writing a transition table with `(state, event) -> new_state`. |
| [Snapshots](snapshots.md) | When snapshots are taken, and why they cannot change results. |
| [Writing a store backend](writing-a-store-backend.md) | Implementing the `EventStore` protocol for a new database. |

## The model

```
                 append only
   command ──▶ reducer.validate ──▶ ┌──────────────┐
                                    │ event store  │  Created, Activated, ...
                                    └──────┬───────┘
                                           │ replay
                                           ▼
                                     current state
```

- An **event** is an immutable fact: `Created`, `Activated`, `Dispensed`.
- A **reducer** maps `(current_state, event) -> new_state`, and raises
  `InvalidTransition` when the event is not legal.
- A **ledger** is the handle for one aggregate (one order, one prescription).
- A **store** persists events and snapshots. The in-memory store is built in;
  SQLAlchemy and Postgres are optional backends.

## Quickstart

```python
from ledgerstate import Ledger, SnapshotPolicy
from ledgerstate.stores import InMemoryEventStore

store = InMemoryEventStore()
ledger = Ledger(store, "order-1", registry=registry, snapshot_policy=SnapshotPolicy(every=50))

ledger.apply(Created(item="book"))
ledger.apply(Activated())

print(ledger.current_state)   # derived, never stored as a mutable field
print(ledger.history())       # the events that produced it
```
