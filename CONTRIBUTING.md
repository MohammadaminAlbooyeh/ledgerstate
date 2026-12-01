# Contributing

Thanks for taking a look at `ledgerstate`. This guide keeps changes consistent.

## Development setup

```bash
git clone https://github.com/ledgerstate/ledgerstate.git
cd ledgerstate
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

## Checks

Run the same checks CI runs before opening a pull request:

```bash
ruff check .
ruff format --check .
mypy
pytest
```

To run everything including coverage:

```bash
pytest --cov=ledgerstate --cov-report=term-missing
```

## Design principles

- **Events are immutable.** Never mutate a stored event or its payload.
- **Reducers are pure.** Given the same `(state, event)`, always return the same
  new state. Do not touch I/O, clocks, or globals.
- **Validate before writing.** An invalid event must raise `InvalidTransition`
  before the store sees it. The ledger relies on this ordering.
- **Snapshots are an optimization only.** Any change must preserve
  `replay-from-snapshot == replay-from-zero`; the property tests enforce it.
- **Keep the core dependency-free.** SQLAlchemy and Postgres support live behind
  optional extras.

## Tests

- Add a unit test for behavior and, when it touches the core guarantee, a
  Hypothesis property test in `tests/test_invariants.py`.
- Store backends need the same behavioral tests as the in-memory backend:
  append ordering, `expected_version` conflicts, snapshot roundtrips, and
  aggregate isolation.
- Concurrent-append changes must keep `tests/test_concurrent_append.py` green.

## Docs

If you change public behavior, update the relevant page in `docs/` and add an
entry under `Unreleased` in `CHANGELOG.md`.

## Commits and pull requests

- Keep commits focused and write imperative messages
  (`Add Postgres advisory lock for first append`).
- Describe the "why" in the PR body, and mention behavioral changes explicitly.
- Do not commit secrets, credentials, or generated build artifacts.

## License

By contributing you agree that your contributions are licensed under the MIT
License (see `LICENSE`).
