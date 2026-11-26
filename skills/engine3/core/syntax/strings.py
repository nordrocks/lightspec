"""Общие правила строк в кавычках для лексера и сериализатора.

Экранирование совместимо с JSON. Здесь обрабатывается только строковый
литерал; полноценный разбор JSON и нормализация содержимого не выполняются.
"""

from __future__ import annotations

import re


_SPECIAL = re.compile(r'["\\\x00-\x1f]')
_HEX4 = re.compile(r"[0-9a-fA-F]{4}")
_NEEDS_QUOTING = re.compile(r'["\\\x00-\x1f\ud800-\udfff]')
_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f",
            "n": "\n", "r": "\r", "t": "\t"}
_QUOTED = {value: "\\" + key for key, value in _ESCAPES.items() if key != "/"}


class StringLiteralError(ValueError):
    """Ошибка литерала с абсолютным offset для преобразования в Diagnostic.

    Неверный входной диапазон — обычный ValueError; ошибка внутри
    начавшегося строкового литерала — StringLiteralError.
    """

    def __init__(self, message: str, offset: int) -> None:
        super().__init__(message)
        self.offset = offset


def read_string(text: str, start: int = 0, end: int | None = None) -> tuple[str, int]:
    """Декодировать один литерал; вернуть текст и абсолютную позицию за кавычкой.

    Например, read_string('x "аб" tail', 2) == ("аб", 6). Хвост не обязан
    быть строкой и здесь не потребляется. end ограничивает сканирование
    текущей служебной строкой, не позволяя захватить следующий заголовок.
    Экранирование совместимо со строками JSON, без разбора JSON-документа.
    """
    end = len(text) if end is None else end

    if not 0 <= start < end <= len(text) or text[start] != '"':
        raise ValueError("Expected a quoted string at the supplied source range")

    position = start + 1
    parts: list[str] = []

    while True:
        # Обычный текст забирается целым фрагментом: посимвольная обработка
        # нужна только для кавычек, управляющих символов и escape-последовательностей.
        special = _SPECIAL.search(text, position, end)

        if special is None:
            raise StringLiteralError("Unterminated string literal", start)

        offset = special.start()
        char = text[offset]

        if char == '"':
            if not parts:
                return text[position:offset], offset + 1

            parts.append(text[position:offset])

            return "".join(parts), offset + 1

        if char != "\\":
            raise StringLiteralError("Unescaped control character in string", offset)

        parts.append(text[position:offset])

        if offset + 1 >= end:
            raise StringLiteralError("Unterminated string literal", start)

        escape = text[offset + 1]
        position = offset + 2

        if escape in _ESCAPES:
            parts.append(_ESCAPES[escape])
        elif escape == "u":
            digits = text[position:min(position + 4, end)]

            if _HEX4.fullmatch(digits) is None:
                raise StringLiteralError("Expected four hexadecimal digits after \\u", offset + 1)

            point = int(digits, 16)
            position += 4

            # Пара UTF-16-суррогатов даёт один Unicode-символ. Непарный
            # суррогат сохраняется, как в стандартном строковом декодере JSON.
            if 0xD800 <= point <= 0xDBFF and text.startswith("\\u", position, end):
                low_digits = text[position + 2:min(position + 6, end)]

                if _HEX4.fullmatch(low_digits) is not None:
                    low = int(low_digits, 16)

                    if 0xDC00 <= low <= 0xDFFF:
                        point = 0x10000 + ((point - 0xD800) << 10) + low - 0xDC00
                        position += 6

            parts.append(chr(point))
        else:
            raise StringLiteralError(f"Invalid string escape \\{escape}", offset)


def quote_string(text: str) -> str:
    """Заключить декодированное значение в кавычки с каноническим экранированием.

    Кириллица и обычный Unicode остаются читаемыми; кавычки, обратная черта,
    управляющие символы и непарные суррогаты экранируются. Поэтому результат
    можно записать в UTF-8, даже если вход содержал непарный суррогат.
    """
    parts = ['"']
    position = 0

    for special in _NEEDS_QUOTING.finditer(text):
        offset = special.start()
        char = text[offset]
        parts.append(text[position:offset])
        parts.append(_QUOTED[char] if char in _QUOTED else f"\\u{ord(char):04x}")
        position = offset + 1

    parts.append(text[position:])
    parts.append('"')

    return "".join(parts)
