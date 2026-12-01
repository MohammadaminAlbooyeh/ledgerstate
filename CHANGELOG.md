# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - TBD

### Added

- `Event` base class with JSON payload serialization and lookup by event type.
- `ReducerRegistry` and the `@reducer` decorator for registering the transition table.
- `Ledger` with `apply()`, `apply_many()`, `current_state`, `version`, `replay()`
  and `history()`.
- Snapshots: `Snapshot`, `SnapshotPolicy`, type-preserving state codec, and
  replay-from-snapshot.
- Stores: `InMemoryEventStore`, `SQLAlchemyEventStore` (events + snapshots
  tables), and `PostgresEventStore` (row/advisory locking for concurrent
  appends).
- Errors: `InvalidTransition`, `UnknownEventType`, `DuplicateEventType`,
  `ConcurrencyError`, `SnapshotError`.
- Property tests (Hypothesis) covering the "replay any valid prefix" guarantee.
- Prescription lifecycle example (`examples/prescription_lifecycle`).
- Documentation: event sourcing 101, defining reducers, snapshots, writing a
  store backend.
- CI (lint, typecheck, unit + property tests) and PyPI publishing workflows.

[Unreleased]: https://github.com/ledgerstate/ledgerstate/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ledgerstate/ledgerstate/releases/tag/v0.1.0
