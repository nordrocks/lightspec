"""Сборка проверенного Workspace из полных деревьев и свидетельств занятости ID."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from types import MappingProxyType
from typing import Iterable, Mapping

from ..formats import DocumentValidator
from ..identifiers import valid_id
from ..models.common import Diagnostic, Span
from ..models.common.builtins import ChangeKind, PREVIOUS_PROPERTY, SOURCE_PROPERTY
from ..models.formats import PartSchema, PendingReference
from ..models.syntax import PartSyntax, PropertySyntax, ReferenceSyntax, SymbolSyntax
from ..models.workspace import (
    DeltaInput, DocumentInput, IdentityDeclaration, NavigationLink, ObjectNode,
    ReferenceLabelUpdate, Relation, Workspace, WorkspaceDocument, WorkspaceResult,
    WorkspaceView,
)
from .content import part_id
from .declarations import delta_declarations
from .identity import identity_index
from .navigation import navigation_links


class WorkspaceBuilder:
    """Проверяет документы и связывает их в явно разделённых состояниях.

    На входе main и при необходимости полные материализованные views фич.
    Сырая delta не смешивается с main: её применение — следующий компонент.
    declarations описывают независимые создания и занятость ID;
    архивные записи не становятся действующими целями ссылок.
    """

    def __init__(self, validator: DocumentValidator) -> None:
        self.validator = validator

    def build(self, main: Iterable[DocumentInput], *,
              views: Mapping[str, Iterable[DocumentInput]] | None = None,
              declarations: Iterable[IdentityDeclaration] = (),
              deltas: Iterable[DeltaInput] = (),
              previous: Mapping[str, WorkspaceView] | None = None,
              changes: Mapping[str, Mapping[str, ChangeKind]] | None = None,
              current: Mapping[str, str] | None = None) -> WorkspaceResult:
        """Вернуть целиком проверенный Workspace, не меняя ни одного дерева.

        Пример: build(main_docs, views={feature_id: result_docs}). result_docs
        — уже вычисленное полное состояние; порядок входных файлов не выбирает
        версию объекта. Занятость ID проверяется общим индексом, применение
        delta и сравнение Previous здесь не выполняются.
        previous сохраняет рабочие узлы при перестроении проекции, changes
        передаёт отметки применения. current выбирает материалы операции.
        """
        return _Build(self.validator, current).run(main, views or {}, declarations,
            tuple(deltas), previous or {}, changes or {})


class _Build:
    """Состояние одного построения: диагностика до публикации общих индексов."""

    def __init__(self, validator: DocumentValidator, current: Mapping[str, str] | None) -> None:
        self.validator = validator
        self.current = current
        self.diagnostics: list[Diagnostic] = []

    def error(
        self,
        code: str,
        message: str,
        span: Span | None,
        related: Span | None = None,
    ) -> None:
        self.diagnostics.append(Diagnostic("workspace." + code, message, span,
                                           (related,) if related is not None else ()))

    def run(
        self,
        main: Iterable[DocumentInput],
        views: Mapping[str, Iterable[DocumentInput]],
        declarations: Iterable[IdentityDeclaration],
        deltas: tuple[DeltaInput, ...],
        previous: Mapping[str, WorkspaceView],
        changes: Mapping[str, Mapping[str, ChangeKind]],
    ) -> WorkspaceResult:
        """Построить каждое состояние отдельно, затем проверить общую занятость ID.

        Графы разных состояний не смешиваются. Любая накопленная ошибка
        отменяет публикацию всего Workspace, даже если часть состояний верна.
        """
        if "main" in views:
            self.error("view_name", "main is reserved for the explicit main argument", None)

        for name in views:
            if name != "main" and not valid_id(name):
                self.error("view_id", "A feature view is selected by its full feature ID", None)

        states = {"main": main, **{name: views[name] for name in sorted(views) if name != "main"}}
        built = {name: self.view(name, documents, previous.get(name), changes.get(name, {})) for name, documents in states.items()}
        nodes = [node for view in built.values() for node in view.objects.values()]
        records = [*declarations, *delta_declarations(deltas, self.diagnostics)]
        ids = identity_index(nodes, records, self.diagnostics)

        if self.diagnostics:
            return WorkspaceResult(None, self.diagnostics)

        return WorkspaceResult(Workspace(self.validator.catalog, MappingProxyType(built), ids, deltas))

    def view(
        self,
        name: str,
        entries: Iterable[DocumentInput],
        previous: WorkspaceView | None,
        changes: Mapping[str, ChangeKind],
    ) -> WorkspaceView:
        """Проверить документы одного состояния и собрать дерево объектов и граф.

        Сначала AST сопоставляется со схемами, затем создаются объекты
        и привязки собственных частей к владельцам. Удалённые узлы из previous
        возвращаются в рабочий индекс, но не в живую файловую проекцию.

        После восстановления дерева разрешаются ссылки и навигация.
        Входящие и исходящие индексы строятся из одного набора relations.
        Входные деревья не изменяются; изменяются только новые ObjectNode.
        """
        # Эти индексы относятся только к одному состоянию.
        documents: list[WorkspaceDocument] = []
        objects: dict[str, ObjectNode] = {}
        owners: dict[int, ObjectNode | None] = {}
        schemas: dict[int, PartSchema] = {}
        pending: list[PendingReference] = []
        navigation: list[NavigationLink] = []
        paths: dict[str, DocumentInput] = {}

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
            assert root.annotation is not None  # Валидатор проверил аннотацию корня.
            format_name = next(item.value.text for item in root.annotation.items
                               if item.name.text == "type" and isinstance(item.value, SymbolSyntax))
            document = WorkspaceDocument(entry.path, entry.tree, format_name, result, entry.origins)
            documents.append(document)
            bindings = {id(binding.part): binding.schema for binding in result.bindings}
            schemas.update(bindings)

            def visit(
                part: PartSyntax[PropertySyntax],
                parent: ObjectNode | None,
                headings: tuple[str, ...],
            ) -> None:
                schema = bindings[id(part)]
                headings = (*headings, part.title.text)
                identifier = part_id(part)

                if identifier is not None:
                    source = next((prop.value.items[0].target for prop in part.properties
                        if prop.name.text == SOURCE_PROPERTY and len(prop.value.items) == 1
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

        # REMOVED остаётся доступным материалам проверки и правилам,
        # хотя соответствующих файлов уже нет в живой проекции.
        if previous is not None:
            removed_documents: dict[int, WorkspaceDocument] = {}
            removed_schemas: dict[int, PartSchema] = {}
            for identifier, prior in previous.objects.items():
                change = changes.get(identifier, prior.change)

                if change != ChangeKind.REMOVED:
                    continue

                if identifier in objects:
                    self.error("removed_live", "A removed object occurs in the live projection", objects[identifier].part.span)
                    continue

                node = replace(prior, change=ChangeKind.REMOVED, children=())
                objects[identifier] = node
                key = id(node.document)
                if key not in removed_documents:
                    removed_documents[key] = node.document
                    removed_schemas.update((id(binding.part), binding.schema)
                                           for binding in node.document.validation.bindings)

                def retain(part: PartSyntax[PropertySyntax], root: bool = True) -> None:
                    if not root and part_id(part) is not None:
                        return

                    owners[id(part)] = node
                    schemas[id(part)] = removed_schemas[id(part)]

                    for child in part.children:
                        retain(child, False)

                retain(node.part)
            for document in removed_documents.values():
                pending.extend(reference for reference in document.validation.references
                    if (owner := owners.get(id(reference.owner))) is not None and owner.removed)

        # Дерево строится по ближайшему родителю с ID, а не по уровню Markdown.
        children: dict[str, list[ObjectNode]] = defaultdict(list)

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
        material_ids: set[str | None] = set(current.values()) if self.current is not None else {
            node.identifier for node in objects.values() if node.is_document and node.format in {"spec", "plan", "testrun"}}
        relations = []
        updates = []

        # До этого этапа ссылки хранили только ID и ожидаемый тип цели.
        # Теперь все объекты доступны, поэтому порядок файлов не влияет на поиск.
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
            assert source is not None  # У проверенного документа всегда есть корень с ID.

            if (self.current is not None and part_id(source.document.tree.parts[0]) in material_ids
                    and target.format in current
                    and reference.property.name.text not in {SOURCE_PROPERTY, PREVIOUS_PROPERTY}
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

        outgoing: dict[str, list[Relation]] = defaultdict(list)
        incoming: dict[str, list[Relation]] = defaultdict(list)

        for relation in relations:
            outgoing[relation.source.identifier].append(relation)
            incoming[relation.target.identifier].append(relation)

        return WorkspaceView(name, tuple(documents), MappingProxyType(objects), tuple(relations),
            MappingProxyType({key: tuple(value) for key, value in outgoing.items()}),
            MappingProxyType({key: tuple(value) for key, value in incoming.items()}),
            tuple(navigation), tuple(updates))
