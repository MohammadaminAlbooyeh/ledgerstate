"""End-to-end demo of the prescription lifecycle.

Run it after installing the project in editable mode::

    pip install -e .
    python examples/prescription_lifecycle/demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

try:  # imported as ``examples.prescription_lifecycle.demo``
    from . import events
    from .reducer import PrescriptionState, build_registry
except ImportError:  # executed directly as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import events  # type: ignore[no-redef]
    from reducer import PrescriptionState, build_registry  # type: ignore[no-redef]

from ledgerstate import InvalidTransition, Ledger, SnapshotPolicy
from ledgerstate.stores import InMemoryEventStore


def main() -> None:
    store = InMemoryEventStore()
    registry = build_registry()
    ledger = Ledger(
        store,
        "rx-1001",
        registry=registry,
        snapshot_policy=SnapshotPolicy(every=2),
    )

    ledger.apply(
        events.PrescriptionDrafted(
            prescription_id="rx-1001",
            patient_id="patient-42",
            drug="amoxicillin",
        )
    )
    ledger.apply(events.PrescriptionActivated(prescription_id="rx-1001", activated_by="dr-smith"))
    print("after activation:", ledger.current_state)

    try:
        ledger.apply(events.PrescriptionExpired(prescription_id="rx-1001"))
    except InvalidTransition as exc:
        print("rejected illegal transition:", exc)

    ledger.apply(events.PrescriptionDispensed(prescription_id="rx-1001", dispensed_by="pharmacy-7"))
    ledger.apply(events.PrescriptionExpired(prescription_id="rx-1001"))

    print("final state:", ledger.current_state)
    print("events stored:", [record.event_type for record in ledger.history()])
    print("replay from zero:", ledger.replay())

    snapshot = store.load_snapshot("rx-1001")
    print("snapshot at version:", snapshot.version if snapshot else None)

    reopened = Ledger(store, "rx-1001", registry=registry)
    print("reopened from snapshot + tail:", reopened.current_state)
    assert reopened.current_state == ledger.replay()
    print("snapshot + tail equals replay from zero: OK")

    assert isinstance(ledger.current_state, PrescriptionState)


if __name__ == "__main__":
    main()
