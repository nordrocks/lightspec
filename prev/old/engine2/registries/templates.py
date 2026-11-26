"""Чистый разбор строковых шаблонов реестров, без доступа к Markdown-документам."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import NamedTuple

PLACEHOLDER = re.compile(r"<([^<>]+)>")


class RxParts(NamedTuple):
    """Шаблон с раскрытыми placeholder'ами: regex и их имена по порядку."""

    rx: str
    names: list[str]


def template_rx(text: str, group: Callable[[str], str | None]) -> RxParts:
    """Строка с `<placeholder>` → regex и имена по порядку."""
    out, names, pos = "", [], 0

    for placeholder in PLACEHOLDER.finditer(text):
        out += re.escape(text[pos:placeholder.start()])
        name = placeholder.group(1)
        insert = group(name)
        out += "(.+)" if insert is None else insert
        names.append(name if insert is not None else "")
        pos = placeholder.end()

    out += re.escape(text[pos:])

    return RxParts(out, names)
