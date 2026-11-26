"""Объектные версии и сборка полного дерева с независимыми границами ID."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import AbstractSet, Iterable, Mapping

from ..models.common import Diagnostic, Span
from ..models.common.builtins import ChangeKind, DELTA_OPERATION_PROPERTIES, SOURCE_PROPERTY
from ..models.delta import DeltaBatch, DeltaRecord, ObjectVersion
from ..models.formats import PartSchema, SchemaCatalog
from ..models.syntax import (
    DocumentSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, SymbolSyntax, ValueSyntax,
)
from ..models.workspace import DocumentInput, WorkspaceView
from ..workspace.content import own_part, part_id


def versions(view: WorkspaceView) -> dict[str, ObjectVersion]:
    """Выделить свои версии; Source потомка никогда не наследуется от родителя."""
    return {identifier: ObjectVersion(identifier, node.format, node.schema,
        deepcopy(own_part(node.part)), node.parent_id, node.document.path, node.source, index)
        for index, (identifier, node) in enumerate(view.live.items())}


def clean_part(part: PartSyntax[PropertySyntax]) -> PartSyntax[PropertySyntax]:
    """Новая main-проекция; служебные поля остаются в исходном DeltaRecord.part."""
    result = deepcopy(own_part(part))
    result.properties = [prop for prop in result.properties if prop.name.text not in DELTA_OPERATION_PROPERTIES]

    return result


def set_source(
    part: PartSyntax[PropertySyntax],
    feature: str,
    title: str,
    origin: PropertySyntax | None = None,
) -> PartSyntax[PropertySyntax]:
    """Заменить Source только собственной версии, не трогая потомков."""
    result = deepcopy(part)
    replacement = deepcopy(origin) if origin is not None else PropertySyntax(
        SymbolSyntax(SOURCE_PROPERTY), ValueSyntax([ReferenceSyntax(title, feature)]))
    reference = replacement.value.items[0]
    assert isinstance(reference, ReferenceSyntax)  # Source уже проверен компилятором delta.
    reference.label = title
    reference.target = feature

    for index, prop in enumerate(result.properties):
        if prop.name.text == SOURCE_PROPERTY:
            result.properties[index] = replacement
            break
    else:
        result.properties.insert(0, replacement)

    return result


def slots(
    parent: ObjectVersion,
    child: PartSyntax[PropertySyntax],
) -> list[tuple[PartSyntax[PropertySyntax], PartSchema, int]]:
    """Найти допустимые контейнеры внутри собственной версии родителя с ID.

    Неадресуемая группировка Tasks может находиться между Header и Task.
    Фиксированный заголовок выбирается до свободного, независимо от when.
    Несколько возможных контейнеров дают неоднозначность, не угадываются.
    """
    result: list[tuple[PartSyntax[PropertySyntax], PartSchema, int]] = []

    def visit(part: PartSyntax[PropertySyntax], schema: PartSchema) -> None:
        fixed = {item.title: item for item in schema.children if item.title is not None}
        free = next((item for item in schema.children if item.title is None), None)
        target = fixed.get(child.title.text, free)

        if target is not None and target.identifiable and target.level == child.level:
            result.append((part, target, schema.children.index(target)))

        for actual in part.children:
            declaration = fixed.get(actual.title.text, free)

            if declaration is not None and not declaration.identifiable:
                visit(actual, declaration)

    visit(parent.content, parent.schema)

    return result


def descendants(units: Mapping[str, ObjectVersion], identifier: str) -> set[str]:
    """Замыкание по Parent, включая корень, без зависимости от порядка соседей."""
    reached = {identifier}

    while True:
        updated = reached | {key for key, unit in units.items() if unit.parent_id in reached}

        if updated == reached:
            return reached

        reached = updated


def placement(unit: ObjectVersion) -> str:
    return unit.path if unit.parent_id is None else unit.parent_id


class DeltaApplySession:
    """Применяет один пакет delta к собственным версиям объектов.

    current — исходные версии, доступные только для чтения.
    result — отдельные версии будущего состояния.
    pending — добавления, тип которых ещё нужно вывести из Parent.
    visiting и walking обнаруживают циклы при разрешении родителей.
    paths кеширует вычисленные пути; diagnostics накапливает ошибки.

    Для каждого пакета создаётся новый сеанс. При ошибке промежуточный
    result не возвращается вызывающему коду.
    """

    def __init__(
        self,
        catalog: SchemaCatalog,
        current: Mapping[str, ObjectVersion],
        batch: DeltaBatch,
        occupied: AbstractSet[str],
        diagnostics: list[Diagnostic],
        *,
        source_title: str = "",
    ) -> None:
        self.catalog, self.current, self.batch = catalog, current, batch
        self.occupied, self.diagnostics = occupied, diagnostics
        self.source_title = source_title
        self.result: dict[str, ObjectVersion] = {}
        self.pending: dict[str, tuple[DeltaRecord, PartSyntax[PropertySyntax], int]] = {}
        self.visiting: set[str] = set()
        self.paths: dict[str, str | None] = {}
        self.walking: set[str] = set()

    def error(
        self,
        code: str,
        message: str,
        record: DeltaRecord,
        related: Span | None = None,
    ) -> None:
        self.diagnostics.append(Diagnostic("delta." + code, message, record.part.span,
                                           (related,) if related is not None else ()))

    def run(self) -> dict[str, ObjectVersion] | None:
        """Выполнить проверку, применение и проверку размещения по этапам.

        До копирования версий проверяются цели и Previous. Добавления
        разрешаются после всех записей, чтобы родитель мог стоять позже ребёнка.
        После переносов вычисляются пути и каскад удаления. Только полностью
        проверенный словарь версий возвращается для сборки документов.
        """
        self.validate_records()

        if self.diagnostics:
            return None

        self.apply_changes()
        self.resolve_added_parents()

        if self.diagnostics:
            return None

        self.resolve_paths()
        self.mark_removed_subtrees()
        self.validate_placements()

        return None if self.diagnostics else self.result

    def validate_records(self) -> None:
        """Проверить существование целей, занятость новых ID и связь Previous.

        Версии пока не меняются. MOVE обязан менять размещение, REMOVED
        обязан указывать текущего родителя удаляемого объекта.
        """
        for record in self.batch.records:
            old = self.current.get(record.identifier)

            if record.change == ChangeKind.ADDED:
                if old is not None or record.identifier in self.occupied:
                    self.error("occupied_id", f"ID {record.identifier} is already declared", record)
            elif old is None:
                self.error("missing_object", f"Object {record.identifier} is absent from current main", record)
            elif record.previous != old.source:
                self.error("previous", f"Previous does not match current Source: {record.identifier}", record, old.content.span)
            elif record.format is not None and (old.parent_id is not None or old.format != record.format):
                self.error("format", "A document record cannot change the object's format or kind", record)
            elif (record.format is None) != (old.parent_id is not None):
                self.error("object_kind", "Header/part kind disagrees with the existing object", record)
            elif record.change in {ChangeKind.MOVE, ChangeKind.REMOVED} and record.part.title.text != old.content.title.text:
                self.error("minimal_title", "A minimal record cannot rename the object", record)

            if record.change == ChangeKind.REMOVED and old is not None and record.parent_id != old.parent_id:
                self.error("removed_parent", "REMOVED must name the current Parent", record)

            if record.change == ChangeKind.MOVE and old is not None:
                unchanged = record.path == old.path if old.parent_id is None else record.parent_id == old.parent_id

                if unchanged:
                    self.error("move_placement", "MOVE must change placement; reordering is not supported", record)

    def apply_changes(self) -> None:
        """Скопировать исходные версии и наложить явные изменения.

        Для ADDED/MODIFIED берётся новое собственное содержимое. MOVE
        сохраняет содержимое, меняя размещение и уровни заголовков.
        REMOVED пока откладывается: его потомки определятся после переносов.
        """
        self.result = {key: replace(unit, content=deepcopy(unit.content), change=None) for key, unit in self.current.items()}
        self.next_order = max((unit.order for unit in self.current.values()), default=-1) + 1
        self.pending = {}

        for record in self.batch.records:
            if record.change == ChangeKind.REMOVED:
                continue

            old = self.result.get(record.identifier)
            if record.change in {ChangeKind.ADDED, ChangeKind.MODIFIED}:
                content = clean_part(record.part)
            else:
                assert old is not None  # Цель MOVE проверена до применения.
                content = deepcopy(old.content)
            source = next(prop for prop in record.part.properties if prop.name.text == SOURCE_PROPERTY)
            content = set_source(content, self.batch.feature, self.source_title or self.batch.feature, source)

            if record.change == ChangeKind.MOVE:
                offset = record.part.level - content.level

                def adjust(part: PartSyntax[PropertySyntax]) -> None:
                    part.level += offset

                    for child in part.children:
                        adjust(child)

                adjust(content)

            order = old.order if old is not None and old.parent_id == record.parent_id else self.next_order + record.order

            if record.format is not None:
                schema = self.catalog.schemas.get(record.format)

                if schema is None:
                    self.error("format", f"Unknown format {record.format}", record)
                    continue

                self.result[record.identifier] = ObjectVersion(record.identifier, record.format, schema.root,
                    content, None, record.path, self.batch.feature, order, change=record.change)
            elif old is not None:
                self.result[record.identifier] = replace(old, content=content, parent_id=record.parent_id,
                    source=self.batch.feature, order=order, change=record.change)
            else:
                self.pending[record.identifier] = (record, content, order)

    def resolve_added_parents(self) -> None:
        """Вывести формат и позицию новых частей через их родителей."""
        for identifier in self.pending:
            self._add(identifier)

    def _add(self, identifier: str | None) -> ObjectVersion | None:
        """Рекурсивно подготовить родителя нового объекта, затем сам объект.

        Множество visiting содержит текущую цепочку вызовов. Повтор ID
        в этой цепочке означает цикл Parent, а не зависимость от порядка записей.
        """
        if identifier in self.result:
            return self.result[identifier]

        if identifier not in self.pending:
            return None

        record, content, order = self.pending[identifier]

        if identifier in self.visiting:
            self.error("parent_cycle", "Cyclic Parent among added records", record)

            return None

        self.visiting.add(identifier)
        parent = self._add(record.parent_id)
        self.visiting.remove(identifier)
        candidates = slots(parent, content) if parent is not None else []

        if len(candidates) != 1:
            self.error("placement", "Parent does not select one identifiable schema position", record)

            return None

        assert parent is not None and identifier is not None
        unit = ObjectVersion(identifier, parent.format, candidates[0][1], content,
                             record.parent_id, parent.path, self.batch.feature, order, change=record.change)
        self.result[identifier] = unit

        return unit

    def resolve_paths(self) -> None:
        """Вычислить конечные пути и проверить размещение каждого файла delta."""
        for identifier, unit in list(self.result.items()):
            path = self._path_of(identifier)

            if path is not None:
                self.result[identifier] = replace(unit, path=path)

        for record in self.batch.records:
            if record.change == ChangeKind.REMOVED:
                expected: str | None = self.current[record.identifier].path
            else:
                expected = self.paths.get(record.identifier)

            if expected is not None and expected != record.path:
                self.error("path", f"Delta belongs at {expected}, not {record.path}", record)

    def _path_of(self, identifier: str) -> str | None:
        """Подняться по Parent до документа, кешируя путь и обнаруживая циклы."""
        if identifier in self.paths:
            return self.paths[identifier]

        unit = self.result[identifier]

        if identifier in self.walking:
            self.diagnostics.append(Diagnostic("delta.parent_cycle", "Cyclic Parent in the result", unit.content.span))

            return None

        self.walking.add(identifier)

        if unit.parent_id is None:
            path = unit.path
        elif unit.parent_id not in self.result:
            self.diagnostics.append(Diagnostic("delta.parent_missing", "Parent is absent from the result", unit.content.span))
            path = None
        else:
            path = self._path_of(unit.parent_id)

        self.walking.remove(identifier)
        self.paths[identifier] = path

        return path

    def mark_removed_subtrees(self) -> None:
        """Распространить REMOVED по итоговому дереву до устойчивого множества.

        Потомок, вынесенный наружу через MOVE, уже не принадлежит удаляемому
        поддереву. Явная правка оставшегося внутри объекта считается ошибкой.
        """
        removed = {record.identifier for record in self.batch.records if record.change == ChangeKind.REMOVED}

        while True:
            expanded = removed | {key for key, unit in self.result.items() if unit.parent_id in removed}

            if expanded == removed:
                break

            removed = expanded

        for record in self.batch.records:
            if record.identifier in removed and record.change != ChangeKind.REMOVED:
                self.error("removed_change", "An explicit change remains inside a removed subtree", record)

        for identifier in removed:
            self.result[identifier] = replace(self.result[identifier], change=ChangeKind.REMOVED)

    def validate_placements(self) -> None:
        """Проверить единственную позицию каждой живой части в схеме родителя."""
        for identifier, unit in list(self.result.items()):
            if unit.change == ChangeKind.REMOVED:
                continue

            if unit.parent_id is None:
                continue

            parent = self.result.get(unit.parent_id)
            candidates = slots(parent, unit.content) if parent is not None else []
            candidates = [candidate for candidate in candidates
                          if parent is not None and candidate[1].label == unit.schema.label
                          and parent.format == unit.format]

            if len(candidates) != 1:
                self.diagnostics.append(Diagnostic("delta.placement", f"No unique position for {identifier} under its Parent", unit.content.span))
            else:
                self.result[identifier] = replace(unit, schema=candidates[0][1])


def assemble(
    units: Mapping[str, ObjectVersion],
    originals: Iterable[DocumentInput] = (),
    origins: Mapping[str, PartSyntax[PropertySyntax]] | None = None,
) -> tuple[DocumentInput, ...]:
    """Собрать живые версии в отдельные полные деревья документов.

    Сначала копируется собственное содержимое без независимых потомков.
    Затем потомки вставляются в контейнеры по рангу объявления в схеме.
    Старые объекты сохраняют относительный порядок; прибывшие в группу
    помещаются после старых объектов этой группы.

    originals сохраняет оформление исходников: BOM и окончания строк.
    origins связывает узлы с исходным состоянием для проверки идентичности.
    Исходные версии и деревья не изменяются.
    """
    units = {key: unit for key, unit in units.items()
             if unit.change != ChangeKind.REMOVED}
    parts = {key: deepcopy(unit.content) for key, unit in units.items()}

    for identifier, unit in sorted(units.items(), key=lambda pair: pair[1].order):
        if unit.parent_id is None:
            continue

        parent = units[unit.parent_id]
        target_parent = replace(parent, content=parts[unit.parent_id])
        container, declaration, rank = next(candidate for candidate in slots(target_parent, unit.content)
            if candidate[1].label == unit.schema.label)
        fixed = {item.title: index for index, item in enumerate(_container_schema(parent, container, parts[unit.parent_id]).children)
                 if item.title is not None}
        declarations = _container_schema(parent, container, parts[unit.parent_id]).children
        free = next((index for index, item in enumerate(declarations) if item.title is None), None)
        # Вставляем перед первой группой с большим рангом объявления.
        index = next((index for index, child in enumerate(container.children)
                      if (child_rank := fixed.get(child.title.text, free)) is not None
                      and child_rank > rank), len(container.children))
        container.children.insert(index, parts[identifier])

    source_by_root = {part_id(document.tree.parts[0]): document.tree for document in originals}
    documents = []

    for identifier, unit in units.items():
        if unit.parent_id is not None:
            continue

        original = source_by_root.get(identifier)
        tree = DocumentSyntax(original.source if original else None, [parts[identifier]], original.span if original else None)
        documents.append(DocumentInput(unit.path, tree, origins or {}))

    return tuple(documents)


def _container_schema(
    parent: ObjectVersion,
    container: PartSyntax[PropertySyntax],
    root: PartSyntax[PropertySyntax],
) -> PartSchema:
    """Найти объявление уже найденного неадресуемого контейнера в собственной проекции."""
    def visit(part: PartSyntax[PropertySyntax], schema: PartSchema) -> PartSchema | None:
        if part is container:
            return schema

        fixed = {item.title: item for item in schema.children if item.title is not None}
        free = next((item for item in schema.children if item.title is None), None)

        for child in part.children:
            declaration = fixed.get(child.title.text, free)

            if declaration is not None and not declaration.identifiable:
                found = visit(child, declaration)

                if found is not None:
                    return found

        return None

    found = visit(root, parent.schema)
    assert found is not None  # Контейнер уже найден через slots для этого родителя.

    return found
