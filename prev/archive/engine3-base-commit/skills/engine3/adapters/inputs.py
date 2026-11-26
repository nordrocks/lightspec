"""Адаптеры Registry, JSON-входов и экспортированного агентом Git-состояния."""

from pathlib import Path
import json
import re
from types import MappingProxyType

from ..core.formats import DocumentValidator, FormatLoader, SchemaCompiler
from ..core.models.common import Source
from ..core.models.delta import BaseSnapshot
from ..core.models.formats import PartInput
from ..core.models.syntax import ReferenceSyntax, StringSyntax, SymbolSyntax, ValueSyntax
from ..core.delta.applier import full_commit
from ..core.syntax import Lexer, Parser
from ..operations import ChangeInput, FileSnapshot, Operations, StorageError, WorkspaceLayout
from ..operations.loader import InvalidDocuments
from .filesystem import FileStorage


def load_profile(path, validator):
    from ..core.profiles import ProfileLoader
    try:
        result = ProfileLoader(validator.catalog).parse(Source(str(path), Path(path).read_text(encoding="utf-8")))
    except (OSError, UnicodeError) as error:
        raise InputError(f"Cannot read profile: {error}") from error
    if not result.ok:
        raise InvalidDocuments(result.diagnostics)
    return result.profile


class InputError(ValueError):
    pass


def read_json(path, stdin):
    try:
        return json.loads(stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise InputError(f"Cannot read JSON input: {error}") from error


def part_input(data):
    if not isinstance(data, dict) or set(data) - {"label", "title", "body", "properties", "children"}:
        raise InputError("Part input accepts label, title, body, properties and children")
    if not isinstance(data.get("label"), str) or not isinstance(data.get("body", ""), str):
        raise InputError("A part requires a string label and string body")
    if data.get("title") is not None and not isinstance(data["title"], str):
        raise InputError("title must be a string")
    properties, children = data.get("properties", {}), data.get("children", [])
    if not isinstance(properties, dict) or not all(isinstance(key, str) for key in properties) or not isinstance(children, list):
        raise InputError("properties must be an object and children a list")

    def atom(item):
        if isinstance(item, str):
            return StringSyntax(item)
        if isinstance(item, dict) and set(item) == {"symbol"} and isinstance(item["symbol"], str):
            return SymbolSyntax(item["symbol"])
        if (isinstance(item, dict) and set(item) <= {"ref", "label"} and isinstance(item.get("ref"), str)
                and isinstance(item.get("label", "reference"), str)):
            return ReferenceSyntax(item.get("label", "reference"), item["ref"])
        raise InputError("Values are strings, {symbol: name}, {ref: ID, label: title}, or nonempty lists of these")

    converted = {}
    for key, item in properties.items():
        items = item if isinstance(item, list) else [item]
        if not items:
            raise InputError("Empty value lists are not written")
        converted[key] = ValueSyntax([atom(value) for value in items])
    return PartInput(data["label"], data.get("title"), converted, data.get("body", ""), [part_input(child) for child in children])


def change_inputs(data):
    if not isinstance(data, list):
        raise InputError("Delta input must be a list of change objects")
    result = []
    for item in data:
        if not isinstance(item, dict) or set(item) - {"change", "path", "format", "label", "data", "id", "parent"}:
            raise InputError("Change accepts change, path, format, label, data, id and parent")
        for name in ("change", "path"):
            if not isinstance(item.get(name), str):
                raise InputError(f"Change requires a string {name}")
        for name in ("format", "label", "id", "parent"):
            if item.get(name) is not None and not isinstance(item[name], str):
                raise InputError(f"{name} must be a string")
        part = part_input(item["data"]) if item.get("data") is not None else None
        result.append(ChangeInput(item["change"], item["path"], item.get("format"),
            item.get("label", part.label if part else "Header"), part, item.get("id"), item.get("parent")))
    return result


def load_catalog(directory):
    parser = Parser(Lexer())
    definitions = []
    for path in sorted(Path(directory).glob("*.md")):
        source = Source(str(path), path.read_text(encoding="utf-8"))
        if not any(re.fullmatch(r"(?:`{3,}|~{3,})[ \t]*lightspec[ \t]*", line) for line in source.text.splitlines()):
            continue
        loaded = FormatLoader(parser).parse(source)
        if not loaded.ok:
            raise InvalidDocuments(loaded.diagnostics)
        definitions.append(loaded.tree)
    if not definitions:
        raise InputError("No lightspec Registry definitions found in the formats directory")
    compiled = SchemaCompiler().compile(definitions)
    if not compiled.ok:
        raise InvalidDocuments(compiled.diagnostics)
    return DocumentValidator(compiled.catalog)


class ExportedFiles:
    """Чтение подготовленного экспорта без lock/journal и без записи в него.

    Соответствие экспортированных деревьев SHA и отсутствие параллельной
    правки экспорта обеспечивает агент. Git адаптером не вызывается.
    """

    def __init__(self, root):
        self.reader = FileStorage(root)

    def snapshot(self, scopes):
        return FileSnapshot(scopes, MappingProxyType(self.reader._scan(scopes)))

    def replay(self, identifier, intent):
        raise StorageError("storage.read_only", "An exported base is read-only")

    def commit(self, transaction):
        raise StorageError("storage.read_only", "An exported base is read-only")

    def recover(self, *, rollback=None):
        raise StorageError("storage.read_only", "An exported base is read-only")


def exported_base(validator, root, commit):
    if not full_commit(commit):
        raise InputError("A full 40- or 64-character lowercase base commit is required")
    loaded = Operations(validator, ExportedFiles(root)).load()
    if not loaded.ok:
        raise InvalidDocuments(loaded.diagnostics)
    return BaseSnapshot(loaded.workspace.views["main"], commit)


def exported_main(root):
    layout = WorkspaceLayout()
    snapshot = ExportedFiles(root).snapshot((layout.main,))
    return {path[len(layout.main) + 1:]: image for path, image in snapshot.files.items() if path.startswith(layout.main + "/")}
