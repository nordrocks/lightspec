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

    part: PartSyntax[PropertySyntax]
    schema: PartSchema


@dataclass(frozen=True)
class PendingReference:
    """Корректно оформленная ссылка для разрешения в Workspace.

    expected_type задаёт разрешённые типы цели; owner/property сохраняют
    место использования. Само наличие записи не подтверждает существование
    объекта или соответствие его фактического типа ограничению.
    """

    value: ReferenceSyntax
    expected_type: ReferenceType
    owner: PartSyntax[PropertySyntax]
    property: PropertySyntax


@dataclass
class ValidationResult:
    """Диагностика и найденные привязки/ссылки одного исходного документа.

    document остаётся тем же AST. При ошибках списки могут быть частичными;
    только ok=True подтверждает прохождение проверок этого этапа.
    """

    document: DocumentSyntax
    bindings: list[PartBinding] = field(default_factory=list)
    references: list[PendingReference] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.diagnostics
