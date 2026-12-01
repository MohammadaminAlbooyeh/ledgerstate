"""Events for the prescription lifecycle example.

Lifecycle: new -> draft -> active -> dispensed -> expired.
"""

from __future__ import annotations

from dataclasses import dataclass

from ledgerstate import Event


@dataclass(frozen=True)
class PrescriptionDrafted(Event):
    event_type = "prescription.Drafted"

    prescription_id: str
    patient_id: str
    drug: str


@dataclass(frozen=True)
class PrescriptionActivated(Event):
    event_type = "prescription.Activated"

    prescription_id: str
    activated_by: str


@dataclass(frozen=True)
class PrescriptionDispensed(Event):
    event_type = "prescription.Dispensed"

    prescription_id: str
    dispensed_by: str


@dataclass(frozen=True)
class PrescriptionExpired(Event):
    event_type = "prescription.Expired"

    prescription_id: str
