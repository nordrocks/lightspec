"""Тонкий JSON CLI поверх операций, схем, проверок и запросов ядра."""

from __future__ import annotations

import argparse
import base64
from dataclasses import replace
import json
from pathlib import Path
import sys

from ..core.delta import DeltaCompiler
from ..core.models.common import Source
from ..core.models.formats import EnumType, ReferenceListType, TextType
from ..core.models.process import Event, TransitionRequest
from ..core.models.workspace import DocumentInput
from ..core.syntax import Lexer, Parser
from ..core.workspace import QueryError, WorkspaceQueries
from ..operations import Authoring, Operations, StorageError
from ..operations.loader import InvalidDocuments
from .filesystem import FileStorage
from .inputs import (
    InputError, change_inputs, exported_base, exported_main, load_catalog, load_profile, part_input, read_json,
)


class Arguments(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments():
    parser = Arguments(prog="lightspec", description="engine3: schemas, documents, queries and journaled SDD operations")
    parser.add_argument("--root", default=".", help="Workspace root; no Git commands are run")
    parser.add_argument("--formats", default=str(Path(__file__).resolve().parents[2] / "formats"))
    parser.add_argument("--profile", default=str(Path(__file__).resolve().parents[2] / "profiles" / "sdd.md"), help="Markdown or JSON rules profile")
    commands = parser.add_subparsers(dest="command", required=True)

    def base_options(command, required=False):
        command.add_argument("--base-root", required=required, help="Read-only Git tree export prepared by the agent")
        command.add_argument("--base-commit", required=required, help="Full SHA corresponding to that export")

    schema = commands.add_parser("schema", help="Inspect the compiled Registry")
    schema.add_argument("format", nargs="?")
    validate = commands.add_parser("validate", help="Check document shape or raw delta matrix")
    validate.add_argument("file")
    validate.add_argument("--delta-feature", help="Validate as delta belonging to this spec ID")
    new = commands.add_parser("new", help="Create a DRAFT feature and issue its stable ID")
    new.add_argument("feature")
    new.add_argument("--route", choices=("full", "quick"), default="full")
    new.add_argument("--input", required=True)
    new.add_argument("--operation-id", required=True)
    base_options(new, True)
    create = commands.add_parser("create", help="Create plan or testrun from PartInput JSON")
    create.add_argument("feature")
    create.add_argument("kind", choices=("plan", "testrun"))
    create.add_argument("--input", required=True)
    create.add_argument("--operation-id", required=True)
    base_options(create)
    delta = commands.add_parser("delta", help="Prepare a batch of ADDED/MODIFIED/MOVE/REMOVED records")
    delta.add_argument("feature")
    delta.add_argument("--input", required=True)
    delta.add_argument("--operation-id", required=True)
    base_options(delta, True)
    refresh = commands.add_parser("refresh", help="Explicitly validate and update an active feature's base")
    refresh.add_argument("feature")
    refresh.add_argument("--operation-id", required=True)
    refresh.add_argument("--new-base-root", required=True)
    refresh.add_argument("--new-base-commit", required=True)
    refresh.add_argument("--reviewed", action="store_true", help="Agent reviewed delta against changed source versions")
    base_options(refresh, True)
    ids = commands.add_parser("id", help="Issue fresh IDs from the occupied set; does not reserve them")
    ids.add_argument("--count", type=int, default=1)
    check = commands.add_parser("check", help="Check readiness without recording approval or writing")
    check.add_argument("feature")
    check.add_argument("--event", required=True, choices=[event.value for event in Event])
    base_options(check)
    transition = commands.add_parser("transition", help="Execute an event through the state machine and journal")
    transition.add_argument("feature")
    transition.add_argument("event", choices=[event.value for event in Event])
    transition.add_argument("--operation-id", required=True)
    transition.add_argument("--confirmed", action="store_true", help="Agent asserts human confirmation of this transition")
    transition.add_argument("--dry-run", action="store_true", help="Prepare and print all file changes without committing")
    transition.add_argument("--reopen-main-root", help="Export containing prepared specs/main without this feature")
    base_options(transition)
    recover = commands.add_parser("recover", help="Complete or roll back the unfinished file operation")
    directions = recover.add_mutually_exclusive_group()
    directions.add_argument("--rollback", action="store_true")
    directions.add_argument("--complete", action="store_true")

    for name in ("search", "get", "relations", "context", "graph"):
        command = commands.add_parser(name, help="Read the selected Workspace view")
        command.add_argument("--feature", help="Active feature slug; selects its view by default")
        command.add_argument("--view", choices=("main", "feature"))
        base_options(command)
        if name == "search":
            command.add_argument("query", nargs="?", default="")
            command.add_argument("--format", action="append")
            command.add_argument("--part", action="append")
            command.add_argument("--limit", type=int, default=20)
            command.add_argument("--offset", type=int, default=0)
        elif name != "graph":
            command.add_argument("id", nargs="?" if name == "context" else None)
            command.add_argument("--include-removed", action="store_true")
        if name == "get":
            command.add_argument("--text", action="store_true")
        if name in {"relations", "context"}:
            command.add_argument("--direction", choices=("incoming", "outgoing", "both"), default="outgoing")
            command.add_argument("--property", action="append")
        if name == "context":
            command.add_argument("--depth", type=int, default=1)
            command.add_argument("--max-objects", type=int, default=20)
            command.add_argument("--max-characters", type=int, default=20_000)
            command.add_argument("--cursor")
    return parser


def diagnostic(item):
    result = {"code": item.code, "message": item.message}
    if item.span is not None:
        result.update(path=item.span.source.name, line=item.span.location[0], column=item.span.location[1])
    if item.related:
        result["related"] = [{"path": span.source.name, "line": span.location[0], "column": span.location[1]} for span in item.related]
    return result


def node(item):
    return {"id": item.identifier, "title": item.title, "format": item.format, "part": item.schema.label,
            "path": item.document.path, "parent": item.parent_id, "source": item.source}


def content(item):
    return {**node(item.object), "markdown": item.text, "children": [node(child) for child in item.children], "removed": item.removed}


def relation(item):
    return {"from": item.source.identifier, "to": item.target.identifier, "property": item.property_key, "target_removed": item.target_removed}


def value_type(item):
    if isinstance(item, TextType):
        return {"type": "text"}
    if isinstance(item, EnumType):
        return {"type": "enum", "name": f"{item.owner}.{item.name}", "values": list(item.members)}
    reference = item.reference if isinstance(item, ReferenceListType) else item
    return {"type": "list(ref)" if isinstance(item, ReferenceListType) else "ref",
            "targets": [target.format + ("." + target.part if target.part else "") for target in reference.targets]}


def schema_part(item):
    return {"label": item.label, "title": item.title, "level": item.level, "identifiable": item.identifiable,
            "count": str(item.count), "body": item.body,
            "when": None if item.when is None else {"property": item.when.property, "values": list(item.when.alternatives)},
            "properties": [{"name": prop.name, **value_type(prop.value_type), "count": str(prop.count),
                "when": None if prop.when is None else {"property": prop.when.property, "values": list(prop.when.alternatives)}} for prop in item.properties],
            "children": [schema_part(child) for child in item.children]}


def operation(result, preview=False):
    response = {"ok": result.ok, "status": result.status, "operation_id": result.identifier,
                "data": result.data, "diagnostics": [diagnostic(item) for item in result.diagnostics]}
    if result.prepared is not None:
        prepared = result.prepared
        response["data"].update(feature=prepared.transition.feature, before=prepared.transition.before.value,
                                after=prepared.transition.after.value, action=prepared.transition.action)
        def image(item):
            if item is None:
                return None
            try:
                return {"text": item.content.decode("utf-8"), "mode": item.mode}
            except UnicodeDecodeError:
                return {"base64": base64.b64encode(item.content).decode(), "mode": item.mode}
        response["data"]["changes"] = [({"path": item.path, "before": image(item.before), "after": image(item.after)}
            if preview else {"path": item.path, "created": item.before is None, "deleted": item.after is None})
            for item in prepared.transaction.changes]
    return response


def context_page(queries, args):
    options = {"properties": args.property, "direction": args.direction, "depth": args.depth,
               "include_removed": args.include_removed}
    identifier = args.id
    token = None
    if args.cursor:
        try:
            if len(args.cursor) > 1_000_000:
                raise ValueError("Cursor is too large")
            token = json.loads(base64.b64decode(args.cursor, validate=True))
            if (set(token) != {"version", "view", "id", "options", "order", "offset"} or token["version"] != 1
                    or token["view"] != queries.view.name or not isinstance(token["id"], str)
                    or type(token["offset"]) is not int or not isinstance(token["order"], list)
                    or not all(isinstance(item, str) for item in token["order"])):
                raise ValueError("Invalid context cursor")
            options = token["options"]
            if (not isinstance(options, dict) or set(options) != {"properties", "direction", "depth", "include_removed"}
                    or type(options["depth"]) is not int or type(options["include_removed"]) is not bool
                    or options["direction"] not in {"incoming", "outgoing", "both"}
                    or (options["properties"] is not None and (not isinstance(options["properties"], list)
                        or not all(isinstance(item, str) for item in options["properties"])))):
                raise ValueError("Invalid context options")
            identifier = token["id"]
        except (ValueError, TypeError, KeyError) as error:
            raise InputError("Invalid context cursor") from error
    if not identifier:
        raise InputError("context requires an ID or --cursor")
    kwargs = {**options, "properties": set(options["properties"]) if options["properties"] is not None else None}
    if token is None:
        page = queries.context(identifier, **kwargs, max_objects=args.max_objects, max_characters=args.max_characters)
    else:
        initial = queries.context(identifier, **kwargs, max_objects=1, max_characters=1)
        cursor = initial.cursor
        if cursor is None or list(cursor.identifiers) != token["order"]:
            raise QueryError("cursor", "Context membership changed; restart the query")
        page = queries.continue_context(replace(cursor, offset=token["offset"]),
            max_objects=args.max_objects, max_characters=args.max_characters)
    continuation = None
    if page.cursor is not None:
        continuation = base64.b64encode(json.dumps({"version": 1, "view": queries.view.name, "id": identifier,
            "options": options, "order": page.cursor.identifiers, "offset": page.cursor.offset}, sort_keys=True).encode()).decode()
    return {"objects": [content(item) for item in page.objects], "relations": [relation(item) for item in page.relations],
            "cursor": continuation, "required_characters": page.required_characters}


def dispatch(args, stdin):
    storage = FileStorage(args.root) if args.command not in {"schema", "validate"} else None
    if args.command == "recover":
        receipt = storage.recover(rollback=True if args.rollback else False if args.complete else None)
        return {"ok": True, "status": receipt.status, "operation_id": receipt.identifier, "data": {}, "diagnostics": []}
    validator = load_catalog(args.formats)
    operations = Operations(validator, storage, profile=load_profile(args.profile, validator)) if storage is not None else None
    author = Authoring(operations) if operations is not None else None
    base = None
    if getattr(args, "base_root", None) or getattr(args, "base_commit", None):
        if not args.base_root or not args.base_commit:
            raise InputError("--base-root and --base-commit must be supplied together")
        base = exported_base(validator, args.base_root, args.base_commit)
    if args.command == "schema":
        names = [args.format] if args.format else sorted(validator.catalog.schemas)
        if any(name not in validator.catalog.schemas for name in names):
            raise InputError("Unknown schema format")
        return {"ok": True, "data": {name: schema_part(validator.catalog.schemas[name].root) for name in names}, "diagnostics": []}
    if args.command == "validate":
        path = Path(args.file)
        parsed = Parser(Lexer()).parse_document(Source(str(path), path.read_text(encoding="utf-8")))
        result = parsed
        if parsed.ok:
            result = (DeltaCompiler().compile(args.delta_feature, [DocumentInput(path.name, parsed.tree)])
                      if args.delta_feature else validator.validate(parsed.tree))
        return {"ok": result.ok, "data": {}, "diagnostics": [diagnostic(item) for item in result.diagnostics]}
    if args.command == "new":
        return operation(author.create_feature(args.operation_id, args.feature, part_input(read_json(args.input, stdin)), route=args.route, base=base))
    if args.command == "create":
        return operation(author.create_material(args.operation_id, args.feature, args.kind, part_input(read_json(args.input, stdin)), base=base))
    if args.command == "delta":
        return operation(author.delta(args.operation_id, args.feature, change_inputs(read_json(args.input, stdin)), base=base))
    if args.command == "refresh":
        new_base = exported_base(validator, args.new_base_root, args.new_base_commit)
        return operation(author.refresh(args.operation_id, args.feature, base=base, new_base=new_base, reviewed=args.reviewed))
    if args.command == "id":
        return {"ok": True, "data": {"ids": author.identifiers(args.count), "reserved": False}, "diagnostics": []}
    if args.command == "check":
        return operation(operations.check(args.feature, Event(args.event), base=base))
    if args.command == "transition":
        request = TransitionRequest(Event(args.event), args.confirmed)
        main = exported_main(args.reopen_main_root) if args.reopen_main_root else None
        result = (operations.prepare if args.dry_run else operations.execute)(
            args.operation_id, args.feature, request, base=base, reopen_main=main)
        return operation(result, args.dry_run)
    if args.view == "feature" and not args.feature:
        raise InputError("--view feature requires --feature")
    feature = args.feature if args.view != "main" else None
    loaded = operations.load(feature, base=base)
    if not loaded.ok:
        return {"ok": False, "data": {}, "diagnostics": [diagnostic(item) for item in loaded.diagnostics]}
    view = "main"
    if feature:
        spec_path = operations.layout.active + "/" + feature + "/" + operations.layout.spec
        view = next(item.identifier for item in loaded.workspace.views["main"].objects.values()
                    if item.document.path == spec_path and item.is_document)
    queries = WorkspaceQueries(loaded.workspace, view)
    if args.command == "get":
        item = queries.get(args.id, include_removed=args.include_removed)
        return item.text if args.text else {"ok": True, "data": content(item), "diagnostics": []}
    if args.command == "search":
        page = queries.search(args.query, formats=set(args.format) if args.format else None,
            parts=set(args.part) if args.part else None, limit=args.limit, offset=args.offset)
        data = {"items": [{**node(item.object), "reference": operations.serializer.reference(item.reference), "snippet": item.snippet} for item in page.items],
                "next_offset": page.next_offset}
    elif args.command == "relations":
        data = [relation(item) for item in queries.relations(args.id, direction=args.direction,
            properties=set(args.property) if args.property else None, include_removed=args.include_removed)]
    elif args.command == "context":
        data = context_page(queries, args)
    else:
        data = {"nodes": [node(item) for item in queries.view.live.values()],
                "relations": [relation(item) for item in queries.view.relations if not item.source.removed and not item.target.removed]}
    return {"ok": True, "data": data, "diagnostics": []}


def main(argv=None, *, stdin=None, stdout=None):
    stdout = stdout or sys.stdout
    try:
        args = arguments().parse_args(argv)
        result = dispatch(args, stdin or sys.stdin)
    except (InputError, StorageError, InvalidDocuments, QueryError, OSError, UnicodeError) as error:
        if isinstance(error, InvalidDocuments):
            diagnostics = [diagnostic(item) for item in error.diagnostics]
        elif isinstance(error, QueryError):
            diagnostics = [diagnostic(error.diagnostic)]
        else:
            diagnostics = [{"code": error.code if isinstance(error, StorageError) else "cli.input", "message": str(error)}]
        result = {"ok": False, "data": {}, "diagnostics": diagnostics}
    stdout.write(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
    stdout.write("\n")
    return 0 if isinstance(result, str) or result["ok"] else 1
