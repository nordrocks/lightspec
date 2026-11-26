"""Контракт именованных таблиц ``Registry``.

Машинное значение таблицы задаёт её ``###``-заголовок, а не место среди других
Markdown-таблиц. Запуск: sh skills/engine2/tests/run.sh
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILLS))

from engine2.core.syntax import Parser
from engine2.registries.format_decl import FormatReader, FormatError
from engine2.registries.table import TableKind


def declaration(text: str) -> tuple[tempfile.TemporaryDirectory[str], FormatReader]:

    return tmp, FormatReader(Parser(), path)


def test_named_table() -> None:
    tmp, decl = declaration("""# Format

## Registry

### Parts

| Part | Heading |
|---|---|
| Header | `# Title` |
""")

    try:
        table = decl.table(TableKind.PARTS)
        assert table.columns == ("Part", "Heading")
        assert table.rows[0]["Part"] == "Header"
    finally:
        tmp.cleanup()

    print("OK named-registry-table")


def test_registry_table_errors() -> None:
    tmp, decl = declaration("""# Format

## Registry

### Other

| A |
|---|
| b |
""")

    try:
        try:
            decl.table(TableKind.PARTS)
        except FormatError as error:
            assert "нет подраздела «Parts»" in str(error)
        else:
            raise AssertionError("missing named table was accepted")
    finally:
        tmp.cleanup()

    print("OK named-registry-errors")


if __name__ == "__main__":
    test_named_table()
    test_registry_table_errors()
    print("tests: OK")
