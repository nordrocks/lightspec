"""Просмотр состояния и проверенные переходы стадии."""

from __future__ import annotations

import argparse
from typing import TextIO

from ...core.models.process import Event, TransitionRequest
from ..output import operation
from .shared import CliCommandContext, CliCommandGroup, feature_argument, target_argument


def register(group: CliCommandGroup) -> None:
    """Объявить status и события transition.

    Аргументы transition:
        --operation-id — необязательный явный ключ повтора.
        --dry-run — подготовить полный набор без записи.

    Close использует явный, сохранённый или рабочий main до включения фичи.
    """
    status = group.add_parser("status", help="Show feature state, materials and the next transition", handler=feature_status)
    feature_argument(status, required=True)
    target_argument(status)

    transition = group.add_parser("transition", help="Validate and execute a transition; return diagnostics without writing on validation failure", handler=transition_state)
    feature_argument(transition, required=True)
    transition.add_argument("event", choices=[event.value for event in Event])
    transition.add_argument("--confirmed", action="store_true", help="Agent asserts human confirmation of this transition")
    target_argument(transition)

    transition.add_argument("--operation-id", help="Reuse this ID for an exact retry")
    transition.add_argument("--dry-run", action="store_true", help="Preview all file changes without committing")
    transition.add_argument("--details", action="store_true", help="Include the file change list and transition metadata")


def feature_status(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """Показать состояние и следующий переход без применения delta и записи."""
    operations = context.operations
    assert operations is not None

    return operation(operations.feature_status(args.feature))


def transition_state(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """transition --feature <slug> <event> --operation-id <id> [--confirmed] [--dry-run].

    Аргументы:
        slug/event — фича и событие ProcessStateMachine.
        --operation-id — ключ повтора записи.
        --confirmed — полученное подтверждение текущих материалов.
        --dry-run — полный before/after без записи.

    Сам проверяет переход и материалы; предварительный check не требуется.
    Ошибки проверки возвращаются без записи. Обычный переход обновляет материалы стадии.
    Close также записывает apply(T, D) и архивирует фичу.

    Возврат из CLOSED переносит материалы в активные, сохраняя рабочий main
    и не требуя применимой delta.

    Dry-run возвращает prepared; обычный запуск фиксирует набор через filetx.
    """
    operations = context.operations
    assert operations is not None
    run = operations.prepare if args.dry_run else operations.execute

    return operation(run(args.operation_id, args.feature, TransitionRequest(Event(args.event), args.confirmed)),
                     args.dry_run, details=args.details)
