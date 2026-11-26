"""Тесты склейки: наложение delta на деревья main. docs/engine2.md, «Склейка».

Сценарии: MODIFIED на месте, ADDED в конец, REMOVED — призрак, конфликты источника,
новый файл через шапку, перенос требования между файлами домена, повторное наложение
(уже влито — пропуск), линии вставленного поддерева, удаление файла целиком.

Запуск: sh skills/engine2/tests/run.sh
"""

from __future__ import annotations

import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILLS))

from engine2.app.engine import Engine
from engine2.core.serialize import Serializer
from engine2.core.syntax import Parser
from engine2.model.merge import World

FIXTURES = SKILLS / "engine" / "tests" / "fixture" / "specs"
SLUG = "001-test-fixture"
SERVICES = Engine(SKILLS).services
STITCHER = SERVICES.stitcher
PATHS = SERVICES.paths
PARSER = Parser()
SERIALIZER = Serializer()


def load_fixture_world() -> World:
    world, bad = STITCHER.load_world(FIXTURES / "main")
    assert not bad, bad

    return world


def stitch_fixture(world: World, rel: str) -> list[str]:
    path = FIXTURES / "new" / SLUG / "delta" / rel
    loc = PATHS.locate(path.relative_to(FIXTURES).as_posix())

    return STITCHER.stitch(world, loc.main_rel, PARSER.parse(path.read_text(), loc.start), SLUG)


def test_modified_and_added() -> None:
    world = load_fixture_world()
    assert stitch_fixture(world, "auth/login-requirements.md") == []
    assert stitch_fixture(world, "_contracts/public-api.md") == []

    req = world.docs["auth/login-requirements.md"]
    text = SERIALIZER.serialize(req)
    assert "Change:" not in text and "Reason:" not in text, text
    assert "Source: feature:001-test-fixture" in text, text
    scenario = req.blocks[0].sections[0]
    assert any("contract:public-api.login" in line for line in scenario.body_text()), scenario.body_text()

    con = world.docs["_contracts/public-api.md"]
    assert [b.title for b in con.blocks] == ["public-api.login", "public-api.session", "public-api.refresh",
                                             "public-api.mfa"], [b.title for b in con.blocks]
    login = con.blocks[0]
    assert login.prop("Source") == f"feature:{SLUG}", login.props
    assert login.prop("Input") == "contract:public-api.session", login.props
    mfa = con.blocks[3]
    assert mfa.prop("Change") == "ADDED" and mfa.prop("Source") == f"feature:{SLUG}", mfa.props
    assert mfa.sections == [] and "двухфакторной" in mfa.body_text()[0], mfa.body_text()

    # Служебные свойства в памяти остались, в файл не пишутся.
    change = next(p for p in login.props if p.name == "Change")
    assert change.emit is False and change.value == "MODIFIED", login.props
    print("OK modified-and-added")


def test_removed_ghost() -> None:
    world = load_fixture_world()
    delta = PARSER.parse("## AUTH-001: Вход по паролю\nChange: REMOVED\nSource: feature:000-base\n"
                  "Reason: заменено req:AUTH-003\n", "delta-file")
    assert STITCHER.stitch(world, "auth/login-requirements.md", delta, SLUG) == []

    req = world.docs["auth/login-requirements.md"]
    text = SERIALIZER.serialize(req)
    assert "AUTH-001" not in text, text
    ghost = req.blocks[0]
    assert ghost.emit is False
    assert ghost.prop("Change") == "REMOVED" and ghost.prop("Source") == "feature:000-base", ghost.props
    assert ghost.prop("Reason") == "заменено req:AUTH-003", ghost.props
    assert any("Успешный вход" in s.title for s in ghost.sections), ghost.sections  # тело в памяти
    print("OK removed-ghost")


def test_conflicts() -> None:
    world = load_fixture_world()
    wrong = PARSER.parse("## AUTH-001: Вход по паролю\nChange: MODIFIED\nSource: feature:777-other\nReason: None\n\nX\n",
                  "delta-file")
    out = STITCHER.stitch(world, "auth/login-requirements.md", wrong, SLUG)
    assert len(out) == 1 and "источник" in out[0] and "feature:777-other" in out[0], out
    # дерево не тронуто
    assert "contract:public-api.ghost" in SERIALIZER.serialize(world.docs["auth/login-requirements.md"])

    dup = PARSER.parse("## AUTH-001: Новое\nChange: ADDED\nSource: None\nReason: None\n\nX\n", "delta-file")
    out = STITCHER.stitch(world, "auth/login-requirements.md", dup, SLUG)
    assert len(out) == 1 and "уже есть" in out[0], out

    missing = PARSER.parse("## AUTH-099: Нет в main\nChange: MODIFIED\nSource: None\nReason: None\n\nX\n", "delta-file")
    out = STITCHER.stitch(world, "auth/login-requirements.md", missing, SLUG)
    assert len(out) == 1 and "нет в main" in out[0], out
    print("OK conflicts")


def test_new_file() -> None:
    world = load_fixture_world()
    delta = PARSER.parse("# lockout: requirements\nChange: ADDED\nSource: None\nReason: None\n\n"
                  "## AUTH-010: Блокировка\nChange: ADDED\nSource: None\nReason: None\n\nТело требования.\n",
                  "delta-file")
    assert STITCHER.stitch(world, "auth/lockout-requirements.md", delta, SLUG) == []
    doc = world.docs["auth/lockout-requirements.md"]
    text = SERIALIZER.serialize(doc)
    assert text.startswith("# lockout: requirements\nSource: feature:001-test-fixture\n"), text
    assert "Change:" not in text and "## AUTH-010: Блокировка" in text, text
    assert doc.blocks[0].prop("Source") == f"feature:{SLUG}", doc.blocks[0].props
    print("OK new-file")


def test_cross_file_move() -> None:
    world = World({
        "auth/login-requirements.md": PARSER.parse(
            "# login: requirements\nSource: feature:000-base\n\n## AUTH-001: Вход\nSource: feature:000-base\n\n"
            "Старый текст.\n\n## AUTH-002: MFA\nSource: feature:000-base\n\nЖдёт.\n", "file"),
        "auth/session-requirements.md": PARSER.parse("# session: requirements\nSource: feature:000-base\n", "file"),
    })
    delta = PARSER.parse("## AUTH-001: Вход\nChange: MODIFIED\nSource: feature:000-base\nReason: None\n\nНовый текст.\n",
                  "delta-file")
    assert STITCHER.stitch(world, "auth/session-requirements.md", delta, SLUG) == []

    old = world.docs["auth/login-requirements.md"]
    ghost = old.blocks[0]
    assert ghost.emit is False and ghost.prop("Change") == "REMOVED", ghost.props
    assert [b.title for b in old.blocks if b.emit] == ["AUTH-002: MFA"], [b.title for b in old.blocks]

    moved = world.docs["auth/session-requirements.md"].blocks[0]
    assert moved.emit and "Новый текст." in moved.body_text(), moved.body_text()
    assert moved.prop("Source") == f"feature:{SLUG}", moved.props
    print("OK cross-file-move")


def test_resume() -> None:
    world = load_fixture_world()
    assert stitch_fixture(world, "auth/login-requirements.md") == []
    # уже влито — пропуск без конфликтов
    assert stitch_fixture(world, "auth/login-requirements.md") == []
    text = SERIALIZER.serialize(world.docs["auth/login-requirements.md"])
    assert text.count("Source: feature:001-test-fixture") == 1, text  # блок не задвоился

    delta = PARSER.parse("## AUTH-001: Вход по паролю\nChange: MODIFIED\nSource: None\nReason: None\n\nДругой текст.\n",
                  "delta-file")
    out = STITCHER.stitch(world, "auth/login-requirements.md", delta, SLUG)
    assert len(out) == 1 and "текст другой" in out[0], out

    rm = PARSER.parse("## AUTH-001: Вход по паролю\nChange: REMOVED\nSource: feature:000-base\nReason: None\n", "delta-file")
    fresh = load_fixture_world()
    assert STITCHER.stitch(fresh, "auth/login-requirements.md", rm, SLUG) == []
    # повторный REMOVED — без дублей
    assert STITCHER.stitch(fresh, "auth/login-requirements.md", rm, SLUG) == []
    ghost = fresh.docs["auth/login-requirements.md"].blocks[0]
    assert sum(1 for p in ghost.props if p.name == "Change" and p.value == "REMOVED") == 1, ghost.props
    print("OK resume")


def test_line_anchoring() -> None:
    world = load_fixture_world()
    main = world.docs["auth/login-requirements.md"]
    assert main.blocks[0].line == 5, main.blocks[0].line  ## AUTH-001 на строке 6 файла
    assert stitch_fixture(world, "auth/login-requirements.md") == []
    block = world.docs["auth/login-requirements.md"].blocks[0]
    assert block.line == 5, block.line  # замена на месте: корень держит строку main
    assert block.sections[0].line == 10, block.sections[0].line  # внутреннее смещение сохранено

    assert stitch_fixture(world, "_contracts/public-api.md") == []
    con = world.docs["_contracts/public-api.md"]
    # ADDED за последней частью
    assert con.blocks[3].line == con.blocks[2].line + 1, [b.line for b in con.blocks]
    print("OK line-anchoring")


def test_whole_file_removed() -> None:
    world = load_fixture_world()
    delta = PARSER.parse("# public-api: contract\nChange: REMOVED\nSource: feature:000-base\nReason: None\n\n"
                  "## public-api.login\nChange: REMOVED\nSource: feature:000-base\nReason: None\n\n"
                  "## public-api.session\nChange: REMOVED\nSource: feature:000-base\nReason: None\n\n"
                  "## public-api.refresh\nChange: REMOVED\nSource: feature:000-base\nReason: устарел\n",
                  "delta-file")
    assert STITCHER.stitch(world, "_contracts/public-api.md", delta, SLUG) == []
    doc = world.docs["_contracts/public-api.md"]
    assert doc.header and not doc.header.emit
    assert all(not b.emit for b in doc.blocks)
    # нечего писать: файл удалится при записи
    assert SERIALIZER.serialize(doc) == "\n", repr(SERIALIZER.serialize(doc))
    print("OK whole-file-removed")


def main() -> None:
    test_modified_and_added()
    test_removed_ghost()
    test_conflicts()
    test_new_file()
    test_cross_file_move()
    test_resume()
    test_line_anchoring()
    test_whole_file_removed()
    print("tests: OK")


if __name__ == "__main__":
    main()
