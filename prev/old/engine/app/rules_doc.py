"""Генерация «Обязательных связей» в rules.md из skills/rules/links.rules.md.

Единый источник — файл правил. Таблицу и якоря правил переписывает `engine rules-doc`:
содержимое между маркерами <!-- rules:links --> … <!-- /rules:links --> заменяется
генерацией.
"""

from __future__ import annotations

from ..core.syntax import parse
from ..verify.rules import RULES, load_rules

BEGIN, END = "<!-- rules:links -->", "<!-- /rules:links -->"
RULES_MD = RULES.parent.parent / "rules.md"


def _description(doc, block) -> str:
    """Первый абзац тела блока правила — описание для таблицы."""
    lines, started = [], False

    for b in block.body:
        line = doc.lines[b.line].strip()

        if not line:
            if started:
                break

            continue

        started = True
        lines.append(line)

    return " ".join(lines)


def section() -> list[str]:
    doc = parse(RULES.read_text(encoding="utf-8"))
    rules = load_rules()
    out = ["", "| Связь | Правило |", "|---|---|"]

    for block, rule in zip(doc.blocks, rules):
        out.append(f"| {rule.title} | {_description(doc, block)} |")

    out += ["", *[f'<a id="{r.id}"></a>' for r in rules], ""]

    return out


def main() -> None:
    lines = RULES_MD.read_text(encoding="utf-8").splitlines()

    if BEGIN not in lines or END not in lines:
        raise SystemExit(f"{RULES_MD}: нет маркеров {BEGIN} … {END}")

    begin, end = lines.index(BEGIN), lines.index(END)
    out = lines[:begin + 1] + section() + lines[end:]
    RULES_MD.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
    print(f"rules.md: «Обязательные связи» перегенерирована из {RULES.name}")
