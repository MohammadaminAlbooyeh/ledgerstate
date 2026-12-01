# Writing a store backend

A backend is anything that satisfies
`ledgerstate.stores.base.EventStore`. There are five methods, and a small set of
semantic rules.

```python
from typing import Protocol, Sequence
from ledgerstate.event import Event
from ledgerstate.snapshot import Snapshot
from ledgerstate.stores.base import EventRecord


class EventStore(Protocol):
    def append(
        self,
        aggregate_id: str,
        events: Sequence[Event],
        expected_version: int | None = None,
    ) -> list[EventRecord]: ...

    def load(self, aggregate_id: str, *, after_version: int = 0) -> list[EventRecord]: ...

    def latest_version(self, aggregate_id: str) -> int: ...

    def save_snapshot(self, snapshot: Snapshot) -> None: ...

    def load_snapshot(self, aggregate_id: str) -> Snapshot | None: ...
```

## Semantics

### `append`

- Assign versions sequentially starting at `latest_version + 1`.
- Append the whole batch **atomically**: either all events are stored or none.
- If `expected_version` is not `None` and does not equal the current version,
  raise `ConcurrencyError` and write nothing.
- Return the stored `EventRecord`s in order.
- `expected_version=0` means "this aggregate must be brand new".

The ledger passes the version it believes the aggregate is at, which is how
optimistic concurrency works:

```python
# Ledger.apply, simplified
new_state = registry.apply(self.current_state, event)     # validate first
records = store.append(self.aggregate_id, [event], expected_version=self.version)
```

### `load`

- Return records with `version > after_version`, ordered by version ascending.
- Return `[]` for an unknown aggregate.

### `latest_version`

- Return the highest stored version, or `0` for an unknown aggregate.

### Snapshots

- Keep at most one snapshot per aggregate; `save_snapshot` replaces it.
- Encode state with `state_to_payload` and decode with `state_from_payload` so
  types survive a roundtrip. In-memory backends may keep the object directly.
- `load_snapshot` returns `None` when absent.

## Concurrency

For a single-process backend, a lock around append is enough (see
`InMemoryEventStore`). For databases, prefer a transaction plus one of:

- **Optimistic** — `INSERT ... WHERE current version = expected` and return a
  conflict when the row count is zero.
- **Pessimistic** — `SELECT ... FOR UPDATE` on the aggregate's latest row before
  reading the version (`PostgresEventStore` does this).

`PostgresEventStore` also takes a transaction-scoped advisory lock for the first
append, because there is no existing row to lock yet.

## A skeleton

```python
from ledgerstate.errors import ConcurrencyError
from ledgerstate.stores.base import EventRecord


class MyStore:
    def append(self, aggregate_id, events, expected_version=None):
        batch = list(events)
        with self.transaction() as tx:
            current = self._current_version(tx, aggregate_id)
            if expected_version is not None and current != expected_version:
                raise ConcurrencyError(f"expected {expected_version}, at {current}")
            records = [
                EventRecord.from_event(aggregate_id, current + i, event)
                for i, event in enumerate(batch, start=1)
            ]
            for record in records:
                self._insert(tx, record)
            return records

    def load(self, aggregate_id, *, after_version=0):
        return self._select(after_version=after_version)

    def latest_version(self, aggregate_id):
        return self._current_version(None, aggregate_id)

    def save_snapshot(self, snapshot):
        self._upsert_snapshot(snapshot)

    def load_snapshot(self, aggregate_id):
        return self._select_snapshot(aggregate_id)
```

Use `EventRecord.from_event(aggregate_id, version, event)` to get the canonical
version/event-type/payload/created-at tuple, and `record.to_event()` to rebuild
an event on read.

## Test checklist

Mirror `tests/stores/test_in_memory_store.py`:

- [ ] versions start at 1 and increase by one per event
- [ ] `load` returns ordered records and respects `after_version`
- [ ] `latest_version` is `0` for a missing aggregate
- [ ] `expected_version` mismatch raises `ConcurrencyError` and writes nothing
- [ ] different aggregates are isolated
- [ ] records roundtrip: `record.to_event() == original_event`
- [ ] snapshots roundtrip, replace correctly, and return `None` when absent

Then run the ledger-level suites (`test_ledger_apply`, `test_replay`,
`test_snapshots`, `test_concurrent_append`) against your store.
