"""Snapshots: creation policy, serialization, and replay-from-snapshot.

A :class:`Snapshot` stores a derived state together with the event version it
was computed at. Replaying from a snapshot is *purely an optimization*; it must
always produce the same state as replaying every event from zero.
"""

from __future__ import annotations

import dataclasses
import enum
import importlib
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Any, cast

from .errors import SnapshotError

if TYPE_CHECKING:
    from .reducer import ReducerRegistry
    from .stores.base import EventStore

_TAG = "__ledgerstate__"


@dataclass(frozen=True)
class Snapshot:
    """A derived state and the version it corresponds to."""

    aggregate_id: str
    version: int
    state: Any
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SnapshotPolicy:
    """Decide when to take a snapshot.

    ``every=100`` means "snapshot at versions 100, 200, 300, ...". Set
    ``every=None`` to disable snapshots entirely.
    """

    def __init__(self, every: int | None = 100) -> None:
        if every is not None and every <= 0:
            raise ValueError("every must be a positive integer or None")
        self.every = every

    def should_take(self, version: int) -> bool:
        """Return ``True`` if a snapshot should be taken at ``version``."""
        return self.every is not None and version > 0 and version % self.every == 0


def _qualified_name(cls: type[Any]) -> str:
    return f"{cls.__module__}:{cls.__qualname__}"


def _resolve_type(name: str) -> type[Any]:
    module_name, _, qualname = name.partition(":")
    try:
        obj: Any = importlib.import_module(module_name)
    except ImportError as exc:  # pragma: no cover - defensive
        raise SnapshotError(f"cannot import module {module_name!r}") from exc
    for part in qualname.split("."):
        try:
            obj = getattr(obj, part)
        except AttributeError as exc:
            raise SnapshotError(f"cannot resolve type {name!r}") from exc
    return cast("type[Any]", obj)


def state_to_payload(value: Any) -> Any:
    """Encode a state object into a JSON-safe, type-preserving payload."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, enum.Enum):
        return {
            _TAG: "enum",
            "type": _qualified_name(type(value)),
            "value": state_to_payload(value.value),
        }
    if isinstance(value, datetime):
        return {_TAG: "datetime", "value": value.isoformat()}
    if isinstance(value, date):
        return {_TAG: "date", "value": value.isoformat()}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            _TAG: "dataclass",
            "type": _qualified_name(type(value)),
            "fields": {
                field.name: state_to_payload(getattr(value, field.name))
                for field in dataclasses.fields(value)
            },
        }
    if isinstance(value, tuple):
        return {_TAG: "tuple", "items": [state_to_payload(item) for item in value]}
    if isinstance(value, (list, set, frozenset)):
        return [state_to_payload(item) for item in value]
    if isinstance(value, dict):
        return {
            _TAG: "dict",
            "items": [
                [state_to_payload(key), state_to_payload(item)] for key, item in value.items()
            ],
        }
    raise SnapshotError(f"cannot serialize snapshot value of type {type(value).__name__}")


def state_from_payload(payload: Any) -> Any:
    """Decode a payload produced by :func:`state_to_payload`."""
    if not isinstance(payload, dict) or _TAG not in payload:
        if isinstance(payload, list):
            return [state_from_payload(item) for item in payload]
        return payload

    kind = payload[_TAG]
    if kind == "enum":
        return _resolve_type(payload["type"])(state_from_payload(payload["value"]))
    if kind == "datetime":
        return datetime.fromisoformat(payload["value"])
    if kind == "date":
        return date.fromisoformat(payload["value"])
    if kind == "dataclass":
        cls = _resolve_type(payload["type"])
        fields = {name: state_from_payload(item) for name, item in payload["fields"].items()}
        try:
            return cls(**fields)
        except TypeError as exc:  # pragma: no cover - defensive
            raise SnapshotError(f"cannot rebuild {cls.__name__} from snapshot") from exc
    if kind == "tuple":
        return tuple(state_from_payload(item) for item in payload["items"])
    if kind == "dict":
        return {state_from_payload(key): state_from_payload(item) for key, item in payload["items"]}
    raise SnapshotError(f"unknown snapshot tag {kind!r}")


def replay_from_snapshot(
    store: EventStore,
    aggregate_id: str,
    registry: ReducerRegistry,
    initial_state: Any,
    *,
    upto: int | None = None,
) -> Any:
    """Rebuild state starting from the latest snapshot, if one is usable.

    Falls back to replaying from zero when there is no snapshot, or when
    ``upto`` points before the snapshot's version.
    """
    snapshot = store.load_snapshot(aggregate_id)
    if snapshot is not None and (upto is None or upto >= snapshot.version):
        state = snapshot.state
        start = snapshot.version
    else:
        state = initial_state
        start = 0

    for record in store.load(aggregate_id, after_version=start):
        if upto is not None and record.version > upto:
            break
        state = registry.apply(state, record.to_event())
    return state
