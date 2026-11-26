"""Единственный источник встроенных перечислений движка."""
from enum import Enum


class ChangeKind(str, Enum):
    ADDED = "ADDED"
    MODIFIED = "MODIFIED"
    MOVE = "MOVE"
    REMOVED = "REMOVED"


class Route(str, Enum):
    FULL = "full"
    QUICK = "quick"


class Stage(str, Enum):
    DRAFT = "DRAFT"
    SPEC_APPROVED = "SPEC_APPROVED"
    PLAN_APPROVED = "PLAN_APPROVED"
    IMPLEMENTED = "IMPLEMENTED"
    CLOSED = "CLOSED"


ENGINE_TYPES = {"change": ChangeKind, "stage": Stage, "route": Route}
