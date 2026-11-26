"""Матрица формы delta поверх общего AST; без подмены её схемой полного файла."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Iterable, TypeVar

from ..formats.annotations import Annotations
from ..identifiers import valid_id
from ..models.common import Diagnostic, Span
from ..models.common.builtins import (
    CHANGE_PROPERTY, ChangeKind, DELTA_SERVICE_PROPERTIES, PARENT_PROPERTY, PREVIOUS_PROPERTY,
    SOURCE_PROPERTY,
)
from ..models.delta import DeltaBatch, DeltaCompileResult, DeltaRecord
from ..models.syntax import (
    AtomSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, StringSyntax, SymbolSyntax,
)
from ..models.workspace import DocumentInput
from ..workspace.content import own_part


A = TypeVar("A", bound=AtomSyntax)


def logical_path(path: str) -> bool:
    """Относительный нормальный POSIX-путь без обращения к файловой системе."""
    value = PurePosixPath(path)

    return (bool(path) and not value.is_absolute() and ".." not in value.parts
            and str(value) == path and "\\" not in path and path != "."
            and not any(ord(char) < 32 or ord(char) == 127 for char in path))


class DeltaCompiler:
    """Разбирает роли Change/Parent/Previous/Source и сохраняет очередь записей.

    Parser уже построил AST. Здесь проверяется матрица операции, а типы,
    размещение и Previous относительно входного T проверит применение.
    """

    def compile(self, feature: str, documents: Iterable[DocumentInput]) -> DeltaCompileResult:
        """Проверить набор целиком; пустая delta допустима для фичи без изменений main."""
        diagnostics: list[Diagnostic] = []
        annotations = Annotations(diagnostics, "delta")
        documents = tuple(documents)
        records: list[DeltaRecord] = []
        seen: dict[str, DeltaRecord] = {}
        paths: set[str] = set()

        if not valid_id(feature):
            diagnostics.append(Diagnostic("delta.feature_id", "A full feature ID is required", None))

        def error(code: str, message: str, span: Span | None, related: Span | None = None) -> None:
            annotations.error(code, message, span, related)

        def visit(part: PartSyntax[PropertySyntax], path: str, owner: bool = False) -> None:
            """Выделить самостоятельную запись на каждом узле с ID.

            Части без ID принадлежат собственному содержимому ближайшего объекта.
            Их дети проверяются далее, но служебные поля у такой группировки запрещены.
            Узел с ID проверяется по матрице действия и добавляется в records.
            """
            has_id = part.annotation is not None and any(item.name.text == "id" for item in part.annotation.items)

            if not has_id:
                if not owner:
                    error("record_id", "A delta root must be an object record with id", part.span)

                if any(prop.name.text in DELTA_SERVICE_PROPERTIES for prop in part.properties):
                    error("non_object_operation", "A part without id cannot contain operation metadata", part.span)

                for child in part.children:
                    visit(child, path, owner)

                return

            header = part.level == 1
            items = annotations.read(part.annotation, {"type", "id"} if header else {"id"},
                                      {"type", "id"} if header else {"id"}, part.span)
            id_item = items.get("id")
            identifier = id_item.value.text if id_item and isinstance(id_item.value, StringSyntax) else None

            if identifier is None or not valid_id(identifier):
                error("record_id", "id must be a full Base32 string", part.span)
            elif identifier in seen:
                error("duplicate_record", f"More than one operation for {identifier}", part.span, seen[identifier].part.span)

            format_item = items.get("type")
            format_name = format_item.value.text if format_item and isinstance(format_item.value, SymbolSyntax) else None

            if header and format_item is not None and format_name is None:
                error("format", "A document record needs a symbolic type", format_item.span or part.span)

            properties: dict[str, PropertySyntax] = {}

            for prop in part.properties:
                if prop.name.text in properties:
                    error("duplicate_property", f"Repeated property {prop.name.text}", prop.span, properties[prop.name.text].span)

                properties[prop.name.text] = prop

            def value(name: str, kind: type[A], required: bool = False) -> A | None:
                """Прочитать одно служебное значение ожидаемого вида.

                Отсутствующее обязательное поле, лишняя аннотация, неверное число
                атомов или некорректный ID дают диагностику и результат None.
                """
                prop = properties.get(name)

                if prop is None:
                    if required:
                        error("missing_field", f"{name} is required", part.span)

                    return None

                if prop.annotation is not None or len(prop.value.items) != 1 or not isinstance(prop.value.items[0], kind):
                    error("field_value", f"Invalid operation property {name}", prop.span)

                    return None

                result = prop.value.items[0]

                if isinstance(result, ReferenceSyntax) and not valid_id(result.target):
                    error("field_id", f"Invalid ID in {name}", prop.span)

                    return None

                return result

            change = value(CHANGE_PROPERTY, SymbolSyntax, True)
            kind = change.text if change else None

            if kind not in {item.value for item in ChangeKind}:
                error("change", "Unknown or missing Change", part.span)

            parent = value(PARENT_PROPERTY, ReferenceSyntax, not header)
            previous = value(PREVIOUS_PROPERTY, ReferenceSyntax, kind != ChangeKind.ADDED)
            source = value(SOURCE_PROPERTY, ReferenceSyntax, kind != ChangeKind.REMOVED)

            if header and PARENT_PROPERTY in properties:
                error("header_parent", "A document record cannot have Parent", properties[PARENT_PROPERTY].span)

            if kind == ChangeKind.ADDED and PREVIOUS_PROPERTY in properties:
                error("added_previous", "ADDED cannot have Previous", properties[PREVIOUS_PROPERTY].span)

            if kind == ChangeKind.REMOVED and SOURCE_PROPERTY in properties:
                error("removed_source", "REMOVED has no new Source", properties[SOURCE_PROPERTY].span)

            if source is not None and source.target != feature:
                error("source", "Source must identify the containing feature", properties[SOURCE_PROPERTY].span)

            if kind in {ChangeKind.MOVE, ChangeKind.REMOVED}:
                own = own_part(part)

                if own.children or any(fragment.raw.strip() if hasattr(fragment, "raw") else fragment.text.strip() for fragment in own.body):
                    error("minimal_content", f"{kind} must not copy ordinary content", part.span)

                if any(name not in DELTA_SERVICE_PROPERTIES for name in properties):
                    error("minimal_content", f"{kind} must contain only operation metadata", part.span)

            if identifier is not None and kind in {item.value for item in ChangeKind}:
                record = DeltaRecord(identifier, ChangeKind(kind), parent.target if parent else None,
                    previous.target if previous else None, format_name, path, part, len(records))
                records.append(record)
                seen[identifier] = record

            for child in part.children:
                visit(child, path, True)

        for document in documents:
            if not logical_path(document.path):
                error("path", "Delta needs a normalized relative main path", document.tree.span)

            if document.path in paths:
                error("duplicate_path", "One delta tree per destination path is required", document.tree.span)

            paths.add(document.path)

            for root in document.tree.parts:
                visit(root, document.path)

        return DeltaCompileResult(None, diagnostics) if diagnostics else DeltaCompileResult(DeltaBatch(feature, documents, tuple(records)))
