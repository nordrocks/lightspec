"""Физическое размещение материалов workspace."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkspaceLayout:
    """Физическое размещение; logical path delta/main не содержит этих префиксов."""

    main: str = "specs/main"
    active: str = "specs/new"
    archive: str = "specs/archive"
    spec: str = "spec.md"
    plan: str = "plan.md"
    testrun: str = "testrun.md"
    delta: str = "delta"
