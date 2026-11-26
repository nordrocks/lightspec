"""Восстановление через filetx после общей загрузки конфигурации движка."""

from __future__ import annotations

import argparse
from typing import TextIO

from .shared import CliCommandContext, CliCommandGroup


def register(group: CliCommandGroup) -> None:
    """Объявить recover с необязательным взаимоисключающим выбором направления."""
    recover = group.add_parser("recover", help="Complete or roll back the unfinished file operation", handler=recover_files)

    directions = recover.add_mutually_exclusive_group()
    directions.add_argument("--rollback", action="store_true")
    directions.add_argument("--complete", action="store_true")


def recover_files(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """recover [--complete|--rollback]: восстановить незавершённую файловую запись.

    Направление:
        без флагов — продолжить сохранённое направление.
        --complete — завершить запись.
        --rollback — восстановить прежние байты.

    Используется журнал .lightspec в --root. Git не вызывается.
    Изменившиеся сторонние файлы защищены проверками filetx.

    Operation-id берётся из журнала.
    Результат: operation_id и итоговый status квитанции.
    """
    assert context.storage is not None  # Зависимость обязательна для этой группы команд.
    receipt = context.storage.recover(rollback=True if args.rollback else False if args.complete else None)

    return {"ok": True, "status": receipt.status, "operation_id": receipt.identifier, "data": {}, "diagnostics": []}
