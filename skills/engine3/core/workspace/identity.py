"""Занятые ID и независимые создания без восстановления истории версий."""

from __future__ import annotations

from collections import defaultdict
from types import MappingProxyType
from typing import Iterable

from ..identifiers import valid_id
from ..models.common import Diagnostic
from ..models.common.builtins import ChangeKind
from ..models.workspace import IdentityDeclaration, IdIndex, ObjectNode


def identity_index(
    nodes: Iterable[ObjectNode],
    declarations: Iterable[IdentityDeclaration],
    diagnostics: list[Diagnostic],
) -> IdIndex:
    """Собрать общий индекс занятых ID по объектам и объявлениям.

    Один объект может встречаться в нескольких состояниях. Коллизией
    считается независимое создание с тем же ID, а не повторное упоминание.
    Ошибки добавляются в diagnostics; история версий не восстанавливается.
    """
    occurrences, records = defaultdict(list), defaultdict(list)

    for node in nodes:
        occurrences[node.identifier].append(node)

    for record in declarations:
        if not valid_id(record.identifier) or not valid_id(record.feature):
            diagnostics.append(Diagnostic('workspace.creation_id', 'Invalid object or feature ID', record.span))

        records[record.identifier].append(record)

    for identifier, claims in records.items():
        additions = [claim for claim in claims if claim.change == ChangeKind.ADDED]

        for other in additions[1:]:
            diagnostics.append(Diagnostic('workspace.id_collision', f'Independent creations share ID {identifier}',
                                          other.span, (additions[0].span,) if additions[0].span else ()))

    for identifier, found in occurrences.items():
        for node in found:
            if node.format == 'spec' and node.is_document and any(
                    claim.change == ChangeKind.ADDED and claim.feature != identifier for claim in records.get(identifier, ())):
                diagnostics.append(Diagnostic('workspace.identity_unproven', 'A spec ID belongs to its own feature', node.part.span))

        plain = [node for node in found if node.source is None]

        if len({id(node.origin or node.part) for node in plain}) > 1:
            diagnostics.append(Diagnostic('workspace.identity_unproven',
                f'Distinct unversioned objects share ID {identifier}', plain[1].part.span))

    return IdIndex(MappingProxyType({key: tuple(value) for key, value in occurrences.items()}),
                   MappingProxyType({key: tuple(value) for key, value in records.items()}),
                   frozenset(occurrences.keys() | records.keys()))
