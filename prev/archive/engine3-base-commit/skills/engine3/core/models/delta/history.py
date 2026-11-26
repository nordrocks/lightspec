"""Входы и результаты существующей проверки истории."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from ..common.diagnostics import Diagnostic
from ..workspace.inputs import DocumentInput
from .state import ObjectVersion


@dataclass(frozen=True)
class FeatureHistory:
    """Spec завершённой фичи и её архивные delta; порядок фич задаёт Based-on.

    Набор завершённых материалов выбирает вызывающая операция. Разрешение
    перехода в CLOSED относится к машине состояний, не к этому контейнеру.
    """

    spec: DocumentInput
    deltas: tuple[DocumentInput, ...] = ()


@dataclass
class HistoryResult:
    """Ожидаемые версии, удалённые ID и последние фичи либо диагностика конфликта.

    expected не обещает восстановить точный порядок независимых вставок.
    heads пригоден для заполнения Based-on новой фичи, включая quick без delta.
    """

    expected: Mapping[str, ObjectVersion] | None
    removed: Mapping[str, ObjectVersion] = field(default_factory=dict)
    heads: tuple[str, ...] = ()
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.expected is not None and not self.diagnostics
