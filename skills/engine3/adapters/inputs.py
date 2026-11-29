"""Адаптеры Registry, JSON-входов и экспортированного агентом Git-состояния."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Callable, cast, TextIO, TypedDict

from ..core.formats import DocumentValidator, FormatLoader, SchemaCompiler
from ..core.models.common import Source
from ..core.models.common.builtins import ChangeKind
from ..core.models.formats import PartInput
from ..core.models.profiles import Profile
from ..core.models.syntax import (
    AtomSyntax, ReferenceSyntax, StringSyntax, SymbolSyntax, ValueSyntax,
)
from ..core.syntax import Lexer, Parser
from ..operations import OperationError
from ..operations.models.errors import OperationDiagnosticsError
from ..operations.models.requests import (
    AddDeltaInput, DeltaChangeInput, DropDeltaInput, ModifyDeltaInput, MoveDeltaInput, RemoveDeltaInput,
)
from ..operations.ports import FileImage
from .filesystem import FileStorage


def load_profile(path: str | Path, validator: DocumentValidator) -> Profile:
    """Загрузить единственный явно выбранный профиль пресета."""
    from ..core.profiles import ProfileLoader

    path = Path(path)
    try:
        result = ProfileLoader(validator.catalog).parse(Source(str(path), Path(path).read_text(encoding="utf-8")))
    except (OSError, UnicodeError) as error:
        raise CliInputError(f"Cannot read profile: {error}") from error

    if result.profile is None or result.diagnostics:
        raise OperationDiagnosticsError(result.diagnostics)

    return result.profile


class DeltaJsonInput(TypedDict, total=False):
    """Форма записи после проверки JSON в change_inputs.

    Обязательные change/path проверяются перед приведением типа.
    Остальные поля зависят от вида действия. Содержимое data разбирается
    отдельным декодером PartInput.
    """

    # Вид действия: ADDED, MODIFIED, MOVE или REMOVED.
    change: str
    # Путь документа результата относительно main.
    path: str
    # Необязательные ограничения формата и роли.
    format: str | None
    label: str | None
    # Идентификаторы цели и ближайшего адресуемого родителя.
    id: str | None
    parent: str | None
    # Пока неизвестные содержательные данные; проверяются part_input.
    data: object


class CliInputError(ValueError):
    """Ошибка аргументов или внешних данных, которую CLI превращает в JSON-ответ."""

    pass


def read_authoring(path: str | Path, stdin: TextIO) -> tuple[Source, bool]:
    """Обычный Markdown начинается с заголовка, JSON сохраняет прежний вход."""
    try:
        text = stdin.read() if path == "-" else Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as error:
        raise CliInputError(f"Cannot read input: {error}") from error
    source = Source("<stdin>" if path == "-" else str(path), text)
    return source, source.text.lstrip().startswith("#")


def decode_json(source: Source) -> object:
    try:
        return json.loads(source.text)
    except ValueError as error:
        raise CliInputError(f"Cannot read JSON input: {error}") from error


def part_input(data: object) -> PartInput:
    """Проверить неизвестный JSON и преобразовать его в дерево PartInput.

    Строки становятся StringSyntax; явные объекты symbol/ref сохраняют
    соответствующий вид значения. Дочерние части проверяются рекурсивно.
    """
    if not isinstance(data, dict) or set(data) - {"label", "title", "body", "properties", "children"}:
        raise CliInputError("Part input accepts label, title, body, properties and children")

    if not isinstance(data.get("label"), str) or not isinstance(data.get("body", ""), str):
        raise CliInputError("A part requires a string label and string body")

    if data.get("title") is not None and not isinstance(data["title"], str):
        raise CliInputError("title must be a string")

    properties, children = data.get("properties", {}), data.get("children", [])

    if not isinstance(properties, dict) or not all(isinstance(key, str) for key in properties) or not isinstance(children, list):
        raise CliInputError("properties must be an object and children a list")

    def atom(item: object) -> AtomSyntax:
        if isinstance(item, str):
            return StringSyntax(item)

        if isinstance(item, dict) and set(item) == {"symbol"} and isinstance(item["symbol"], str):
            return SymbolSyntax(item["symbol"])

        if (isinstance(item, dict) and set(item) <= {"ref", "label"} and isinstance(item.get("ref"), str)
                and isinstance(item.get("label", "reference"), str)):
            return ReferenceSyntax(item.get("label", "reference"), item["ref"])

        raise CliInputError("Values are strings, {symbol: name}, {ref: ID, label: title}, or nonempty lists of these")

    converted = {}

    for key, item in properties.items():
        items = item if isinstance(item, list) else [item]

        if not items:
            raise CliInputError("Empty value lists are not written")

        converted[key] = ValueSyntax([atom(value) for value in items])

    return PartInput(data["label"], data.get("title"), converted, data.get("body", ""), [part_input(child) for child in children])


def added_change(item: DeltaJsonInput, part: PartInput | None) -> AddDeltaInput:
    if item.get("id") is not None:
        raise OperationError("author.input", "ADDED receives its ID from the engine")

    if part is None:
        raise OperationError("author.input", "ADDED/MODIFIED requires part data")

    format_name = item.get("format")

    if not format_name:
        raise OperationError("author.format", "ADDED requires a knowledge format")

    label = item.get("label", part.label)

    if label is None:
        raise OperationError("author.format", "An identifiable label is required")

    return AddDeltaInput(item["path"], format_name, part, label, item.get("parent"))


def modified_change(item: DeltaJsonInput, part: PartInput | None) -> ModifyDeltaInput:
    identifier = item.get("id")

    if not identifier:
        raise OperationError("author.input", "An existing-object change requires an ID")

    if part is None:
        raise OperationError("author.input", "ADDED/MODIFIED requires part data")

    return ModifyDeltaInput(item.get("path"), identifier, part, item.get("parent"), item.get("format"))


def minimal_change(
    kind: type[MoveDeltaInput] | type[RemoveDeltaInput],
    item: DeltaJsonInput,
    part: PartInput | None,
) -> MoveDeltaInput | RemoveDeltaInput:
    if part is not None:
        raise OperationError("author.input", "MOVE/REMOVED cannot copy ordinary content")

    identifier = item.get("id")

    if not identifier:
        raise OperationError("author.input", "An existing-object change requires an ID")

    return kind(item.get("path"), identifier, item.get("parent"), item.get("format"))


CHANGE_INPUTS: dict[str, Callable[[DeltaJsonInput, PartInput | None], DeltaChangeInput]] = {
    ChangeKind.ADDED: added_change,
    ChangeKind.MODIFIED: modified_change,
    ChangeKind.MOVE: lambda item, part: minimal_change(MoveDeltaInput, item, part),
    ChangeKind.REMOVED: lambda item, part: minimal_change(RemoveDeltaInput, item, part),
}


def change_inputs(data: object) -> list[DeltaChangeInput]:
    """Проверить форму JSON-записей и выбрать типизированный вариант действия."""
    if not isinstance(data, list):
        raise CliInputError("Delta input must be a list of change objects")

    result: list[DeltaChangeInput] = []

    for item in data:
        if not isinstance(item, dict) or set(item) - {"change", "path", "format", "label", "data", "id", "parent"}:
            raise CliInputError("Change accepts change, path, format, label, data, id and parent")

        if not isinstance(item.get("change"), str):
            raise CliInputError("Change requires a string change")

        for name in ("path", "format", "label", "id", "parent"):
            if item.get(name) is not None and not isinstance(item[name], str):
                raise CliInputError(f"{name} must be a string")

        if item["change"] == "DROP":
            if set(item) != {"change", "id"} or not item.get("id"):
                raise CliInputError("DROP requires only the ID of an existing delta record")
            result.append(DropDeltaInput(item["id"]))
            continue

        if item["change"] == ChangeKind.ADDED and not isinstance(item.get("path"), str):
            raise CliInputError("ADDED requires a path")

        # Форма и строковые поля проверены выше; содержимое проверяем отдельно.
        checked = cast(DeltaJsonInput, item)
        part = part_input(checked["data"]) if checked.get("data") is not None else None
        decoder = CHANGE_INPUTS.get(item["change"])

        if decoder is None:
            raise OperationError("author.change", "Unknown delta action")

        result.append(decoder(checked, part))

    return result


def load_catalog(directory: str | Path | tuple[Path, ...]) -> DocumentValidator:
    """Прочитать блоки lightspec из каталога и совместно скомпилировать схемы."""
    parser = Parser(Lexer())
    definitions = []

    directories = directory if isinstance(directory, tuple) else (Path(directory),)
    paths = []
    for folder in directories:
        if not folder.is_dir():
            raise CliInputError(f"Formats directory does not exist: {folder}")
        paths.extend(sorted(folder.glob("*.md")))

    for path in paths:
        source = Source(str(path), path.read_text(encoding="utf-8"))

        if not any(re.fullmatch(r"(?:`{3,}|~{3,})[ \t]*lightspec[ \t]*", line) for line in source.text.splitlines()):
            continue

        loaded = FormatLoader(parser).parse(source)

        if loaded.tree is None or loaded.diagnostics:
            raise OperationDiagnosticsError(loaded.diagnostics)

        definitions.append(loaded.tree)

    if not definitions:
        raise CliInputError("No lightspec Registry definitions found in the formats directory")

    compiled = SchemaCompiler().compile(definitions)

    if compiled.catalog is None or compiled.diagnostics:
        raise OperationDiagnosticsError(compiled.diagnostics)

    return DocumentValidator(compiled.catalog)


def exported_main(root: str | Path) -> dict[str, FileImage]:
    """Загрузить экспортированный main с путями относительно его каталога."""
    root = Path(root)
    if not root.is_dir():
        raise CliInputError("--target-main-root requires an existing directory containing exported main knowledge")
    if (root / "specs/main").is_dir() or (root / ".git").exists():
        raise CliInputError("--target-main-root accepts the exported specs/main directory, not a project root")
    scopes = tuple(sorted(item.name for item in root.iterdir()))
    return dict(FileStorage(root).read_tree(scopes).files) if scopes else {}
