"""Тесты индекса и правил: docs/engine2.md, «Потоки» и «Правила».

Сценарии: состав мира (сшитые main±delta + plan/testrun, spec/delta — не узлы),
[Change:] фильтр общим механизмом (включая призраков REMOVED), несколько сущностей
через запятую, джойн по имени (пара testrun-правил), value-in, полный прогон правил
links.rules.md на фикстуре — те три нарушения, что у старого движка в golden check-plan.

Запуск: sh skills/engine2/tests/run.sh
"""

from __future__ import annotations

import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILLS))

from engine2.app.engine import Engine
from engine2.core.syntax import Parser

FIXTURES = SKILLS / "engine" / "tests" / "fixture" / "specs"
SLUG = "001-test-fixture"
SERVICES = Engine(SKILLS).services
STITCHER = SERVICES.stitcher
PATHS = SERVICES.paths
FACTS = SERVICES.facts
RULES = SERVICES.rules
LINKS = SERVICES.doc_links
PARSER = Parser()


def stitched_world() -> World:
    world, bad = STITCHER.load_world(FIXTURES / "main")
    assert not bad, bad

    for rel in ("auth/login-requirements.md", "_contracts/public-api.md"):
        path = FIXTURES / "new" / SLUG / "delta" / rel
        loc = PATHS.locate(path.relative_to(FIXTURES).as_posix())
        assert STITCHER.stitch(world, loc.main_rel, PARSER.parse(path.read_text(), loc.start), SLUG) == []

    return world


PLAN = """# 001-test-fixture: plan

## Техническое решение

- решение

## Tasks

### [ ] Task 001: Оптимизация
Implements: req:AUTH-001
Review: тесты

### [x] Task 002: MFA
Tests: auto
Implements: contract:public-api.mfa
Review: контрактные тесты
"""

TESTRUN = """# Testrun
Command: pytest tests/auth -q
When: 2026-11-01T14:22
Result: passed

## Task 001
Implements: req:AUTH-001
Result: passed

## Task 999
Implements: req:AUTH-001
Result: passed
"""


def test_index_composition() -> None:
    world = stitched_world()
    index = FACTS.build(world, plan=PARSER.parse(PLAN, "file"), testrun=PARSER.parse(TESTRUN, "file"),
                        adrs=("postgres",), features=(SLUG,))
    files = {n.file for n in index.nodes}
    assert "plan.md" in files and "testrun.md" in files, files
    assert "spec.md" not in files, files          # spec в индекс не входит
    assert not any(f.startswith("delta/") for f in files), files  # delta — через сшивку
    # Узлы-мишени: файлы, ADR, фичи.
    assert any(n.name == "auth/login" and n.label == "Header" for n in index.nodes), index.nodes[:5]
    assert any(n.entity == "adr" and n.name == "postgres" for n in index.nodes)
    assert any(n.entity == "feature" and n.name == SLUG for n in index.nodes)
    # Сшитая delta видна как обычные свойства: mfa — ADDED с Change: в памяти.
    mfa = next(n for n in index.nodes if n.name == "public-api.mfa")
    assert mfa.props.get("Change") == "ADDED" and mfa.props.get("Source") == f"feature:{SLUG}", mfa.props
    # plan/testrun узлы: задачи по имени-номеру, testrun.Task с фильтром Result.
    tasks = [n for n in index.nodes if n.entity == "plan" and n.label == "Task"]
    assert sorted(n.name for n in tasks) == ["001", "002"], [n.name for n in tasks]
    t001 = next(n for n in tasks if n.name == "001")
    assert t001.props.get("Tests") is None, t001.props
    t002 = next(n for n in tasks if n.name == "002")
    assert t002.props.get("Tests") == "auto", t002.props
    tr = [n for n in index.nodes if n.entity == "testrun" and n.label == "Task"]
    assert sorted(n.name for n in tr) == ["001", "999"], [n.name for n in tr]
    assert all(n.props.get("Result") == "passed" for n in tr)
    print("OK index-composition")


def test_change_filter_and_ghosts() -> None:
    world = stitched_world()
    rm = PARSER.parse("## public-api.refresh\nChange: REMOVED\nSource: feature:000-base\nReason: устарел\n",
               "delta-file")
    assert STITCHER.stitch(world, "_contracts/public-api.md", rm, SLUG) == []
    index = FACTS.build(world)
    ghost = next(n for n in index.nodes if n.name == "public-api.refresh")
    assert ghost.props.get("Change") == "REMOVED", ghost.props  # призрак — узел индекса
    changed = [n.name for n in index.nodes
               if n.props.get("Change") in ("ADDED", "MODIFIED") and n.label == "Element"]
    assert sorted(changed) == ["public-api.login", "public-api.mfa"], changed
    removed = [n.name for n in index.nodes if n.props.get("Change") == "REMOVED"]
    assert removed == ["public-api.refresh"], removed
    print("OK change-filter-and-ghosts")


def test_multi_entity_path() -> None:
    world = stitched_world()
    index = FACTS.build(world)
    path = RULES.path_of("requirements.*, contracts.*", "тест")
    matched = {(n.entity, n.name) for n in RULES.match(index, path)}
    assert ("requirements", "AUTH-001") in matched, matched
    assert ("contracts", "public-api.login") in matched, matched
    assert ("domain-docs", "Вход") not in matched, matched
    print("OK multi-entity-path")


def test_testrun_rules() -> None:
    """Пара правил: задача с Tests: auto ← прогон; прогон ← задача плана. Стык по имени."""
    world = stitched_world()
    violations = RULES.verify(world, plan=PARSER.parse(PLAN, "file"), testrun=PARSER.parse(TESTRUN, "file"),
                        adrs=("postgres",), features=(SLUG,))
    assert any("«002»: задача с «Tests: auto» без прогона" in v for v in violations), violations
    assert not any("«001»: задача с «Tests: auto»" in v for v in violations), violations
    assert any("«999»: прогон без задачи плана" in v for v in violations), violations
    assert not any("«001»: прогон без задачи" in v for v in violations), violations

    ok = PARSER.parse("# Testrun\nCommand: c\nWhen: w\nResult: passed\n\n"
               "## Task 001\nResult: passed\n\n## Task 002\nResult: passed\n", "file")
    violations = RULES.verify(world, plan=PARSER.parse(PLAN, "file"), testrun=ok, adrs=("postgres",), features=(SLUG,))
    assert not any("task-testrun" in v or "testrun-task" in v for v in violations), violations
    # value-in: итог прогона.
    bad = PARSER.parse("# Testrun\nCommand: c\nWhen: w\nResult: failed\n\n## Task 001\nResult: passed\n", "file")
    violations = RULES.verify(world, plan=PARSER.parse(PLAN, "file"), testrun=bad, adrs=("postgres",), features=(SLUG,))
    assert any("testrun.md" in v and "failed" in v for v in violations), violations
    print("OK testrun-rules")


def test_fixture_violations() -> None:
    """Полный прогон на фикстуре: те же три нарушения, что в golden старого check-plan."""
    rules = RULES.load()
    world = stitched_world()
    violations = [message for _, message in RULES.evaluate(rules, FACTS.build(world))]
    assert any("«public-api.mfa»: ни один сценарий не ссылается на него" in v for v in violations), violations
    assert any("«public-api.mfa»: изменён в delta, но нет в «Contracts:» сценариев" in v for v in violations), violations
    assert any("«Вход»: элемент public-api.login изменён в delta — нужен MODIFIED или REMOVED блока" in v
               for v in violations), violations
    assert not any("public-api.login»: ни один сценарий" in v for v in violations), violations
    print("OK fixture-violations")


def test_doc_problems() -> None:
    """Исходящие ссылки spec резолвятся по тому же индексу, отдельным проходом."""
    world = stitched_world()
    index = FACTS.build(world, adrs=("postgres",), features=(SLUG,))
    spec = PARSER.parse((FIXTURES / "new" / SLUG / "spec.md").read_text(), "file")
    out = LINKS.doc_problems("spec", spec, index, adrs={"postgres"}, features={SLUG})
    assert out == [], out

    ghost_spec = PARSER.parse("# 001-test-fixture: Спека\nStatus: approved\nBase: 001-test-fixture, legacy\n\n"
                       "## Контекст\n\nсм. req:AUTH-777 и adr:missing и doc:common/access\n", "file")
    out = LINKS.doc_problems("spec", ghost_spec, index, adrs={"postgres"}, features={SLUG})
    joined = "\n".join(out)
    assert "AUTH-777" in joined and "ADR missing" in joined and "common/access.md" in joined, joined
    assert "нет фичи 001-test-fixture" not in joined, joined  # фича есть в мире
    # не идентификатор фичи — не проверяется
    assert "legacy" not in joined, joined
    print("OK doc-problems")


def main() -> None:
    test_index_composition()
    test_change_filter_and_ghosts()
    test_multi_entity_path()
    test_testrun_rules()
    test_fixture_violations()
    test_doc_problems()
    print("tests: OK")


if __name__ == "__main__":
    main()
