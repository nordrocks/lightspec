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

    # Метка части из схемы; определяет её роль при создании.
    label: str
    # Свободный заголовок; фиксированный заголовок берётся из схемы.
    title: str | None = None
    # Входные значения свойств; порядок строк задаёт схема.
    properties: dict[str, ValueSyntax] = field(default_factory=dict)
    # Собственный Markdown без структурных заголовков детей.
    body: str = ""
    # Явно запрошенные дочерние части, выбранные по их меткам.
    children: list[PartInput] = field(default_factory=list)


@dataclass
class CreationResult:
    """Готовый проверенный AST и новые ID либо document=None, ids=().

    Возврат ID не записывает и не резервирует их во внешнем хранилище.
    """

    # Созданный и проверенный AST либо None при ошибках.
    document: DocumentSyntax | None
    # Только новые ID этого создания, без внешнего резервирования.
    ids: tuple[str, ...] = ()
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.document is not None and not self.diagnostics
