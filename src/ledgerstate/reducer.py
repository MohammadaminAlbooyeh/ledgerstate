"""Reducer registration and dispatch.

A reducer is a pure function ``(state, event) -> new_state``. It doubles as the
transition table: if the event is not legal for the current state, the reducer
raises :class:`~ledgerstate.errors.InvalidTransition` and the ledger refuses to
append anything.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from .errors import DuplicateEventType, UnknownEventType
from .event import Event

State = Any
Reducer = Callable[[Any, Event], Any]
InitialState = Callable[[], Any]


class ReducerRegistry:
    """An isolated transition table.

    Creating a registry per bounded context (or per test) keeps event types and
    initial-state factories from leaking into each other.
    """

    def __init__(self, initial_state: InitialState | None = None) -> None:
        self._handlers: dict[str, Reducer] = {}
        self._initial_state: InitialState = initial_state or (lambda: None)

    def set_initial_state(self, factory: InitialState) -> None:
        """Set the callable used to create a fresh aggregate state."""
        self._initial_state = factory

    def initial_state(self) -> Any:
        """Return a brand-new initial state for an aggregate."""
        return self._initial_state()

    def register(self, event_type: str, handler: Reducer, *, replace: bool = False) -> Reducer:
        """Register ``handler`` for ``event_type``."""
        if event_type in self._handlers and not replace:
            raise DuplicateEventType(f"a reducer is already registered for {event_type!r}")
        self._handlers[event_type] = handler
        return handler

    def handler_for(self, event_type: str) -> Reducer:
        """Return the reducer registered for ``event_type``."""
        try:
            return self._handlers[event_type]
        except KeyError:
            raise UnknownEventType(f"no reducer registered for {event_type!r}") from None

    def apply(self, state: Any, event: Event) -> Any:
        """Dispatch ``event`` against ``state``, returning the new state."""
        return self.handler_for(event.event_type)(state, event)

    @property
    def event_types(self) -> frozenset[str]:
        """Every event type this registry knows how to handle."""
        return frozenset(self._handlers)

    def __iter__(self) -> Iterator[str]:
        return iter(self._handlers)

    def __len__(self) -> int:
        return len(self._handlers)

    def __contains__(self, event_type: object) -> bool:
        return event_type in self._handlers


default_registry = ReducerRegistry()
"""Process-wide registry used by the :func:`reducer` decorator."""


def reducer(
    event_type: str, *, registry: ReducerRegistry | None = None
) -> Callable[[Reducer], Reducer]:
    """Decorator that registers a function as the reducer for ``event_type``.

    >>> @reducer("order.Created")
    ... def created(state, event):
    ...     return OrderState(status="created")
    """

    def decorator(fn: Reducer) -> Reducer:
        (registry or default_registry).register(event_type, fn)
        return fn

    return decorator
