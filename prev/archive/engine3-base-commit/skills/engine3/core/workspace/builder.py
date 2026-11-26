"""Сборка проверенного Workspace из полных деревьев и свидетельств истории."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from types import MappingProxyType
from typing import Iterable, Mapping

from ..formats import DocumentValidator
from ..identifiers import valid_id
from ..models.common import Diagnostic
from ..models.common.builtins import ChangeKind
from ..models.syntax import ReferenceSyntax
from ..models.workspace import (
    DocumentInput, HistoryInput, IdentityDeclaration, ObjectNode, ReferenceLabelUpdate,
    Relation, Workspace, WorkspaceDocument, WorkspaceResult, WorkspaceView,
)
from .content import part_id
from .identity import identity_index
from .history import history_declarations
from .navigation import navigation_links


class WorkspaceBuilder:
    """Проверяет документы и связывает их в явно разделённых состояниях.

    На входе main и при необходимости полные материализованные views фич.
    Сырая delta не смешивается с main: её применение — следующий компонент.
    declarations описывают происхождение и занятость исторических ID;
    архивные записи не становятся действующими целями ссылок.
    """

    def __init__(self, validator: DocumentValidator):
        self.validator = validator

    def build(self, main: Iterable[DocumentInput], *,
              views: Mapping[str, Iterable[DocumentInput]] | None = None,
              declarations: Iterable[IdentityDeclaration] = (),
              history: Iterable[HistoryInput] = (),
              previous: Mapping[str, WorkspaceView] | None = None,
              changes: Mapping[str, Mapping[str, ChangeKind]] | None = None,
              current: Mapping[str, str] | None = None) -> WorkspaceResult:
        """Вернуть целиком проверенный Workspace, не меняя ни одного дерева.

        Пример: build(main_docs, views={feature_id: result_docs}). result_docs
        — уже вычисленное полное состояние; порядок входных файлов не выбирает
        версию объекта. Без свидетельств разные Source не объединяются молча.
        previous сохраняет рабочие узлы при перестроении проекции, changes
        передаёт отметки применения. current выбирает материалы операции.
        """
        return _Build(self.validator, current).run(main, views or {}, declarations,
            tuple(history), previous or {}, changes or {})


class _Build:
    """Состояние одного построения: диагностика до публикации общих индексов."""

    def __init__(self, validator, current):
        self.validator = validator
        self.current = current
        self.diagnostics = []

    def error(self, code, message, span, related=None):
        self.diagnostics.append(Diagnostic("workspace." + code, message, span,
                                           (related,) if related is not None else ()))

    def run(self, main, views, declarations, history, previous, changes):
        if "main" in views:
            self.error("view_name", "main is reserved for the explicit main argument", None)
        for name in views:
            if name != "main" and not valid_id(name):
                self.error("view_id", "A feature view is selected by its full feature ID", None)
        states = {"main": main, **{name: views[name] for name in sorted(views) if name != "main"}}
        built = {name: self.view(name, documents, previous.get(name), changes.get(name, {})) for name, documents in states.items()}
        nodes = [node for view in built.values() for node in view.objects.values()]
        records = [*declarations, *history_declarations(history, self.diagnostics)]
        ids = identity_index(nodes, records, self.diagnostics)
        if self.diagnostics:
            return WorkspaceResult(None, self.diagnostics)
        return WorkspaceResult(Workspace(self.validator.catalog, MappingProxyType(built), ids, history))

    def view(self, name, entries, previous, changes):
        documents = []
        objects = {}
        owners = {}
        schemas = {}
        pending = []
        navigation = []
        paths = {}
        for entry in sorted(entries, key=lambda entry: entry.path):
            if entry.path in paths:
                self.error("duplicate_path", f"Repeated document path {entry.path} in {name}",
                           entry.tree.span, paths[entry.path].tree.span)
                continue
            paths[entry.path] = entry
            result = self.validator.validate(entry.tree)
            self.diagnostics.extend(result.diagnostics)
            if not result.ok:
                continue
            root = entry.tree.parts[0]
            format_name = next(item.value.text for item in root.annotation.items if item.name.text == "type")
            document = WorkspaceDocument(entry.path, entry.tree, format_name, result, entry.origins)
            documents.append(document)
            bindings = {id(binding.part): binding.schema for binding in result.bindings}
            schemas.update(bindings)

            def visit(part, parent, headings):
                schema = bindings[id(part)]
                headings = (*headings, part.title.text)
                identifier = part_id(part)
                if identifier is not None:
                    source = next((prop.value.items[0].target for prop in part.properties
                        if prop.name.text == "Source" and len(prop.value.items) == 1
                        and isinstance(prop.value.items[0], ReferenceSyntax)), None)
                    prior = previous.objects.get(identifier) if previous else None
                    change = changes.get(identifier, prior.change if prior else None)
                    node = ObjectNode(identifier, document, part, schema,
                        parent.identifier if parent else None, headings, source,
                        entry.origins.get(identifier, part), change)
                    if identifier in objects:
                        self.error("duplicate_id", f"ID {identifier} appears twice in {name}",
                                   part.span, objects[identifier].part.span)
                    else:
                        objects[identifier] = node
                    parent = node
                owners[id(part)] = parent
                navigation.extend(navigation_links(part))
                for child in part.children:
                    visit(child, parent, headings)

            visit(root, None, ())
            pending.extend(result.references)

        if previous is not None:
            for identifier, prior in previous.objects.items():
                change = changes.get(identifier, prior.change)
                if change != ChangeKind.REMOVED:
                    continue
                if identifier in objects:
                    self.error("removed_live", "A removed object occurs in the live projection", objects[identifier].part.span)
                    continue
                node = replace(prior, change=ChangeKind.REMOVED, children=())
                objects[identifier] = node
                bindings = {id(binding.part): binding.schema for binding in node.document.validation.bindings}
                def retain(part, root=True):
                    if not root and part_id(part) is not None:
                        return
                    owners[id(part)] = node
                    schemas[id(part)] = bindings[id(part)]
                    for child in part.children:
                        retain(child, False)
                retain(node.part)
                pending.extend(reference for reference in node.document.validation.references
                    if owners.get(id(reference.owner)) is node)

        children = defaultdict(list)
        for node in objects.values():
            if node.parent_id is not None:
                if node.parent_id not in objects:
                    self.error("parent_missing", f"Working parent {node.parent_id} is absent", node.part.span)
                children[node.parent_id].append(node)
        for node in objects.values():
            ordered = children[node.identifier]
            if previous is not None and node.identifier in previous.objects:
                old = previous.objects[node.identifier].children
                # Вернуть удалённого соседа перед его следующим сохранившимся соседом.
                ordered = [child for child in ordered if not child.removed]
                for index in range(len(old) - 1, -1, -1):
                    prior = old[index]
                    child = objects.get(prior.identifier)
                    if child is None or not child.removed or child.parent_id != node.identifier:
                        continue
                    following = {item.identifier for item in old[index + 1:]}
                    position = next((i for i, item in enumerate(ordered) if item.identifier in following), len(ordered))
                    ordered.insert(position, child)
            node.children = tuple(ordered)

        current = self.current or {}
        material_ids = set(current.values()) if self.current is not None else {
            node.identifier for node in objects.values() if node.is_document and node.format in {"spec", "plan", "testrun"}}
        relations = []
        updates = []
        for reference in pending:
            target = objects.get(reference.value.target)
            if target is None:
                self.error("reference_missing", f"Target {reference.value.target} is absent from {name}",
                           reference.value.target_span or reference.value.span)
                continue
            if not any(target.format == allowed.format and (
                    target.is_document if allowed.part is None else target.schema.label == allowed.part)
                    for allowed in reference.expected_type.targets):
                self.error("reference_type", f"Target {target.identifier} has an unexpected type",
                           reference.value.span or reference.property.span, target.part.span)
                continue
            source = owners[id(reference.owner)]
            if (self.current is not None and part_id(source.document.tree.parts[0]) in material_ids
                    and target.format in current
                    and reference.property.name.text not in {"Source", "Previous", "Based-on"}
                    and part_id(target.document.tree.parts[0]) != current[target.format]):
                self.error("reference_context", f"Target {target.identifier} is outside the current {target.format} material",
                           reference.value.span, target.part.span)
                continue
            if (not source.removed and part_id(source.document.tree.parts[0]) not in material_ids and target.removed):
                self.error("reference_missing", f"Live knowledge references removed object {target.identifier}", reference.value.span)
                continue
            relation = Relation(source, target, reference.owner,
                                schemas[id(reference.owner)], reference.property, reference.value)
            relations.append(relation)
            if not target.removed and not source.removed and reference.value.label != target.title:
                updates.append(ReferenceLabelUpdate(relation, target.title))

        for link in navigation:
            target = objects.get(link.target_id)
            if not valid_id(link.target_id):
                self.error("navigation_id", f"Invalid navigation ID {link.target_id}", link.span)
            elif target is None or target.removed:
                self.error("navigation_missing", f"Navigation document {link.target_id} is absent from {name}", link.span)
            elif not target.is_document:
                self.error("navigation_type", "A doc link must target a document, not a part", link.span, target.part.span)
        outgoing = defaultdict(list)
        incoming = defaultdict(list)
        for relation in relations:
            outgoing[relation.source.identifier].append(relation)
            incoming[relation.target.identifier].append(relation)
        return WorkspaceView(name, tuple(documents), MappingProxyType(objects), tuple(relations),
            MappingProxyType({key: tuple(value) for key, value in outgoing.items()}),
            MappingProxyType({key: tuple(value) for key, value in incoming.items()}),
            tuple(navigation), tuple(updates))
