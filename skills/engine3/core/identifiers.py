"""Единый формат и выдача непрозрачных идентификаторов размером 80 бит."""

from __future__ import annotations

import re
import secrets
from typing import AbstractSet


ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
_ID = re.compile(r"[0123456789abcdefghjkmnpqrstvwxyz]{16}")


def valid_id(value: str) -> bool:
    """Проверить только форму ID; существование и уникальность здесь неизвестны."""
    return _ID.fullmatch(value) is not None


def issue_id(occupied: AbstractSet[str]) -> str:
    """Выдать случайный 80-битный ID, отсутствующий в переданном множестве.

    Например, issue_id({"0000000000000001"}) вернёт другое значение
    из 16 символов ALPHABET. Множество не изменяется; учёт выданных ID
    и передача всех занятых значений — ответственность вызывающего кода.
    """
    while True:
        value = secrets.randbits(80)
        # Каждый символ кодирует 5 бит: 16 * 5 = 80, без префиксов и усечения.
        identifier = "".join(ALPHABET[(value >> shift) & 31] for shift in range(75, -1, -5))

        if identifier not in occupied:
            return identifier
