"""Входы прикладных запросов создания изменений."""

from __future__ import annotations

from dataclasses import dataclass

from ...core.models.formats.creation import PartInput


@dataclass(frozen=True)
class ChangeInput:
    change: str
    path: str
    format: str | None = None
    label: str = "Header"
    data: PartInput | None = None
    identifier: str | None = None
    parent: str | None = None
