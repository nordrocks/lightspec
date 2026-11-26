"""Привязки, ожидающие ссылки и результат проверки документа."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..common.diagnostics import Diagnostic
from ..syntax.trees import DocumentSyntax, PartSyntax, PropertySyntax
from ..syntax.values import ReferenceSyntax
from .schemas import PartSchema, ReferenceType


@dataclass(frozen=True)
class PartBinding:
    """Привязка исходной части к выбранному объявлению без изменения AST."""

    # Исходная часть документа без копирования.
    part: PartSyntax[PropertySyntax]
    # Объявление, выбранное для этой части.
    schema: PartSchema


@dataclass(frozen=True)
class PendingReference:
    """Корректно оформленная ссылка для разрешения в Workspace.

    expected_type задаёт разрешённые типы цели; owner/property сохраняют
    место использования. Само наличие записи не подтверждает существование
    объекта или соответствие его фактического типа ограничению.
    """

    # Ссылка с проверенной формой и ID, но ещё без найденной цели.
    value: ReferenceSyntax
    # Ограничения типа цели из объявления свойства.
    expected_type: ReferenceType
    # Реальная часть, содержащая свойство, в том числе часть без ID.
    owner: PartSyntax[PropertySyntax]
    # Строка свойства, из которой получена ссылка.
    property: PropertySyntax


@dataclass
class ValidationResult:
    """Диагностика и найденные привязки/ссылки одного исходного документа.

    document остаётся тем же AST. При ошибках списки могут быть частичными;
    только ok=True подтверждает прохождение проверок этого этапа.
    """

    # Тот же AST, который был передан валидатору.
    document: DocumentSyntax
    # Найденные соответствия частей и объявлений.
    bindings: list[PartBinding] = field(default_factory=list)
    # Ссылки для последующего разрешения между документами.
    references: list[PendingReference] = field(default_factory=list)
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.diagnostics
