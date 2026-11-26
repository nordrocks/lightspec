"""Производный индекс ID с различением версий и независимых созданий."""

from __future__ import annotations

from ..models.common.builtins import ChangeKind

from collections import defaultdict
from types import MappingProxyType

from ..identifiers import valid_id
from ..models.common import Diagnostic
from ..models.workspace import IdIndex
from .content import own_signature


def identity_index(nodes, declarations, diagnostics: list[Diagnostic]) -> IdIndex:
    """Объединить появления объекта только при наличии свидетельств идентичности.

    Одинаковый Source обозначает одну версию. Разные Source связываются
    цепочкой previous в переданных объявлениях. Одного совпадения ID,
    заголовка или пути недостаточно для подтверждения независимых версий.
    """
    occurrences = defaultdict(list)
    records = defaultdict(list)
    for node in nodes:
        occurrences[node.identifier].append(node)
    seen = set()
    for declaration in declarations:
        if id(declaration) in seen:
            continue
        seen.add(id(declaration))
        if (not valid_id(declaration.identifier) or not valid_id(declaration.feature)
                or (declaration.previous is not None and not valid_id(declaration.previous))):
            diagnostics.append(Diagnostic("workspace.history_id", "Invalid ID in identity declaration", declaration.span))
            continue
        records[declaration.identifier].append(declaration)
    for identifier in sorted(occurrences.keys() | records.keys()):
        _Identity(identifier, occurrences.get(identifier, ()), records.get(identifier, ()), diagnostics).check()
    return IdIndex(MappingProxyType({key: tuple(value) for key, value in occurrences.items()}),
                   MappingProxyType({key: tuple(value) for key, value in records.items()}),
                   frozenset(occurrences.keys() | records.keys()))


class _Identity:
    """Проверка одной группы ID; не применяет изменения и не выбирает актуальную версию."""

    def __init__(self, identifier, nodes, records, diagnostics):
        self.identifier = identifier
        self.nodes = nodes
        self.records = records
        self.diagnostics = diagnostics

    def error(self, code, message, span, related=None):
        self.diagnostics.append(Diagnostic("workspace." + code, message, span,
                                           (related,) if related is not None else ()))

    def check(self):
        additions = [record for record in self.records if record.change == "ADDED"]
        if len(additions) > 1:
            for other in additions[1:]:
                self.error("id_collision", f"Independent creations share ID {self.identifier}",
                           other.span, additions[0].span)
            return
        versions = {}
        for record in self.records:
            if record.change not in {item.value for item in ChangeKind}:
                self.error("history_change", "Unknown identity declaration kind", record.span)
                continue
            if (record.change == "ADDED") != (record.previous is None):
                self.error("history_previous", "Only ADDED omits the previous version source", record.span)
                continue
            if record.change == "REMOVED":
                continue  # Удаление занимает ID, но не создаёт действующую версию.
            if record.feature in versions:
                self.error("duplicate_version", f"Repeated version {self.identifier}/{record.feature}",
                           record.span, versions[record.feature].span)
            else:
                versions[record.feature] = record

        # Находим корень происхождения, не угадывая его по порядку файлов.
        roots = {}
        for source in versions:
            pending = []
            current = source
            while current in versions and current not in roots:
                if current in pending:
                    self.error("history_cycle", f"Cyclic provenance for {self.identifier}", versions[current].span)
                    return
                pending.append(current)
                previous = versions[current].previous
                if previous is None:
                    break
                current = previous
            root = roots.get(current, current)
            for item in pending:
                roots[item] = root

        origins = {}
        version_nodes = {}
        for node in self.nodes:
            span = node.part.span
            # Без Source повторно использовать можно тот же узел AST, но нельзя
            # объявлять два разных объекта одной сущностью по сходству текста.
            origin = ("source", roots.get(node.source, node.source)) if node.source else ("node", id(node.origin or node.part))
            if origin not in origins:
                origins[origin] = node
            version_key = ("source", node.source) if node.source is not None else origin
            prior = version_nodes.get(version_key)
            if prior is not None and own_signature(prior) != own_signature(node):
                self.error("version_content", f"One source describes different contents of {self.identifier}",
                           span, prior.part.span)
            version_nodes[version_key] = node
        if len(origins) > 1:
            values = list(origins.values())
            self.error("identity_unproven", f"No provenance connects occurrences of {self.identifier}",
                       values[1].part.span, values[0].part.span)
        elif additions and self.nodes:
            # Если история говорит о создании A, появление с Source B должно
            # вести к A; иначе индекс не может считать эту связь подтверждённой.
            node = self.nodes[0]
            if node.source is None or roots.get(node.source, node.source) != additions[0].feature:
                self.error("identity_unproven", f"Creation does not explain source of {self.identifier}",
                           node.part.span, additions[0].span)
