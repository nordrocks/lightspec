"""Утилиты для обработки regex-правил идентификаторов."""

from __future__ import annotations

import re


def groupsafe(rx: str) -> str:
    """Превращает захватывающие группы ``(?...)`` в незахватывающие ``(?:...)``.

    Нужно, чтобы встраивание одного regex в другой не ломало нумерацию групп.
    Не трогает ``(?`` внутри символьных классов ``[...]``.
    Не трогает ``(?:``, ``(?=``, ``(?!``, ``(?P<...>`` — уже незахватывающие.
    """
    out: list[str] = []
    pos = 0

    for m in re.finditer(r"\(\?", rx):
        start = m.start()
        out.append(rx[pos:start])
        # Проверяем, не внутри ли мы символьного класса
        before = rx[:start]
        open_brackets = before.count("[") - before.count("]")

        if open_brackets > 0:
            # Внутри класса — не трогаем
            out.append("(?")
            pos = start + 2
        else:
            # Уже незахватывающие: (?: (?= (?! (?P (?p
            after = rx[start + 2:start + 3]

            if after in (":", "=", "!", "<", "P", "p"):
                out.append(rx[start:start + 3])
                pos = start + 3
            else:
                out.append("(?:")
                pos = start + 2

    out.append(rx[pos:])

    return "".join(out)


def backtick(value: str) -> str:
    """Убрать обратные кавычки вокруг значения."""
    return value.strip("`")
