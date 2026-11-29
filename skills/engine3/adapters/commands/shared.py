"""Общий контекст команд и группировка справки без изменения имён команд."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from textwrap import fill
from typing import Callable, NoReturn, Protocol, TextIO

from ...core.formats import DocumentValidator
from ...operations import AuthoringOperations, StoragePort, WorkspaceOperations
from ..inputs import CliInputError
from ..bootstrap import BootstrapPackage


class CliArguments(argparse.ArgumentParser):
    """Передать ошибки аргументов в JSON-границу cli.main вместо выхода argparse."""

    def error(self, message: str) -> NoReturn:
        """Поднять CliInputError; формат и код завершения определит точка входа."""
        raise CliInputError(message)


@dataclass(frozen=True)
class CliCommandContext:
    """Зависимости одного запуска; состав выбирается группой команды.

    Поля:
        storage — порт восстановления без Registry.
        validator — проверка форматов.
        operations — операции workspace.
        authoring — создание материалов и подготовка delta.

    Неиспользуемые поля равны None.
    Контекст не хранится между запусками и не содержит состояния применения.
    """

    storage: StoragePort | None = None
    validator: DocumentValidator | None = None
    operations: WorkspaceOperations | None = None
    authoring: AuthoringOperations | None = None
    configuration: dict[str, object] | None = None
    bootstrap: BootstrapPackage | None = None


class CliSubparsers(Protocol):
    """Нужная группе часть публичного интерфейса каталога команд argparse."""

    def add_parser(self, name: str, *, description: str) -> CliArguments:
        """Создать парсер команды с заданным описанием."""
        ...


CliHandler = Callable[[argparse.Namespace, TextIO, CliCommandContext], dict[str, object] | str]


class CliCommandGroup:
    """Раздел справки и общий способ загрузки зависимостей его обработчиков."""

    def __init__(self, commands: CliSubparsers, title: str, resource: str) -> None:
        """Связать раздел справки с каталогом subparser и ресурсами обработчиков.

        Параметры:
            commands — общий плоский набор команд argparse.
            title — заголовок раздела справки.
            resource — catalog/workspace/storage для command_context.

        entries хранит имена и краткие описания команд.
        """
        self.commands, self.title, self.resource = commands, title, resource
        self.entries: list[tuple[str, str]] = []

    def add_parser(self, name: str, *, help: str, handler: CliHandler,
                   preflight: Callable[[argparse.Namespace], None] | None = None) -> CliArguments:
        """Зарегистрировать команду и её callback(args, stdin, CliCommandContext).

        Параметры:
            name — имя команды.
            help — краткое описание в общей и собственной справке.
            handler — callback(args, stdin, CliCommandContext).
            preflight — необязательная проверка аргументов до чтения файлов.

        resource наследуется от группы.
        """
        # Без help у subparser argparse не создаёт второй плоский список.
        parser = self.commands.add_parser(name, description=help)
        parser.set_defaults(handler=handler, resource=self.resource, preflight=preflight)

        self.entries.append((name, help))

        return parser

    def format_help(self) -> str:
        """Сформировать раздел общей справки, сохраняя порядок регистрации команд."""
        rows = [self.title + ":"]

        for name, description in self.entries:
            rows.append(fill(description, width=88, initial_indent=f"  {name:<14}", subsequent_indent=" " * 16))

        return "\n".join(rows)


def feature_argument(parser: argparse.ArgumentParser, *, required: bool = False) -> None:
    """Одинаковый выбор фичи во всех командах, работающих со slug."""
    parser.add_argument("--feature", required=required, metavar="SLUG", help="Feature folder name (slug)")


def target_argument(parser: argparse.ArgumentParser) -> None:
    """Позволить явно выбрать экспорт вместо сохранённого входа фичи."""
    parser.add_argument("--target-main-root",
                        help="Use an export of target specs/main before this feature")
