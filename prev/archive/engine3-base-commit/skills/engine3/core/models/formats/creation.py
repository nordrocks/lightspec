"""Входы и результаты создания документов по схеме."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..common.diagnostics import Diagnostic
from ..syntax.trees import DocumentSyntax
from ..syntax.values import ValueSyntax


@dataclass
class PartInput:
    """Данные создания части по метке объявления, без готового ID.

    Свободный title, обязательные properties/body и данные обязательных
    children передаёт вызывающая сторона. Необязательные узлы включаются
    только явно. Порядок входных данных свободный: его задаст схема.

    Пример: PartInput("Notes", body="Описание.") для фиксированного раздела
    Notes. Его заголовок возьмётся из схемы; пустое обязательное тело
    фабрика не подставит.
    """

    label: str
    title: str | None = None
    properties: dict[str, ValueSyntax] = field(default_factory=dict)
    body: str = ""
    children: list[PartInput] = field(default_factory=list)


@dataclass
class CreationResult:
    """Готовый проверенный AST и новые ID либо document=None, ids=().

    Возврат ID не записывает и не резервирует их во внешнем хранилище.
    """

    document: DocumentSyntax | None
    ids: tuple[str, ...] = ()
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.document is not None and not self.diagnostics
