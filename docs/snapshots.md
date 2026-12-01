# Snapshots

Replaying thousands of events on every read is slow. A snapshot stores a derived
state together with the event version it was computed at, so reads can start
from the snapshot and replay only the tail.

## The guarantee still holds

> Replaying from a snapshot always produces the identical state as replaying
> from zero.

A snapshot is *only* a cache. `Ledger.replay()` deliberately ignores snapshots
and folds every event, which makes it an independent check:

```python
reopened = Ledger(store, aggregate_id, registry=registry)  # uses snapshot + tail
assert reopened.current_state == ledger.replay()            # fold from zero
```

`tests/test_snapshots.py` asserts this, and the property tests in
`tests/test_invariants.py` assert the stronger prefix form on every commit.

## Taking snapshots

Attach a policy to the ledger. A snapshot is taken after any append that lands
on a multiple of `every`:

```python
from ledgerstate import Ledger, SnapshotPolicy

ledger = Ledger(
    store,
    "order-1",
    registry=registry,
    snapshot_policy=SnapshotPolicy(every=100),
)
```

| Policy | Behavior |
| --- | --- |
| `SnapshotPolicy(every=100)` | Snapshot at versions 100, 200, 300, ... |
| `SnapshotPolicy(every=None)` | Never snapshot |
| `snapshot_policy=None` | Never snapshot |

The store keeps the latest snapshot per aggregate; older ones are replaced.

## Reading with snapshots

`Ledger.current_state` loads the latest snapshot, then applies events after its
version:

```python
snapshot = store.load_snapshot("order-1")
# snapshot.version == 100, snapshot.state == state after event 100
state = snapshot.state
for record in store.load("order-1", after_version=snapshot.version):
    state = registry.apply(state, record.to_event())
```

`Ledger.replay(upto=k)` remains the from-zero path; replay-from-snapshot is
implemented in `ledgerstate.snapshot.replay_from_snapshot`.

## Tradeoff

- **Larger `every`** — fewer writes, more replay on a cold read.
- **Smaller `every`** — faster cold reads, more snapshot writes and storage.

Pick a value based on how often an aggregate is read relative to how often it
changes. A snapshot per write is almost always wrong; so is never snapshotting a
stream with tens of thousands of events.

## State serialization

Snapshots are encoded with `state_to_payload` / `state_from_payload`, which
preserve types for:

- primitives, lists, tuples, dicts
- dataclasses (recursively)
- enums
- `datetime` and `date`

In-memory stores keep state objects directly and skip encoding. SQL-backed
stores encode to JSON. If your state contains something else, ensure it can be
rebuilt or provide your own encode/decode at the store boundary.

## A note on schema change

A snapshot is a cached *view*. If reducers change, old snapshots may no longer
match what replaying from zero would produce. Either keep reducers backward
compatible, or drop/rebuild snapshots when you deploy a reducer change. The
prefix property test is how you notice.
