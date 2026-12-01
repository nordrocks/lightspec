"""Создание spec, plan/testrun, delta и выдача ID через AuthoringOperations."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TextIO

from ...core.models.common.builtins import Route
from ...core.models.formats import PartInput
from ...operations.markdown import material_input
from ..inputs import CliInputError, change_inputs, decode_json, part_input, read_authoring
from ..output import operation
from .shared import CliCommandContext, CliCommandGroup, feature_argument, target_argument


def register(group: CliCommandGroup) -> None:
    """Зарегистрировать new/create/delta/id без изменения их плоского синтаксиса.

    Общие аргументы записывающих команд:
        --input — Markdown, JSON или - для stdin.
        --operation-id — необязательный явный ключ повтора.
        --target-main-root — новый экспорт вместо сохранённого входа.

    id не создаёт файлового набора и не принимает operation-id.
    """
    new = group.add_parser("new", help="Create a DRAFT feature and issue its stable ID", handler=create_feature)
    new.add_argument("--route", choices=tuple(route.value for route in Route), default=Route.FULL.value)

    create = group.add_parser("create", help="Create a document skeleton with guidance from its effective format", handler=create_material)
    create.add_argument("kind", help="Document format from bootstrap")
    create.add_argument("--path", help="New document path relative to specs/main")
    create.add_argument("--title", help="Document title")
    new.add_argument("--title", help="Feature title")

    delta = group.add_parser("delta", help="Compile all feature .edit documents into compact changes", handler=create_delta)
    markdown_options = delta.add_mutually_exclusive_group()
    markdown_options.add_argument("--path", help="Markdown destination relative to specs/main when adding or moving a document")
    markdown_options.add_argument("--body", metavar="ID", help="Replace only this object's own body with the input text")

    for command in (new, create, delta):
        feature_argument(command, required=True)
        command.add_argument("--input", help="Optional existing content; delta without input compiles all .edit files")
        command.add_argument("--operation-id", help="Reuse this ID for an exact retry")
        target_argument(command)

    ids = group.add_parser("id", help="Issue fresh IDs without reserving them", handler=identifiers)
    ids.add_argument("--count", type=int, default=1)
    target_argument(ids)


def create_feature(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """new --feature <slug> --route full|quick --input <file|-> --operation-id <id>.

    Вход — Markdown или PartInput для spec.

    AuthoringOperations выдаёт ID, заполняет DRAFT/маршрут и создаёт активный spec
    через filetx. Занятый slug не заменяется.

    Результат: data.ids и data.path.
    Статус replayed сообщает о сохранённом committed для этого operation-id.
    """
    assert context.authoring is not None
    if args.input is None:
        assert context.operations is not None
        return operation(context.operations.editing.new(args.operation_id, args.feature, args.route, args.title))
    return operation(context.authoring.create_feature(
        args.operation_id, args.feature, read_material(args, stdin, context, "spec"), route=args.route))


def create_material(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """create --feature <slug> plan|testrun --input <file|-> --operation-id <id>.

    Вход — Markdown или PartInput нового материала. Движок выдаёт ID
    и размещает материал в папке выбранной фичи. Проверяет
    допустимость создания на текущей стадии и ссылки в view фичи.

    Существующий файл не перезаписывается этой командой.
    Результат: data.ids/path; согласования и стадию команда не меняет.
    """
    assert context.authoring is not None
    if args.input is None:
        assert context.operations is not None
        return operation(context.operations.editing.create(args.operation_id, args.feature, args.kind, args.path, args.title))
    if args.kind not in ("plan", "testrun"):
        raise CliInputError("Use create without --input for knowledge document skeletons")
    return operation(context.authoring.create_material(
        args.operation_id, args.feature, args.kind, read_material(args, stdin, context, args.kind)))


def read_material(args: argparse.Namespace, stdin: TextIO, context: CliCommandContext, kind: str) -> PartInput:
    source, markdown = read_authoring(args.input, stdin)
    if not markdown:
        return part_input(decode_json(source))
    assert context.validator is not None
    return material_input(source, context.validator.catalog, kind)


def create_delta(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """delta --feature <slug> --input <file|-> --operation-id <id>.

    Markdown-вход принимает собственный текст из get --text. Для нового
    документа укажи type и --path. В JSON используется список DeltaChangeInput:
        change — операция или DROP, path — путь документа при добавлении или переносе.
        id — ID существующей цели.
        format/label — формат и роль нового объекта.
        parent — ID ближайшего адресуемого родителя.
        data — содержимое по виду операции.

    MODIFIED передаёт полную собственную версию без независимых потомков;
    MOVE/REMOVED не передают data. Движок заполняет Source/Previous/Parent,
    заменяет черновую запись по ID и проверяет итоговый пакет. DROP убирает
    запись по ID. Запись разрешена на всех активных стадиях и не меняет стадию.

    Результат: data.ids/paths перечисляют новые ID и затронутые файлы.
    Пустые MODIFIED пропускаются. Полностью пустой результат фиксирует
    квитанцию без создания файлов delta и не отменяет старые записи.
    """
    assert context.authoring is not None  # Зависимость обязательна для этой группы команд.
    folder_input = False
    if args.input is not None and args.input != '-':
        candidate = Path(args.input)
        if not candidate.is_absolute() and not candidate.exists():
            candidate = Path(args.root) / candidate
        if candidate.suffix == '.edit' or candidate.is_dir():
            assert context.operations is not None
            folder = Path(args.root) / context.operations.layout.active / args.feature / context.operations.layout.delta
            if not candidate.resolve().is_relative_to(folder.resolve()):
                raise CliInputError('Edited documents must be inside this feature delta directory')
            folder_input = True
    if args.input is None or folder_input:
        if args.path is not None or args.body is not None:
            raise CliInputError("Document delta uses paths from .edit filenames")
        assert context.operations is not None
        return operation(context.operations.editing.compile(args.operation_id, args.feature))
    source, markdown = read_authoring(args.input, stdin)
    if not markdown and args.path is not None:
        raise CliInputError("--path is for Markdown input; specify path per record in JSON")
    return operation(context.authoring.delta(args.operation_id, args.feature,
        source if markdown or args.body is not None else change_inputs(decode_json(source)),
        path=args.path, body_id=args.body))


def identifiers(
    args: argparse.Namespace,
    stdin: TextIO,
    context: CliCommandContext,
) -> dict[str, object]:
    """id --count <N>: выдать N различных свободных ID без резервирования.

    Учитываются занятые ID знаний и объявлений материалов/операций.

    Возвращает data.ids и reserved=False, не записывает документы
    или квитанцию.

    Полученный ID занимает место лишь после добавления объекта;
    этот вызов не является подтверждением его создания.
    """
    assert context.authoring is not None  # Зависимость обязательна для этой группы команд.
    return {"ok": True, "data": {"ids": context.authoring.identifiers(args.count), "reserved": False}, "diagnostics": []}
