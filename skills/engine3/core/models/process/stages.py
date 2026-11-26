"""Маршруты, стадии и события процесса."""

from __future__ import annotations

from ..common.builtins import EngineStringEnum, Route, Stage


class Event(EngineStringEnum):
    """События продвижения, возврата и расширения маршрута фичи."""

    APPROVE_SPEC = "approve-spec"
    APPROVE_PLAN = "approve-plan"
    COMPLETE = "complete"
    CLOSE = "close"
    REVISE_SPEC = "revise-spec"
    REVISE_PLAN = "revise-plan"
    REVISE_IMPLEMENTATION = "revise-implementation"
    EXPAND = "expand"


# Явный публичный набор имён для импорта и статической проверки типов.
__all__ = [
    'Route',
    'Stage',
    'Event',
]
