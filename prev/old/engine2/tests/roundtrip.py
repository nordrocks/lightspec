"""Round-trip тесты engine2: parse(serialize(t)) ≡ t структурно, serialize байтово
стабилен.

Инвариант двух уровней (docs/engine2.md, «Инварианты и страховки»):
- чистое дерево: parse(serialize(t)) ≡ t структурно — пустые строки тела и номера
  строк источника не значимы, всё остальное — да;
- сшитое дерево (emit=False): перепарс теряет служебные узлы, дерево без них
  эквивалентно.

Фикстуры — те же файлы, что гоняет старый движок: skills/engine/tests/fixture/specs.
Запуск: sh skills/engine2/tests/run.sh
"""

from __future__ import annotations

import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILLS))

from engine2.app.engine import Engine
from engine2.core.document import Document, Part, Prop
from engine2.core.serialize import Serializer
from engine2.core.syntax import Parser

FIXTURES = SKILLS / "engine" / "tests" / "fixture" / "specs"
PATHS = Engine(SKILLS).services.paths
PARSER = Parser()
SERIALIZER = Serializer()


def walk_parts(parts: list[Part]):
    for part in parts:
        yield part
        yield from walk_parts(part.sections)


def content_lines(part: Part) -> list[tuple[str, bool]]:
    """Содержимое тела без пустых строк: (текст, fenced)."""
    return [(b.text, b.fenced) for b in part.body if b.text.strip()]


def props_view(part: Part, ignore_emit: bool) -> list[tuple[str, str]]:
    return [(p.name, p.value) for p in part.props if not ignore_emit or p.emit]


def check_part(a: Part, b: Part, path: str, ignore_emit: bool) -> list[str]:
    where = f"{path} «{a.title}»"

    if a.kind != b.kind:
        return [f"{where}: kind {a.kind} ≠ {b.kind}"]

    if a.title != b.title:
        return [f"{where}: заголовок {a.title!r} ≠ {b.title!r}"]

    if not ignore_emit and a.emit != b.emit:
        return [f"{where}: emit {a.emit} ≠ {b.emit}"]

    if props_view(a, ignore_emit) != props_view(b, ignore_emit):
        return [f"{where}: свойства {props_view(a, ignore_emit)} ≠ {props_view(b, ignore_emit)}"]

    if content_lines(a) != content_lines(b):
        return [f"{where}: тело {content_lines(a)} ≠ {content_lines(b)}"]

    sections_a = [s for s in a.sections if not ignore_emit or s.emit]

    if len(sections_a) != len(b.sections):
        return [f"{where}: разделов {len(sections_a)} ≠ {len(b.sections)}"]

    out = []

    for n, (sa, sb) in enumerate(zip(sections_a, b.sections)):
        out += check_part(sa, sb, f"{path}/{n}", ignore_emit)

    return out


def equiv(a: Document, b: Document, ignore_emit: bool = False) -> list[str]:
    """Структурное равенство: пустые строки тела и line не значимы."""
    pa = [p for p in a.parts if not ignore_emit or p.emit]
    pb = [p for p in b.parts if not ignore_emit or p.emit]

    if len(pa) != len(pb):
        return [f"частей {len(pa)} ≠ {len(pb)}"]

    out = []

    for n, (x, y) in enumerate(zip(pa, pb)):
        out += check_part(x, y, str(n), ignore_emit)

    return out


def roundtrip(text: str, start: str, rel: str, ignore_emit: bool = False) -> str:
    """Прогон дерева через serialize → parse; вернуть канонический текст."""
    t = PARSER.parse(text, start)
    assert not t.problems, f"{rel}: ошибки парсера: {[p.message for p in t.problems]}"
    s = SERIALIZER.serialize(t)
    t2 = PARSER.parse(s, start)
    assert not t2.problems, f"{rel}: ошибки перепарса: {[p.message for p in t2.problems]}"
    problems = equiv(t, t2, ignore_emit)
    assert not problems, f"{rel}: расхождение: {problems}"
    assert SERIALIZER.serialize(t2) == s, f"{rel}: сериализация не стабильна байтово"

    return s


def check_fixtures() -> None:
    paths = sorted(FIXTURES.rglob("*.md"))
    assert paths, f"нет фикстур в {FIXTURES}"

    for path in paths:
        rel = path.relative_to(FIXTURES).as_posix()
        loc = PATHS.locate(rel)
        assert loc, f"{rel}: путь не распознан"
        roundtrip(path.read_text(), loc.start, rel)
        print(f"OK round-trip {rel}")


def check_edge_cases() -> None:
    # Серии пустых строк: краевые срезаются до разделительной одной, внутренние — как
    # есть.
    text = "# T\n\n## B\n\n\nтело\n\n\nеще\n\n### S\n\nтекст раздела\n"
    s = roundtrip(text, "file", "edge/blank-runs")
    assert s == "# T\n\n## B\n\nтело\n\n\nеще\n\n### S\n\nтекст раздела\n", repr(s)

    # Тело только из пустых строк — в файл не попадает.
    s = roundtrip("# T\n\n## B\n\n\n", "file", "edge/blank-body")
    assert s == "# T\n\n## B\n", repr(s)

    # Fence — непрозрачные листья: бэктики внутри не ломают разбор.
    text = "## B\n\n```python\nx = \"```\"\n```\n\nпосле\n"
    s = roundtrip(text, "delta-file", "edge/fence")
    assert "```python" in s and 'x = "```"' in s, repr(s)

    # Строка вида свойства внутри тела — текст, не свойство: устойчиво к перепарсу.
    text = "## B\n\nтело\nKey: value\n"
    s = roundtrip(text, "delta-file", "edge/prop-in-body")
    assert "Key: value" in s, repr(s)
    t = PARSER.parse(s, "delta-file")
    assert t.blocks[0].props == [], t.blocks[0].props

    # Порядок свойств — порядок узлов: дубликаты и «не по схеме» пишутся как есть.
    text = "## B\nReason: None\nChange: MODIFIED\nSource: feature:x\n"
    s = roundtrip(text, "delta-file", "edge/prop-order")
    assert s == "## B\nReason: None\nChange: MODIFIED\nSource: feature:x\n", repr(s)
    print("OK edge-cases")


def check_service_nodes() -> None:
    # Служебные узлы (emit=False) в файл не пишутся; перепарс без них эквивалентен.
    rel = "new/001-test-fixture/delta/auth/login-requirements.md"
    loc = PATHS.locate(rel)
    t = PARSER.parse((FIXTURES / rel).read_text(), loc.start)

    for part in walk_parts(t.parts):
        for prop in part.props:
            if prop.name in ("Change", "Reason"):
                prop.emit = False

    s = SERIALIZER.serialize(t)
    assert "Change:" not in s and "Reason:" not in s, s
    t2 = PARSER.parse(s, loc.start)
    problems = equiv(t, t2, ignore_emit=True)
    assert not problems, f"служебные узлы: расхождение: {problems}"

    # Призрак REMOVED: поддерево emit=False пишется вырезанным целиком.
    ghost = t.blocks[0].sections[0]
    ghost.emit = False
    s = SERIALIZER.serialize(t)
    assert "Scenario: Успешный вход" not in s, s
    t2 = PARSER.parse(s, loc.start)
    problems = equiv(t, t2, ignore_emit=True)
    assert not problems, f"призрак: расхождение: {problems}"
    print("OK service-nodes")


def main() -> None:
    check_fixtures()
    check_edge_cases()
    check_service_nodes()
    print("tests: OK")


if __name__ == "__main__":
    main()
