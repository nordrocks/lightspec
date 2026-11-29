"""JSON-представления результатов CLI, без выполнения операций и записи файлов."""

from __future__ import annotations

import base64

from ..core.models.common import Diagnostic
from ..core.models.formats import EnumType, PartSchema, ReferenceListType, TextType, ValueType
from ..core.models.workspace import ObjectContent, ObjectNode, Relation
from ..operations.models.results import OperationResult
from ..operations.paths import TARGETS_ROOT
from ..operations.ports import FileImage


def diagnostic(item: Diagnostic) -> dict[str, object]:
    """Код/сообщение и доступные позиции path/line/column, включая связанные места."""
    result: dict[str, object] = {"code": item.code, "message": item.message}

    if item.span is not None:
        result.update(path=item.span.source.name, line=item.span.location[0], column=item.span.location[1])

    if item.related:
        result["related"] = [{"path": span.source.name, "line": span.location[0], "column": span.location[1]} for span in item.related]

    return result


def node(item: ObjectNode) -> dict[str, object]:
    """Краткая запись поиска или справочника без повторения служебных свойств."""
    return {"id": item.identifier, "title": item.title, "format": item.format, "part": item.schema.label,
            "path": item.document.path}


def content(item: ObjectContent) -> dict[str, object]:
    """Собственный Markdown и ID детей; название и Source уже находятся в тексте."""
    return {"id": item.object.identifier, "format": item.object.format, "part": item.object.schema.label,
            "path": item.object.document.path, "markdown": item.text,
            "children": [child.identifier for child in item.children],
            **({"parent": item.object.parent_id} if item.object.parent_id is not None else {}),
            **({"removed": True} if item.removed else {})}


def relation(item: Relation) -> dict[str, object]:
    """Ребро ref-графа с полным ключом свойства и отметкой удаления цели."""
    return {"from": item.source.identifier, "to": item.target.identifier, "property": item.property_key, "target_removed": item.target_removed}


def value_type(item: ValueType) -> dict[str, object]:
    """Разрешённый тип Registry: text, enum с членами либо ограничения ref/list(ref)."""
    if isinstance(item, TextType):
        return {"type": "text"}

    if isinstance(item, EnumType):
        return {"type": "enum", "name": f"{item.owner}.{item.name}", "values": list(item.members)}

    reference = item.reference if isinstance(item, ReferenceListType) else item

    return {"type": "list(ref)" if isinstance(item, ReferenceListType) else "ref",
            "targets": [target.format + ("." + target.part if target.part else "") for target in reference.targets]}


def schema_part(item: PartSchema) -> dict[str, object]:
    """Рекурсивное описание роли схемы для schema, без экземпляров документов."""
    return {"label": item.label, "title": item.title, "level": item.level, "identifiable": item.identifiable, "extendable": item.extendable,
            "count": str(item.count), "body": item.body,
            "when": None if item.when is None else {"property": item.when.property, "values": list(item.when.alternatives)},
            "properties": [{"name": prop.name, **value_type(prop.value_type), "count": str(prop.count),
                "when": None if prop.when is None else {"property": prop.when.property, "values": list(prop.when.alternatives)}} for prop in item.properties],
            "children": [schema_part(child) for child in item.children]}


def operation(result: OperationResult, preview: bool = False, *, details: bool = False) -> dict[str, object]:
    """Преобразовать OperationResult в общий JSON-конверт команд записи/проверки.

    Параметры:
        result — результат прикладной операции.
        preview — включить полные before/after без записи.
        details — включить метаданные перехода и перечень changes.

    Статус, operation_id и diagnostics сохраняются.
    Prepared добавляет changed_files; подробности выводятся только явно.
    У replayed/ready готового набора может не быть.

    Формат preview:
        text — байты UTF-8.
        base64 — остальные байты.
        mode — режим файла.

    Обычная сводка changes содержит path/created/deleted.
    Функция не фиксирует запись и не проверяет готовность или согласование.
    """
    data = dict(result.data)
    response: dict[str, object] = {"ok": result.ok, "status": result.status, "operation_id": result.identifier,
                "data": data, "diagnostics": [diagnostic(item) for item in result.diagnostics]}

    if result.prepared is not None:
        prepared = result.prepared

        if prepared.transition is not None and (details or preview):
            data.update(id=prepared.transition.feature, before=prepared.transition.before.value,
                                    after=prepared.transition.after.value, action=prepared.transition.action)

        def image(item: FileImage | None) -> dict[str, object] | None:
            if item is None:
                return None

            try:
                return {"text": item.content.decode("utf-8"), "mode": item.mode}
            except UnicodeDecodeError:
                return {"base64": base64.b64encode(item.content).decode(), "mode": item.mode}

        changes = [item for item in prepared.transaction.changes if not item.path.startswith(TARGETS_ROOT + "/")]
        data["changed_files"] = len(changes)
        if details or preview:
            data["changes"] = [({"path": item.path, "before": image(item.before), "after": image(item.after)}
            if preview else {"path": item.path, "created": item.before is None, "deleted": item.after is None})
            for item in changes]

    return response
