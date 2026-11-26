"""Golden-страховка записи main: после записи в файлах нет служебных узлов.

Утечка Change:/Reason: в main — дефект, а не мелочь (docs/engine2.md, «Инварианты»):
после write_main диск перечитывается целиком, каждый файл проверяется строкой
и парсером. Плюс: пишутся только изменённые файлы, опустевшие удаляются,
новые создаются, ADR переносится с «Source:» фичи и без «Replaces:».

Запуск: sh skills/engine2/tests/run.sh
"""

from __future__ import annotations

import shutil
import sys
import tempfile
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
WRITER = SERVICES.writer
PATHS = SERVICES.paths
PARSER = Parser()
SERIALIZER = Serializer()


def copy_main(tmp: Path) -> Path:
    return shutil.copytree(FIXTURES / "main", tmp / "main")


def stitched(root: Path) -> World:
    world, bad = STITCHER.load_world(root)
    assert not bad, bad

    for rel in ("auth/login-requirements.md", "_contracts/public-api.md"):
        path = FIXTURES / "new" / SLUG / "delta" / rel
        loc = PATHS.locate(path.relative_to(FIXTURES).as_posix())
        assert STITCHER.stitch(world, loc.main_rel, PARSER.parse(path.read_text(), loc.start), SLUG) == []

    return world


def assert_no_service(root: Path) -> None:
    """Страховка: в ни одном файле main нет служебных свойств."""
    for path in sorted(root.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(root).as_posix()
        assert "\nChange:" not in text and not text.startswith("Change:"), rel
        assert "\nReason:" not in text and not text.startswith("Reason:"), rel
        doc = PARSER.parse(text)
        assert not doc.problems, f"{rel}: {[p.message for p in doc.problems]}"

        for part in ([doc.header] if doc.header else []) + doc.blocks:
            for prop in part.props:
                assert prop.name not in ("Change", "Reason"), f"{rel}: {prop.name}"


def test_write_no_leak() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = copy_main(Path(td))
        world = stitched(root)
        report = WRITER.write_main(world, root)
        assert report, report
        assert_no_service(root)

        # Записанное совпадает с сериализацией мира и держит перепарс.
        for rel in world.docs:
            text = (root / rel).read_text(encoding="utf-8")
            assert text == SERIALIZER.serialize(world.docs[rel]), rel

        # Перечитывание с диска: деревья без служебных свойств.
        fresh, bad = STITCHER.load_world(root)
        assert not bad and fresh.docs, bad

        for rel, doc in fresh.docs.items():
            for part in ([doc.header] if doc.header else []) + doc.blocks:
                assert all(p.name not in ("Change", "Reason") for p in part.props), rel

        print("OK write-no-leak")


def test_only_changed_and_removed() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = copy_main(Path(td))
        world, bad = STITCHER.load_world(root)
        assert not bad, bad
        # Опустошаем контракты целиком: файл должен быть удалён.
        delta = PARSER.parse("# public-api: contract\nChange: REMOVED\nSource: feature:000-base\nReason: None\n\n"
                      "## public-api.login\nChange: REMOVED\nSource: feature:000-base\nReason: None\n\n"
                      "## public-api.session\nChange: REMOVED\nSource: feature:000-base\nReason: None\n\n"
                      "## public-api.refresh\nChange: REMOVED\nSource: feature:000-base\nReason: None\n",
                      "delta-file")
        assert STITCHER.stitch(world, "_contracts/public-api.md", delta, SLUG) == []
        report = WRITER.write_main(world, root)
        assert "удалён: _contracts/public-api.md" in report, report
        assert not (root / "_contracts").exists(), list(root.rglob("*"))
        # Нетронутые файлы не пишутся.
        unchanged = [r for r in ("auth/login.md", "_project/system.md", "_project/deploy.md")
                     if not any(r in line for line in report)]
        assert len(unchanged) == 3, report
        assert (root / "auth/login.md").read_text(encoding="utf-8") == \
            (FIXTURES / "main/auth/login.md").read_text(encoding="utf-8")
        # Новый файл появляется на диске.
        new = PARSER.parse("# lockout: requirements\nChange: ADDED\nSource: None\nReason: None\n\n"
                    "## AUTH-010: Блокировка\nChange: ADDED\nSource: None\nReason: None\n\nТело.\n", "delta-file")
        assert STITCHER.stitch(world, "auth/lockout-requirements.md", new, SLUG) == []
        report = WRITER.write_main(world, root)
        assert any("записан: auth/lockout-requirements.md" in line for line in report), report
        assert "Change:" not in (root / "auth/lockout-requirements.md").read_text(encoding="utf-8")
        assert_no_service(root)
        print("OK only-changed-and-removed")


def test_adr_transfer() -> None:
    adr = PARSER.parse("# unlock-token-storage: Хранение токенов\nChange: ADDED\nSource: None\nReason: None\n"
                "Replaces: postgres\n\n## Контекст\n\nТокены — в основной базе.\n", "file")

    with tempfile.TemporaryDirectory() as td:
        root = copy_main(Path(td))
        report = WRITER.transfer_adrs(root, [("unlock-token-storage", adr)], SLUG)
        assert report == ["ADR перенесён: unlock-token-storage.md",
                          "ADR заменён и удалён: postgres.md"], report
        text = (root / "_project/adr/unlock-token-storage.md").read_text(encoding="utf-8")
        assert "Source: feature:001-test-fixture" in text, text
        assert "Replaces:" not in text and "Change:" not in text and "Reason:" not in text, text
        assert not (root / "_project/adr/postgres.md").exists()
        # Повторный перенос: текст совпадает — перезаписи нет.
        assert WRITER.transfer_adrs(root, [("unlock-token-storage", adr)], SLUG) == []
        # Изменённый ADR перезаписывается.
        changed = PARSER.parse("# unlock-token-storage: Хранение токенов\nChange: ADDED\nSource: None\nReason: None\n\n"
                        "## Контекст\n\nТокены — в основной базе. Уточнение.\n", "file")
        assert WRITER.transfer_adrs(root, [("unlock-token-storage", changed)], SLUG) == \
            ["ADR перенесён: unlock-token-storage.md"]
        assert "Уточнение" in (root / "_project/adr/unlock-token-storage.md").read_text(encoding="utf-8")
        assert_no_service(root)  # ADR тоже без служебных свойств
        print("OK adr-transfer")


def main() -> None:
    test_write_no_leak()
    test_only_changed_and_removed()
    test_adr_transfer()
    print("tests: OK")


if __name__ == "__main__":
    main()
