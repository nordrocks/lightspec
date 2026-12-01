"""Точка входа CLI: группы команд, зависимости одного запуска и граница ошибок."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence, TextIO
from uuid import uuid4

from ..core.workspace import QueryError
from ..operations import OperationError, StorageError
from ..operations.models.errors import OperationDiagnosticsError
from .assembly import assemble_workspace
from .commands import authoring, formats, process, queries, recovery
from .commands.shared import CliArguments, CliCommandContext, CliCommandGroup, CliHandler
from .configuration import read_configuration
from .bootstrap import load_bootstrap
from .filesystem import FileStorage
from .inputs import CliInputError, exported_main
from .output import diagnostic


# Группы меняют только организацию кода/справки; команды остаются плоскими.
GROUPS = (
    ("Formats", formats, "catalog"),
    ("Authoring", authoring, "workspace"),
    ("Process", process, "workspace"),
    ("Queries", queries, "workspace"),
    ("Recovery", recovery, "storage"),
)


def arguments() -> CliArguments:
    """Построить плоский CLI и сгруппированную справку.

    Глобальные параметры идут до имени команды:
        --root — рабочий проект.
        --config — конфигурация с единственным пресетом проекта.

    Группы регистрируют свои аргументы и handler/resource/preflight,
    но не загружают файлы и не выполняют операции на этом этапе.
    """
    parser = CliArguments(prog="lightspec", description="engine3: schemas, documents, queries and journaled SDD operations",
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="Workspace root; no Git commands are run")
    parser.add_argument("--config", help="Project configuration; defaults to <root>/lightspec.json")

    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    groups = []

    for title, module, resource in GROUPS:
        group = CliCommandGroup(commands, title, resource)
        module.register(group)
        groups.append(group)

    parser.epilog = "\n\n".join(group.format_help() for group in groups)

    return parser


def command_context(args: argparse.Namespace) -> CliCommandContext:
    """Подготовить зависимости одного запуска по args.resource.

    Виды ресурсов:
        storage — FileStorage для recover.
        catalog — скомпилированный validator для schema/validate.
        workspace — storage, validator, выбранный T и WorkspaceOperations.

    Каталог, расширения и профиль загружаются из одного пресета для всех команд.
    Экспорт T читается в память, Git здесь не вызывается.

    Сохранённый вход фичи читается вместе со снимком проекта.
    Ошибки чтения обрабатываются в main.
    """
    configuration = read_configuration(args.root, args.config)
    package = load_bootstrap(configuration)
    validator, profile = package.validator, package.profile
    settings = configuration.describe()
    storage = None if args.resource == "catalog" else FileStorage(args.root)

    if args.resource == "storage":
        return CliCommandContext(storage=storage, configuration=settings, bootstrap=package)

    if args.resource == "catalog":
        return CliCommandContext(validator=validator, configuration=settings, bootstrap=package)

    target_root = getattr(args, "target_main_root", None)
    target = exported_main(target_root) if target_root is not None else None

    assert storage is not None  # Для workspace хранилище уже создано выше.
    feature = getattr(args, "feature", None) if getattr(args, "view", None) != "main" else None
    operations, authoring_service = assemble_workspace(
        validator, storage, profile=profile, target_main=target, target_feature=feature)

    return CliCommandContext(storage, validator, operations, authoring_service, settings, package)


def dispatch(args: argparse.Namespace, stdin: TextIO) -> dict[str, object] | str:
    """Проверить preflight, загрузить контекст и вызвать обработчик команды.

    Возвращает JSON-совместимый результат либо полный Markdown get;
    не печатает ответ и не перехватывает диагностику библиотек.
    """
    if args.preflight is not None:
        args.preflight(args)

    if hasattr(args, "operation_id") and args.operation_id is None:
        args.operation_id = uuid4().hex
    handler: CliHandler = args.handler

    return handler(args, stdin, command_context(args))


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Запустить CLI из консоли или Python с подменяемыми входом/выходом.

    Параметры:
        argv — аргументы CLI; по умолчанию sys.argv.
        stdin — вход для --input -; по умолчанию sys.stdin.
        stdout — поток ответа; по умолчанию sys.stdout.

    Печатает один JSON-ответ, кроме успешного get без --json и текстового bootstrap.
    Ошибки аргументов, файлов, схем и запросов становятся ok=False/diagnostics.
    Ответ завершается переводом строки.

    Код завершения: 0 при успехе, 1 при диагностике.
    Стандартный --help завершает разбор через SystemExit(0).
    """
    stdout = stdout or sys.stdout

    try:
        args = arguments().parse_args(argv)
        result = dispatch(args, stdin or sys.stdin)
    except (CliInputError, OperationError, StorageError, OperationDiagnosticsError, QueryError, OSError, UnicodeError) as error:
        if isinstance(error, OperationDiagnosticsError):
            diagnostics = [diagnostic(item) for item in error.diagnostics]
        elif isinstance(error, QueryError):
            diagnostics = [diagnostic(error.diagnostic)]
        else:
            diagnostics = [{"code": error.code if isinstance(error, (OperationError, StorageError)) else "cli.input", "message": str(error)}]

        result = {"ok": False, "data": {}, "diagnostics": diagnostics}

    stdout.write(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    stdout.write("\n")

    return 0 if isinstance(result, str) or result["ok"] else 1
