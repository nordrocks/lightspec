"""Поиск, пакетное чтение объектов и технический экспорт графа выбранного view.

search возвращает лёгкую страницу совпадений. get читает только переданные
ID и их непосредственные связи; содержание соседей автоматически не загружается.
Без --feature читается main, с ним — результат применения delta фичи.
"""

from __future__ import annotations

import argparse
from typing import TextIO

from ...core.models.workspace import ObjectNode
from ...core.workspace import WorkspaceQueries
from ..inputs import CliInputError
from ..output import content, diagnostic, node, relation
from .shared import CliCommandContext, CliCommandGroup, feature_argument


def get_arguments(args: argparse.Namespace) -> None:
    """Markdown-вывод требует одного уникального ID."""
    if args.text and len(set(args.ids)) != 1:
        raise CliInputError("get --text requires exactly one unique ID")
    if args.text and args.metadata_only:
        raise CliInputError("get --text cannot be combined with --metadata-only")


def register(group: CliCommandGroup) -> None:
    """Два рабочих запроса и отдельный экспорт графа для внешних инструментов."""
    descriptions = {
        "search": "Find objects with brief metadata and matching snippets",
        "get": "Read one or more objects with children and incoming/outgoing references",
        "graph": "Export the selected graph as JSON",
    }
    for name, description in descriptions.items():
        command = group.add_parser(name, help=description, handler=query,
                                   preflight=get_arguments if name == "get" else None)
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
            command.add_argument("--metadata-only", action="store_true",
                                 help="Return metadata, children and references without Markdown")
            command.add_argument("ids", nargs="+", metavar="ID")
            command.add_argument("--include-removed", action="store_true")
            command.add_argument("--text", action="store_true", help="Return one object's own Markdown for editing")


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
    """Загрузить один снимок, выполнить запрос и вернуть JSON либо get --text."""
    operations = context.operations
    assert operations is not None
    if args.view == "feature" and not args.feature:
        raise CliInputError("--view feature requires --feature")
    feature = args.feature if args.view != "main" else None
    loaded = operations.load(feature)
    if loaded.workspace is None or loaded.diagnostics:
        return {"ok": False, "data": {}, "diagnostics": [diagnostic(item) for item in loaded.diagnostics]}
    view = "main"
    if feature:
        spec_path = operations.layout.active + "/" + feature + "/" + operations.layout.spec
        view = next(item.identifier for item in loaded.workspace.views["main"].objects.values()
                    if item.document.path == spec_path and item.is_document)
    queries = WorkspaceQueries(loaded.workspace, view)
    if args.command == "get":
        if args.text:
            return queries.get(args.ids[0], include_removed=args.include_removed).text
        data = read_objects(queries, args.ids, include_removed=args.include_removed,
                            metadata_only=args.metadata_only)
    elif args.command == "search":
        page = queries.search(args.query, formats=set(args.format) if args.format else None,
            parts=set(args.part) if args.part else None, limit=args.limit, offset=args.offset,
            metadata_only=args.metadata_only)
        data = {"items": [{**node(item.object), **({"snippet": item.snippet}
                          if not args.metadata_only and item.snippet != item.object.title else {})}
                          for item in page.items], "next_offset": page.next_offset}
    else:
        data = {"nodes": [{**node(item), "parent": item.parent_id, "source": item.source}
                          for item in queries.view.live.values()],
                "relations": [relation(item) for item in queries.view.relations if not item.source.removed and not item.target.removed]}
    return {"ok": True, "data": data, "diagnostics": []}
