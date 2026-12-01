"""The :class:`Event` base class and JSON (de)serialization helpers.

Subclasses are expected to be frozen dataclasses::

    @dataclass(frozen=True)
    class Activated(Event):
        event_type = "prescription.Activated"
        prescription_id: str

The ``event_type`` string is what gets persisted alongside the payload; the
registry below maps it back to the concrete class when replaying.
"""

from __future__ import annotations

import dataclasses
import enum
from datetime import date, datetime
from typing import Any, ClassVar
from uuid import UUID

from .errors import DuplicateEventType, UnknownEventType

_EVENT_REGISTRY: dict[str, type[Event]] = {}


def to_jsonable(value: Any) -> Any:
    """Best-effort conversion of a payload value into something JSON-ready."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: to_jsonable(getattr(value, field.name))
            for field in dataclasses.fields(value)
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    return value


class Event:
    """Base class for all domain events.

    Concrete events only need to declare ``event_type`` and their fields; the
    default :meth:`to_payload` / :meth:`from_payload` handle flat dataclasses.
    Override them when a field needs custom encoding (e.g. ``datetime``).
    """

    event_type: ClassVar[str] = ""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        event_type = cls.event_type or cls.__name__
        cls.event_type = event_type
        existing = _EVENT_REGISTRY.get(event_type)
        if existing is not None and existing is not cls:
            raise DuplicateEventType(
                f"event_type {event_type!r} is already registered to "
                f"{existing.__module__}.{existing.__qualname__}"
            )
        _EVENT_REGISTRY[event_type] = cls

    def to_payload(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of this event's fields."""
        if dataclasses.is_dataclass(self) and not isinstance(self, type):
            return {
                field.name: to_jsonable(getattr(self, field.name))
                for field in dataclasses.fields(self)
            }
        return {
            key: to_jsonable(value) for key, value in vars(self).items() if not key.startswith("_")
        }

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> Event:
        """Rebuild an event from its payload.

        The default implementation simply forwards the payload as keyword
        arguments, which is correct for flat dataclasses.
        """
        return cls(**payload)

    def to_dict(self) -> dict[str, Any]:
        """Return a fully-qualified dict, including the event type."""
        return {"event_type": self.event_type, "payload": self.to_payload()}

    def __repr__(self) -> str:
        fields = ", ".join(f"{key}={value!r}" for key, value in self.to_payload().items())
        return f"{type(self).__name__}({fields})"


def event_class(event_type: str) -> type[Event]:
    """Look up the event class registered for ``event_type``."""
    try:
        return _EVENT_REGISTRY[event_type]
    except KeyError:
        raise UnknownEventType(f"no event class registered for {event_type!r}") from None


def event_from_payload(event_type: str, payload: dict[str, Any]) -> Event:
    """Rebuild a concrete event from an event type and a JSON payload."""
    return event_class(event_type).from_payload(payload)


def registered_event_types() -> frozenset[str]:
    """Return every event type that currently has a class registered."""
    return frozenset(_EVENT_REGISTRY)
