# Event sourcing 101

## The problem

Most lifecycle code looks like this:

```
┌──────────────────┐        ┌──────────────────┐
│  entities        │        │  audit_log       │
│  id, status, ... │        │  id, status, ... │
└──────────────────┘        └──────────────────┘
        ▲                            ▲
        └──────── both updated by hand ────────┘
```

The current value lives in a mutable row. A separate audit table is supposed to
mirror it. Nothing enforces the mirror. Sooner or later one code path updates
`status` and forgets the log, or logs but fails after the update, and the two
drift. The system only reliably knows the latest value, not how it got there.

In regulated domains the question is not "what is the status now?" but
*"what was the status at 2:14pm last Tuesday, and who changed it?"* A mutable
row cannot answer that. Its audit log can only answer it if it stayed in sync —
which is exactly what was never guaranteed.

## The inversion

Event sourcing stores the thing that actually happened, and derives the current
value:

```
   commands
      │
      ▼
┌───────────────┐   validate (state, event) -> new_state
│    reducer    │──────────────────────────────────────┐
└───────────────┘                                      │
      │ append                                         ▼
      ▼                                        current state
┌─────────────────────────────────────────┐        (derived)
│ event log (append-only, immutable)      │
│ #1 Created     #2 Activated  #3 ...     │────────────┘
└─────────────────────────────────────────┘   replay from zero
```

```
state(0) = initial
state(n) = reduce(state(n-1), event(n))
```

The log is the only source of truth. "Current status" is not a column; it is
`state(latest)`. The audit trail and the current state are the same data,
viewed at different points. They cannot disagree.

## The words

- **Aggregate** — the thing with a lifecycle and an id: an order, a
  prescription, a payment.
- **Event** — an immutable fact about the aggregate, named in the past tense.
- **Reducer** — a pure function `(state, event) -> new_state`, also serving as
  the transition table.
- **Version** — the position of an event in the aggregate's log, starting at 1.
- **Snapshot** — a cached `(state, version)` so reads do not replay from zero.

## Why "valid prefix"

The central guarantee is:

> Replaying any valid prefix of an aggregate's event sequence always reproduces
> the exact state that existed at that point in time.

The state at version *k* is definitionally the fold of the first *k* events. If
a snapshot or a cache ever disagrees with that fold, it is wrong. `ledgerstate`
tests this directly: Hypothesis generates valid event sequences, and for every
prefix it asserts `replay(upto=prefix) == state recorded live at that prefix`.

## What this buys you

- **Auditability by construction.** History is not optional bookkeeping.
- **Rejected illegal sequences.** A bad event raises `InvalidTransition` before
  it is written, so the log only contains sequences that were valid when they
  happened.
- **Reproducibility.** Given the log, you can rebuild state anywhere: a bug
  report, a new read model, a migration.
- **Debugging.** "What changed and when" is a query over events, not a guess.

## What it costs

- Logs grow forever; you need snapshots (or archival) to keep reads fast.
- Event schemas evolve; old payloads must stay readable (add fields with
  defaults, version your event types).
- Not every write is naturally an event; some snapshots of external data are
  awkward to model. Keep events about decisions the aggregate made.
