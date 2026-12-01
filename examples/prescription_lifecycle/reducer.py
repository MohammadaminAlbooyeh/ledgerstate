"""The prescription state and its transition table."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ledgerstate import Event, InvalidTransition, ReducerRegistry

try:  # imported as ``examples.prescription_lifecycle.reducer``
    from . import events
except ImportError:  # executed directly as a script from this directory
    import events  # type: ignore[no-redef]


@dataclass(frozen=True)
class PrescriptionState:
    status: str = "new"
    prescription_id: str | None = None
    patient_id: str | None = None
    drug: str | None = None
    activated_by: str | None = None
    dispensed_by: str | None = None


def _expect(state: PrescriptionState, allowed: set[str], event: Event) -> None:
    if state.status not in allowed:
        raise InvalidTransition(
            f"{event.event_type} is not valid while prescription is {state.status!r}"
        )


def draft(state: PrescriptionState, event: events.PrescriptionDrafted) -> PrescriptionState:
    _expect(state, {"new"}, event)
    return PrescriptionState(
        status="draft",
        prescription_id=event.prescription_id,
        patient_id=event.patient_id,
        drug=event.drug,
    )


def activate(state: PrescriptionState, event: events.PrescriptionActivated) -> PrescriptionState:
    _expect(state, {"draft"}, event)
    return replace(state, status="active", activated_by=event.activated_by)


def dispense(state: PrescriptionState, event: events.PrescriptionDispensed) -> PrescriptionState:
    _expect(state, {"active"}, event)
    return replace(state, status="dispensed", dispensed_by=event.dispensed_by)


def expire(state: PrescriptionState, event: events.PrescriptionExpired) -> PrescriptionState:
    _expect(state, {"dispensed"}, event)
    return replace(state, status="expired")


def build_registry() -> ReducerRegistry:
    """Return a registry wired up for the prescription domain."""
    registry = ReducerRegistry(initial_state=PrescriptionState)
    registry.register(events.PrescriptionDrafted.event_type, draft)
    registry.register(events.PrescriptionActivated.event_type, activate)
    registry.register(events.PrescriptionDispensed.event_type, dispense)
    registry.register(events.PrescriptionExpired.event_type, expire)
    return registry
