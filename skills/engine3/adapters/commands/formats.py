"""Просмотр Registry, проверка документа и записанных знаний."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TextIO

from ...core.delta import DeltaCompiler
from ...core.models.common import Source
from ...core.models.delta import DeltaCompileResult
from ...core.models.formats import ValidationResult
from ...core.models.syntax import DocumentSyntax, ParseResult
from ...core.models.workspace import DocumentInput
from ...core.syntax import Lexer, Parser
from ..inputs import CliInputError
from ..output import diagnostic, operation, schema_part
from .shared import CliCommandContext, CliCommandGroup


def register(group: CliCommandGroup) -> None:
    """Объявить просмотр схем и два режима validate.

    schema — необязательное имя формата.
    validate — путь к одному файлу.
    --delta-feature — переключение на матрицу delta.
    """
    bootstrap = group.add_parser("bootstrap", help="Read effective formats, examples and the preset profile", handler=inspect_bootstrap)
    bootstrap.add_argument("--json", action="store_true", help="Return the versioned bootstrap envelope")
    schema = group.add_parser("schema", help="Inspect the compiled Registry", handler=inspect_schema)
    schema.add_argument("format", nargs="?")
    schema.add_argument("--text", action="store_true", help="Read the selected format's Registry and authoring guidance")
    group.add_parser("config", help="Show the resolved project configuration and format locations", handler=inspect_configuration)

    validate = group.add_parser("validate", help="Validate a document or the recorded workspace", handler=validate_file,
                                preflight=validate_arguments)
    validate.add_argument("file", nargs="?")
    validate.add_argument("--workspace", action="store_true", help="Validate recorded knowledge, IDs and references")
    validate.add_argument("--delta-feature", help="Validate as delta belonging to this spec ID")


def validate_arguments(args: argparse.Namespace) -> None:
    """Выбрать ровно одну область проверки до загрузки проекта."""
    if args.workspace:
        if args.file is not None or args.delta_feature is not None:
            raise CliInputError("validate --workspace does not accept a file or --delta-feature")
        args.resource = "workspace"
    elif not args.file:
        raise CliInputError("validate requires a file or --workspace")


def inspect_schema(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object] | str:
    """schema [format]: вернуть описание одного формата либо всего каталога.

    JSON data содержит деревья объявлений, разрешённые типы, enum,
    count/body/when. Неизвестное имя — ошибка ввода.

    Файлы проекта и delta не загружаются. Профиль загружен общим контекстом.
    Документы не изменяются.
    """
    assert context.validator is not None  # Зависимость обязательна для этой группы команд.
    names = [args.format] if args.format else sorted(context.validator.catalog.schemas)

    if any(name not in context.validator.catalog.schemas for name in names):
        raise CliInputError("Unknown schema format")

    if args.text:
        if not args.format:
            raise CliInputError("schema --text requires one format")
        assert context.bootstrap is not None
        return context.bootstrap.descriptions[args.format]

    return {"ok": True, "data": {name: schema_part(context.validator.catalog.schemas[name].root) for name in names}, "diagnostics": []}


def inspect_bootstrap(args: argparse.Namespace, stdin: TextIO,
                      context: CliCommandContext) -> dict[str, object] | str:
    assert context.bootstrap is not None
    if args.json:
        return {"ok": True, "data": context.bootstrap.data(), "diagnostics": []}
    return context.bootstrap.markdown


def inspect_configuration(args: argparse.Namespace, stdin: TextIO,
                          context: CliCommandContext) -> dict[str, object]:
    return {"ok": True, "data": context.configuration or {}, "diagnostics": []}


def validate_file(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """validate <file.md> [--delta-feature <spec-id>]: проверить один файл.

    Без флага — форма полного документа по Registry.
    --delta-feature — служебная матрица сырых записей указанной фичи.

    Проверка не применяет delta, не разрешает цели ссылок в workspace
    и не сверяет Previous с T.

    Возвращает ok/diagnostics с позициями ошибок.
    Файлы не записываются; переход не согласуется.
    """
    assert context.validator is not None  # Зависимость обязательна для этой группы команд.
    if args.workspace:
        assert context.operations is not None
        return operation(context.operations.validate_workspace())

    path = Path(args.file)
    parsed = Parser(Lexer()).parse_document(Source(str(path), path.read_text(encoding="utf-8")))

    result: ParseResult[DocumentSyntax] | DeltaCompileResult | ValidationResult = parsed

    if parsed.tree is not None and not parsed.diagnostics:
        result = (DeltaCompiler().compile(args.delta_feature, [DocumentInput(path.name, parsed.tree)])
                  if args.delta_feature else context.validator.validate(parsed.tree))

    return {"ok": result.ok, "data": {}, "diagnostics": [diagnostic(item) for item in result.diagnostics]}
