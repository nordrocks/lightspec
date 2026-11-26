"""Маршруты, стадии и события процесса."""

from __future__ import annotations

from enum import Enum

from ..common.builtins import Route, Stage


class Event(str, Enum):
    APPROVE_SPEC = "approve-spec"
    APPROVE_PLAN = "approve-plan"
    COMPLETE = "complete"
    CLOSE = "close"
    REVISE_SPEC = "revise-spec"
    REVISE_PLAN = "revise-plan"
    REVISE_IMPLEMENTATION = "revise-implementation"
    EXPAND = "expand"
