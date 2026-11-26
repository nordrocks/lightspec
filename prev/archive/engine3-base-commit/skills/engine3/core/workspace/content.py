"""Проекции собственной версии: вложенные объекты с ID остаются независимыми."""

from __future__ import annotations

from dataclasses import replace

from ..models.syntax import (
    CodeBlockSyntax, DocumentSyntax, PartSyntax, ReferenceSyntax, StringSyntax,
)
from ..models.workspace import ObjectContent, ObjectNode, WorkspaceView
from ..syntax import Serializer


def part_id(part: PartSyntax) -> str | None:
    """Получить ID уже проверенной части; без объявления ID вернуть None."""
    for item in part.annotation.items if part.annotation is not None else ():
        if item.name.text == "id" and isinstance(item.value, StringSyntax):
            return item.value.text
    return None


def own_part(part: PartSyntax) -> PartSyntax:
    """Собрать проекцию, не спускаясь через границы вложенных объектов с ID.

    Например, Header плана сохраняет группировку Tasks, но сами Task
    выдаются отдельно. Списки проекции новые, исходные узлы не меняются.
    """
    return replace(part, properties=list(part.properties), body=list(part.body),
                   children=[own_part(child) for child in part.children if part_id(child) is None])


def object_content(node: ObjectNode, view: WorkspaceView) -> ObjectContent:
    """Вернуть собственное содержимое и ближайшие независимые дочерние объекты."""
    removed = node.removed
    children = [child for child in node.children if child.removed == removed]
    content = own_part(node.part)
    text = Serializer().document(DocumentSyntax(parts=[content]))
    return ObjectContent(node, content, tuple(children), text, removed)


def own_body(part: PartSyntax) -> str:
    """Тело вместе с неадресуемыми разделами, без тел независимых потомков."""
    pieces = [item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body]
    for child in part.children:
        if part_id(child) is None:
            pieces.extend((child.title.text, own_body(child)))
    return "\n".join(pieces)


def part_data(part: PartSyntax) -> tuple:
    """Содержимое собственной версии для прямого сравнения без позиций/подписей ref."""
    properties = tuple((prop.name.text, tuple(
        ("ref", atom.target) if isinstance(atom, ReferenceSyntax) else (type(atom).__name__, atom.text)
        for atom in prop.value.items)) for prop in part.properties)
    body = tuple(item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body)
    return part.title.text, properties, body, tuple(
        part_data(child) for child in part.children if part_id(child) is None)


def own_signature(node: ObjectNode) -> tuple:
    """Данные для прямого сравнения одной версии, без хеша и хранения отпечатка.

    Исходные позиции и производные подписи ref не являются содержимым.
    Размещение корня — путь, части — ближайший адресуемый родитель.
    Проверка полной истории версий остаётся слою delta/истории.
    """
    placement = node.document.path if node.is_document else node.parent_id
    return node.format, node.schema.label, placement, part_data(node.part)
