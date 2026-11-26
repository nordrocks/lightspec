"""Выделение inline-ссылок [подпись](doc:ID) вне ограждений и строчного кода."""

from __future__ import annotations

import re
from typing import Callable, Iterator

from ..models.common import Span
from ..models.syntax import PartSyntax, PropertySyntax, TextSyntax
from ..models.workspace import NavigationLink


def navigation_links(part: PartSyntax[PropertySyntax]) -> Iterator[NavigationLink]:
    """Найти doc-ссылки собственного тела с производной Markdown-подписью.

    Блоки кода уже выделены Lexer и пропускаются. В текстовых фрагментах
    поддерживаются экранированные/вложенные скобки и code span на одинаковых
    сериях обратных кавычек. Это распознаватель согласованной inline-записи,
    не полный разборщик CommonMark или HTML.
    """
    for fragment in part.body:
        if isinstance(fragment, TextSyntax):
            for start, label_end, end, target in _matches(fragment.text):
                span = None if fragment.span is None else Span(fragment.span.source,
                    fragment.span.start + start, fragment.span.start + end)
                yield NavigationLink(fragment.text[start + 1:label_end], target, part, span)


def doc_text(fragment: TextSyntax, label_for: Callable[[str], str | None]) -> str:
    """Заменить только подписи doc по общему распознавателю; None сохраняет ссылку.

    Локальные смещения работают и у созданных в памяти фрагментов без Span.
    Пустая подпись используется для сравнения содержания без производного текста.
    """
    text = fragment.text

    for start, label_end, end, target in reversed(list(_matches(text))):
        label = label_for(target)

        if label is not None:
            label = label.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]").replace("`", "\\`")
            text = text[:start + 1] + label + text[label_end:]

    return text


def _code_end(text: str, position: int) -> int | None:
    """Конец парного code span либо None; непарное открытие остаётся текстом."""
    match = re.match(r"`+", text[position:])
    assert match is not None  # Вызывается на открывающей обратной кавычке.
    run = match.group()
    closing = next((match for match in re.finditer(r"`+", text[position + len(run):])
                    if match.group() == run), None)

    return position + len(run) + closing.end() if closing is not None else None


def _escaped(text: str, position: int) -> bool:
    start = position

    while start and text[start - 1] == "\\":
        start -= 1

    return (position - start) % 2 == 1


def _matches(text: str) -> Iterator[tuple[int, int, int, str]]:
    """Выделить границы и ID ссылок, пропуская экранирование и строчный код.

    Два счётчика глубины позволяют пройти вложенные скобки подписи
    и адреса. Результат содержит начало ссылки, конец подписи, конец
    всей ссылки и целевой ID; смещения относятся к переданному тексту.
    """
    position = 0

    while position < len(text):
        char = text[position]

        if char == "\\":
            position += 2
            continue

        if char == "`":
            match = re.match(r"`+", text[position:])
            assert match is not None
            run = match.group()
            position = _code_end(text, position) or position + len(run)
            continue

        if char != "[":
            position += 1
            continue

        start = position
        depth = 1
        cursor = position + 1

        while cursor < len(text) and depth:
            if text[cursor] == "\\":
                cursor += 2
                continue

            if text[cursor] == "`":
                after_code = _code_end(text, cursor)

                if after_code is not None:
                    cursor = after_code
                    continue

            if text[cursor] == "[":
                depth += 1
            elif text[cursor] == "]":
                depth -= 1

            cursor += 1

        if depth or not text.startswith("(", cursor):
            position += 1
            continue

        end = cursor + 1
        depth = 1

        while end < len(text) and depth:
            if text[end] == "\\":
                end += 2
                continue

            if text[end] == "(":
                depth += 1
            elif text[end] == ")":
                depth -= 1

            end += 1

        if depth:
            position += 1
            continue

        end -= 1
        target = text[cursor + 5:end]
        # Изображение с doc-адресом не является навигационной ссылкой.
        image = start and text[start - 1] == "!" and not _escaped(text, start - 1)

        if text.startswith("(doc:", cursor) and not image:
            yield start, cursor - 1, end + 1, target

        position = end + 1
