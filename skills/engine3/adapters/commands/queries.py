"""Поиск документов, полные редактируемые проекции и экспорт графа.

get принимает пути и при выборе фичи готовит .edit с локальными подсказками.
Пообъектные проекции сохранены для внутренних Python-клиентов, но не CLI.
"""

from __future__ import annotations

import argparse
from typing import TextIO

from ...core.models.workspace import ObjectNode
from ...core.editing import DocumentEditor
from ...core.workspace import WorkspaceQueries, QueryError
from ...core.formats.controls import MATERIALS
from ..inputs import CliInputError
from ..output import operation
from ..output import content, diagnostic, node, relation
from .shared import CliCommandContext, CliCommandGroup, feature_argument


def register(group: CliCommandGroup) -> None:
    """Два рабочих запроса и отдельный экспорт графа для внешних инструментов."""
    descriptions = {
        "search": "Find documents with brief matching metadata and unique paths",
        "get": "Read complete documents with guidance and prepare .edit files for a feature",
        "graph": "Export the selected graph as JSON",
    }
    for name, description in descriptions.items():
        command = group.add_parser(name, help=description, handler=query)
        feature_argument(command)
        command.add_argument("--target-main-root", help="Export containing target specs/main before this feature")
        command.add_argument("--view", choices=("main", "feature"))
        if name == "search":
            command.add_argument("--metadata-only", action="store_true",
                                 help="Match title, ID, path, format and part without searching bodies")
            command.add_argument("query", nargs="?", default="")
            command.add_argument("--format", action="append")
            command.add_argument("--part", action="append")
            command.add_argument("--limit", type=int, default=20)
            command.add_argument("--offset", type=int, default=0)
        elif name == "get":
            command.add_argument("paths", nargs="+", metavar="PATH")
            command.add_argument("--json", action="store_true", help="Return paths, editing locations and Markdown")
            command.add_argument("--operation-id")


def read_objects(queries: WorkspaceQueries, identifiers: list[str], *, include_removed: bool,
                 metadata_only: bool = False) -> dict[str, object]:
    """Прочитать явные ID без обхода; общие связи и справочные узлы выдать один раз.

    Независимые дети перечисляются по ID внутри своего владельца. Метаданные
    незапрошенных детей и концов связей находятся в references. Две связи разных
    сценариев сохраняются; одна связь двух запрошенных объектов не дублируется.
    Ошибка любого ID отменяет весь ответ без частичных результатов.
    """
    ids = dict.fromkeys(identifiers)
    objects = [queries.get(identifier, include_removed=include_removed) for identifier in ids]
    references: dict[str, ObjectNode] = {}
    relations = []
    seen = set()
    for item in objects:
        if item.object.parent_id is not None:
            parent = queries.view.objects[item.object.parent_id]
            references.setdefault(parent.identifier, parent)
        for child in item.children:
            references.setdefault(child.identifier, child)
        for edge in queries.relations(item.object.identifier, direction="both", include_removed=include_removed):
            if id(edge) not in seen:
                seen.add(id(edge))
                relations.append(edge)
            for endpoint in (edge.source, edge.target):
                references.setdefault(endpoint.identifier, endpoint)
    records = []
    for item in objects:
        record = content(item)
        if metadata_only:
            record.pop("markdown")
            record["title"] = item.object.title
        records.append(record)
    return {"objects": records,
            "relations": [relation(edge) for edge in relations],
            "references": [node(item) for identifier, item in references.items() if identifier not in ids]}


def query(args: argparse.Namespace, stdin: TextIO, context: CliCommandContext) -> dict[str, object] | str:
    """Получить документ, страницу поиска или диагностический граф."""
    operations = context.operations
    assert operations is not None
    if args.view == "feature" and not args.feature:
        raise CliInputError("--view feature requires --feature")
    feature = args.feature if args.view != "main" else None
    if args.command == 'get' and feature:
        obtained = operations.editing.get(args.operation_id, feature, args.paths)
        result = operation(obtained)
        if not result['ok'] or args.json or obtained.status == 'replayed':
            return result
        records = obtained.data.get('documents')
        assert isinstance(records, list)
        return '\n\n'.join(str(item['markdown']) for item in records if isinstance(item, dict))
    if args.command == 'search' and feature:
        reader = operations.files.open()
        workspace = operations.editing.workspace(reader, operations.editing.root(feature))
    else:
        loaded = operations.load(feature)
        if loaded.workspace is None or loaded.diagnostics:
            return {"ok": False, "data": {}, "diagnostics": [diagnostic(item) for item in loaded.diagnostics]}
        workspace = loaded.workspace
    view = "main"
    if feature:
        spec_path = operations.layout.active + "/" + feature + "/" + operations.layout.spec
        feature_id = next((item.identifier for item in workspace.views["main"].objects.values()
                    if item.document.path == spec_path and item.is_document), None)
        if feature_id is not None and feature_id in workspace.views:
            view = feature_id
    queries = WorkspaceQueries(workspace, view)
    if args.command == "get":
        documents = {doc.path: doc for doc in queries.view.documents}
        missing = [path for path in args.paths if path not in documents]
        if missing:
            raise CliInputError('Unknown document paths: ' + ', '.join(missing))
        editor = DocumentEditor(operations.validator)
        records = [{'path': path, 'markdown': editor.guided(documents[path].tree)} for path in dict.fromkeys(args.paths)]
        if not args.json:
            return '\n\n'.join(item['markdown'] for item in records)
        data: dict[str, object] = {'documents': records}
    elif args.command == "search":
        if args.limit <= 0:
            raise QueryError('limit', 'limit must be positive')
        if args.offset < 0:
            raise QueryError('offset', 'offset must be nonnegative')
        formats = set(args.format) if args.format else {d.format for d in queries.view.documents if d.format not in MATERIALS}
        page = queries.search(args.query, formats=formats,
            parts=set(args.part) if args.part else None, limit=max(1, len(queries.view.live)), offset=0,
            metadata_only=args.metadata_only)
        found: dict[str, dict[str, object]] = {}
        for item in page.items:
            path = item.object.document.path
            if path not in found:
                found[path] = {**node(item.object), 'document_title': item.object.document.tree.parts[0].title.text,
                    'matched_objects': 0, **({'snippet': item.snippet}
                    if not args.metadata_only and item.snippet != item.object.title else {})}
            found[path]['matched_objects'] = int(str(found[path]['matched_objects'])) + 1
        end = args.offset + args.limit
        data = {'items': list(found.values())[args.offset:end], 'next_offset': end if end < len(found) else None}
    else:
        data = {"nodes": [{**node(item), "parent": item.parent_id, "source": item.source}
                          for item in queries.view.live.values()],
                "relations": [relation(item) for item in queries.view.relations if not item.source.removed and not item.target.removed]}
    return {"ok": True, "data": data, "diagnostics": []}
