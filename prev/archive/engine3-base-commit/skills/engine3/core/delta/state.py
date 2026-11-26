"""Объектные версии и сборка полного дерева с независимыми границами ID."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

from ..models.common import Diagnostic
from ..models.common.builtins import ChangeKind
from ..models.delta import ObjectVersion
from ..models.syntax import (
    DocumentSyntax, PropertySyntax, ReferenceSyntax, SymbolSyntax, ValueSyntax,
)
from ..models.workspace import DocumentInput
from ..workspace.content import own_part, part_data, part_id
from .compiler import SERVICE


def versions(view):
    """Выделить свои версии; Source потомка никогда не наследуется от родителя."""
    return {identifier: ObjectVersion(identifier, node.format, node.schema,
        deepcopy(own_part(node.part)), node.parent_id, node.document.path, node.source, index)
        for index, (identifier, node) in enumerate(view.live.items())}


def clean_part(part):
    """Новая main-проекция; служебные поля остаются в исходном DeltaRecord.part."""
    result = deepcopy(own_part(part))
    result.properties = [prop for prop in result.properties if prop.name.text not in SERVICE]
    return result


def set_source(part, feature, title, origin=None):
    """Заменить Source только собственной версии, не трогая потомков."""
    result = deepcopy(part)
    replacement = deepcopy(origin) if origin is not None else PropertySyntax(
        SymbolSyntax("Source"), ValueSyntax([ReferenceSyntax(title, feature)]))
    replacement.value.items[0].label = title
    replacement.value.items[0].target = feature
    for index, prop in enumerate(result.properties):
        if prop.name.text == "Source":
            result.properties[index] = replacement
            break
    else:
        result.properties.insert(0, replacement)
    return result


def slots(parent, child):
    """Найти допустимые контейнеры внутри собственной версии родителя с ID.

    Неадресуемая группировка Tasks может находиться между Header и Task.
    Фиксированный заголовок выбирается до свободного, независимо от when.
    Несколько возможных контейнеров дают неоднозначность, не угадываются.
    """
    result = []

    def visit(part, schema):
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


def descendants(units, identifier):
    """Замыкание по Parent, включая корень, без зависимости от порядка соседей."""
    reached = {identifier}
    while True:
        updated = reached | {key for key, unit in units.items() if unit.parent_id in reached}
        if updated == reached:
            return reached
        reached = updated


def placement(unit):
    return unit.path if unit.parent_id is None else unit.parent_id


def apply_versions(catalog, current, base, batch, occupied, diagnostics, *, source_title=""):
    """Проверить версии/размещение, применить операции к отдельному набору данных.

    Проверки удаления используют обе исходные стороны до собственных MOVE.
    Сам каскад вычисляется после новых Parent, поэтому явный перенос спасает
    потомка. Возвращаются все версии с отметками операций, включая каскад REMOVED.
    """
    def error(code, message, record, related=None):
        diagnostics.append(Diagnostic("delta." + code, message, record.part.span,
                                       (related,) if related is not None else ()))

    records = {record.identifier: record for record in batch.records}
    for record in batch.records:
        old = current.get(record.identifier)
        initial = base.get(record.identifier)
        if record.change == "ADDED":
            if old is not None or record.identifier in occupied:
                error("occupied_id", f"ID {record.identifier} is already declared", record)
        elif old is None or initial is None:
            error("missing_object", f"Object {record.identifier} is absent from the base or current main", record)
        elif record.previous != initial.source or record.previous != old.source:
            error("previous", f"Previous does not match the object's base/current Source: {record.identifier}", record, old.content.span)
        elif (initial.format != old.format or initial.schema.label != old.schema.label
              or placement(initial) != placement(old) or part_data(initial.content) != part_data(old.content)):
            error("version_content", "The same Source has inconsistent base/current contents", record, old.content.span)
        elif record.format is not None and (old.parent_id is not None or old.format != record.format):
            error("format", "A document record cannot change the object's format or kind", record)
        elif (record.format is None) != (old.parent_id is not None):
            error("object_kind", "Header/part kind disagrees with the existing object", record)
        elif record.change in {"MOVE", "REMOVED"} and record.part.title.text != old.content.title.text:
            error("minimal_title", "A minimal record cannot rename the object", record)
        if record.change == "REMOVED" and old is not None and initial is not None:
            if record.parent_id != old.parent_id or record.parent_id != initial.parent_id:
                error("removed_parent", "REMOVED must name the original Parent", record)
            before = {key: (base[key].source, placement(base[key]), part_data(base[key].content))
                      for key in descendants(base, record.identifier)}
            now = {key: (current[key].source, placement(current[key]), part_data(current[key].content))
                   for key in descendants(current, record.identifier)}
            if before != now:
                error("subtree_conflict", "The removed subtree changed since the supplied base", record)
        if record.change == "MOVE" and old is not None:
            unchanged = record.path == old.path if old.parent_id is None else record.parent_id == old.parent_id
            if unchanged:
                error("move_placement", "MOVE must change placement; reordering is not supported", record)
    if diagnostics:
        return None

    result = {key: replace(unit, content=deepcopy(unit.content), change=None) for key, unit in current.items()}
    next_order = max((unit.order for unit in current.values()), default=-1) + 1
    pending = {}
    for record in batch.records:
        if record.change == "REMOVED":
            continue
        old = result.get(record.identifier)
        content = clean_part(record.part) if record.change in {"ADDED", "MODIFIED"} else deepcopy(old.content)
        source = next(prop for prop in record.part.properties if prop.name.text == "Source")
        content = set_source(content, batch.feature, source_title or batch.feature, source)
        if record.change == "MOVE":
            offset = record.part.level - content.level

            def adjust(part):
                part.level += offset
                for child in part.children:
                    adjust(child)

            adjust(content)
        order = old.order if old is not None and old.parent_id == record.parent_id else next_order + record.order
        if record.format is not None:
            schema = catalog.schemas.get(record.format)
            if schema is None:
                error("format", f"Unknown format {record.format}", record)
                continue
            result[record.identifier] = ObjectVersion(record.identifier, record.format, schema.root,
                content, None, record.path, batch.feature, order, change=record.change)
        elif old is not None:
            result[record.identifier] = replace(old, content=content, parent_id=record.parent_id,
                source=batch.feature, order=order, change=record.change)
        else:
            pending[record.identifier] = (record, content, order)

    visiting = set()

    def add(identifier):
        if identifier in result:
            return result[identifier]
        if identifier not in pending:
            return None
        record, content, order = pending[identifier]
        if identifier in visiting:
            error("parent_cycle", "Cyclic Parent among added records", record)
            return None
        visiting.add(identifier)
        parent = add(record.parent_id)
        visiting.remove(identifier)
        candidates = slots(parent, content) if parent is not None else []
        if len(candidates) != 1:
            error("placement", "Parent does not select one identifiable schema position", record)
            return None
        unit = ObjectVersion(identifier, parent.format, candidates[0][1], content,
                             record.parent_id, parent.path, batch.feature, order, change=record.change)
        result[identifier] = unit
        return unit

    for identifier in pending:
        add(identifier)
    if diagnostics:
        return None

    paths = {}
    walking = set()

    def path_of(identifier):
        if identifier in paths:
            return paths[identifier]
        unit = result[identifier]
        if identifier in walking:
            diagnostics.append(Diagnostic("delta.parent_cycle", "Cyclic Parent in the result", unit.content.span))
            return None
        walking.add(identifier)
        if unit.parent_id is None:
            path = unit.path
        elif unit.parent_id not in result:
            diagnostics.append(Diagnostic("delta.parent_missing", "Parent is absent from the result", unit.content.span))
            path = None
        else:
            path = path_of(unit.parent_id)
        walking.remove(identifier)
        paths[identifier] = path
        return path

    for identifier, unit in list(result.items()):
        path = path_of(identifier)
        if path is not None:
            result[identifier] = replace(unit, path=path)
    for record in batch.records:
        if record.change == "REMOVED":
            expected = current[record.identifier].path
        else:
            expected = paths.get(record.identifier)
        if expected is not None and expected != record.path:
            error("path", f"Delta belongs at {expected}, not {record.path}", record)

    removed = {record.identifier for record in batch.records if record.change == "REMOVED"}
    while True:
        expanded = removed | {key for key, unit in result.items() if unit.parent_id in removed}
        if expanded == removed:
            break
        removed = expanded
    for record in batch.records:
        if record.identifier in removed and record.change != "REMOVED":
            error("removed_change", "An explicit change remains inside a removed subtree", record)
    for identifier in removed:
        result[identifier] = replace(result[identifier], change=ChangeKind.REMOVED)
    for identifier, unit in list(result.items()):
        if unit.change == ChangeKind.REMOVED:
            continue
        if unit.parent_id is None:
            continue
        parent = result.get(unit.parent_id)
        candidates = slots(parent, unit.content) if parent is not None else []
        candidates = [candidate for candidate in candidates if candidate[1].label == unit.schema.label and parent.format == unit.format]
        if len(candidates) != 1:
            diagnostics.append(Diagnostic("delta.placement", f"No unique position for {identifier} under its Parent", unit.content.span))
        else:
            result[identifier] = replace(unit, schema=candidates[0][1])
    return None if diagnostics else result


def assemble(units, originals=(), origins=None):
    """Собрать полные деревья: старые позиции сохраняются, прибытия идут в конец группы.

    Историческая проверка использует это лишь для проверки схем/ссылок:
    точный порядок независимых вставок из разных фич историей не обещается.
    """
    units = {key: unit for key, unit in units.items()
             if unit.change != ChangeKind.REMOVED and unit.deleted_by is None}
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
        index = next((index for index, child in enumerate(container.children)
                      if fixed.get(child.title.text, free) is not None and fixed.get(child.title.text, free) > rank), len(container.children))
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


def _container_schema(parent, container, root):
    """Найти объявление уже найденного неадресуемого контейнера в собственной проекции."""
    def visit(part, schema):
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
    return visit(root, parent.schema)
