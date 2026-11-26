"""Адресованные ID и независимые создания из delta; операции не исполняются."""

from __future__ import annotations

from typing import Iterable

from ..identifiers import valid_id
from ..models.common import Diagnostic
from ..models.common.builtins import CHANGE_PROPERTY, ChangeKind
from ..models.syntax import PartSyntax, PropertySyntax, SymbolSyntax
from ..models.workspace import DeltaInput, IdentityDeclaration
from .content import part_id


def delta_declarations(
    deltas: Iterable[DeltaInput],
    diagnostics: list[Diagnostic],
) -> list[IdentityDeclaration]:
    """Извлечь свидетельства идентичности без применения операций.

    Диагностика добавляется в переданный список. Исходные документы
    не меняются; результат учитывает занятость ID независимо от того,
    существует ли объект сейчас в живом main.
    """
    records, paths = [], set()

    for entry in deltas:
        key = entry.feature, entry.document.path

        if key in paths:
            diagnostics.append(Diagnostic('workspace.duplicate_declarations', 'A delta input was supplied twice', entry.document.tree.span))
            continue

        paths.add(key)

        def visit(part: PartSyntax[PropertySyntax]) -> None:
            changes = [atom.text for prop in part.properties if prop.name.text == CHANGE_PROPERTY
                       for atom in prop.value.items if isinstance(atom, SymbolSyntax)]

            if len(changes) == 1 and changes[0] in {item.value for item in ChangeKind}:
                identifier = part_id(part)

                if not valid_id(entry.feature) or identifier is None or not valid_id(identifier):
                    diagnostics.append(Diagnostic('workspace.creation_id', 'A creation requires valid object and feature IDs', part.span))
                else:
                    records.append(IdentityDeclaration(identifier, ChangeKind(changes[0]), entry.feature,
                                                      path=entry.document.path, span=part.span))

            for child in part.children:
                visit(child)

        for root in entry.document.tree.parts:
            visit(root)

    return records
