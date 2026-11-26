"""Результат синтаксического разбора."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, TypeVar

from ..common.diagnostics import Diagnostic


T = TypeVar("T")


@dataclass
class ParseResult(Generic[T]):
    """AST типа T при успехе; tree=None и диагностика при ошибке разбора.

    Готовность синтаксического дерева не означает соответствие схеме:
    строка вместо enum остаётся синтаксически корректным значением.
    """

    # Дерево нужного вида либо None при ошибке разбора.
    tree: T | None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.tree is not None and not self.diagnostics
