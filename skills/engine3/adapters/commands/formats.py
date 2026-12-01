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
from ..output import diagnostic, operation
from .shared import CliCommandContext, CliCommandGroup


def register(group: CliCommandGroup) -> None:
    """Зарегистрировать bootstrap и необязательные диагностические проверки."""
    bootstrap = group.add_parser("bootstrap", help="Read format purposes, boundaries and authoring prose", handler=inspect_bootstrap)
    bootstrap.add_argument("--json", action="store_true", help="Return the versioned bootstrap envelope")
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


def inspect_bootstrap(args: argparse.Namespace, stdin: TextIO,
                      context: CliCommandContext) -> dict[str, object] | str:
    assert context.bootstrap is not None
    if args.json:
        return {"ok": True, "data": context.bootstrap.data(), "diagnostics": []}
    return context.bootstrap.markdown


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
