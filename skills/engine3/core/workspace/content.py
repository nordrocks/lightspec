"""Проекции собственной версии: вложенные объекты с ID остаются независимыми."""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import json
from typing import TypeVar

from ..models.common.builtins import DELTA_SERVICE_PROPERTIES
from ..models.syntax import (
    CodeBlockSyntax, DocumentSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, StringSyntax,
)
from ..models.workspace import ObjectContent, ObjectNode, WorkspaceView
from ..syntax import Serializer
from .navigation import doc_text


P = TypeVar("P")


def part_id(part: PartSyntax[P]) -> str | None:
    """Получить ID уже проверенной части; без объявления ID вернуть None."""
    for item in part.annotation.items if part.annotation is not None else ():
        if item.name.text == "id" and isinstance(item.value, StringSyntax):
            return item.value.text

    return None


def own_part(part: PartSyntax[P]) -> PartSyntax[P]:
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


def own_body(part: PartSyntax[P]) -> str:
    """Тело вместе с неадресуемыми разделами, без тел независимых потомков."""
    pieces = [item.raw if isinstance(item, CodeBlockSyntax) else item.text for item in part.body]

    for child in part.children:
        if part_id(child) is None:
            pieces.extend((child.title.text, own_body(child)))

    return "\n".join(pieces)


def _own_data(part: PartSyntax[PropertySyntax]) -> tuple[object, ...]:
    """Подготовить сравнимое содержимое для временного хеша MODIFIED.

    Возвращает заголовок, свойства, собственное тело и данные группировок
    без ID. Служебные поля и подписи ссылок исключаются. Свойства сортируются,
    окончания строк нормализуются, граничные пустые строки тела отбрасываются.
    Входное дерево остаётся без изменений.
    """
    properties = tuple(sorted((prop.name.text, tuple(
        ("ref", atom.target) if isinstance(atom, ReferenceSyntax) else (type(atom).__name__, atom.text)
        for atom in prop.value.items)) for prop in part.properties
        if prop.name.text not in DELTA_SERVICE_PROPERTIES))
    body = "".join(item.raw if isinstance(item, CodeBlockSyntax) else doc_text(item, lambda target: "")
                   for item in part.body)
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    # Пустые строки на границах отделяют заголовки/свойства от тела.
    # Внутри тела, в том числе в коде, пробелы и пустые строки значимы.
    while lines and not lines[0].strip():
        lines.pop(0)

    while lines and not lines[-1].strip():
        lines.pop()

    body = "\n".join(lines)

    return part.title.text, properties, body, tuple(
        _own_data(child) for child in part.children if part_id(child) is None)


def own_content_hash(part: PartSyntax[PropertySyntax]) -> str:
    """Временный хеш собственного содержания для создания MODIFIED.

    Служебные поля, ID/позиции, подписи ref/doc и самостоятельные потомки
    не участвуют. Размещение проверяется вызывающим кодом отдельно.
    Значения свойств сравниваются по AST, тело — с едиными окончаниями
    строк и без граничных пустых строк. В файлы хеш не записывается.
    """
    data = json.dumps(_own_data(part), ensure_ascii=True, separators=(",", ":"))

    return sha256(data.encode("ascii")).hexdigest()
