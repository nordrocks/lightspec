"""История версий блока: обход цепочки «Source:» по архиву.

Фикстура: один блок, три версии — текущая в main (написана 002-second), v1 в дельте
002-second (написана 001-first), v0 в дельте 001-first (base, «Source: None»).
Плюс: блока нет в main, цикл в цепочке, previous_version обоими путями.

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
from engine2.model.history import source_id

HISTORY = Engine(SKILLS).services.history

MAIN_V2 = """# login: requirements
Source: feature:000-base

## AUTH-001: Вход
Source: feature:002-second

### Scenario: Успешный вход
Contracts: contract:public-api.login

- **Дано** аккаунт active
"""

DELTA_V1 = """## AUTH-001: Вход
Change: MODIFIED
Source: feature:001-first
Reason: None

### Scenario: Успешный вход
Contracts: contract:public-api.login

- **Дано** аккаунт active

текст v1
"""

DELTA_V0 = """## AUTH-001: Вход
Change: ADDED
Source: None
Reason: None

### Scenario: Успешный вход
Contracts: contract:public-api.login

- **Дано** аккаунт active

текст v0
"""

SPEC = """# {slug}: Фича
Status: done

## Контекст

правка AUTH-001
"""


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(tmp: Path) -> Path:
    specs = tmp / "specs"
    write(specs, "main/auth/login-requirements.md", MAIN_V2)

    for slug, delta in (("001-first", DELTA_V0), ("002-second", DELTA_V1)):
        write(specs, f"archive/{slug}/delta/auth/login-requirements.md", delta)
        write(specs, f"archive/{slug}/spec.md", SPEC.format(slug=slug))

    return specs


def text(part) -> str:
    return "\n".join(part.body_text() + [text(s) for s in part.sections])


def test_chain() -> None:
    with tempfile.TemporaryDirectory() as td:
        specs = build(Path(td))
        versions = HISTORY.chain(specs, "requirements", "auth/login-requirements.md", "AUTH-001")
        assert len(versions) == 3, [(v.by, text(v.part)) for v in versions]
        # текущая из main
        assert versions[0].by == "002-second" and "текст" not in text(versions[0].part)
        assert versions[1].by == "001-first" and "текст v1" in text(versions[1].part)
        assert versions[2].by is None and versions[2].base and "текст v0" in text(versions[2].part)
        # main даёт только текущую: v2 не из дельты 002.
        assert versions[0].part.prop("Source") == "feature:002-second"
        print("OK chain")


def test_chain_missing_and_cycle() -> None:
    with tempfile.TemporaryDirectory() as td:
        specs = build(Path(td))
        assert HISTORY.chain(specs, "requirements", "auth/login-requirements.md", "AUTH-777") == []
        # цикл: правим main на источник из цикла 003↔004
        main = specs / "main/auth/login-requirements.md"
        main.write_text(main.read_text(encoding="utf-8").replace("Source: feature:002-second",
                                                                 "Source: feature:003-a"), encoding="utf-8")
        write(specs, "archive/003-a/delta/auth/login-requirements.md",
              DELTA_V1.replace("Source: feature:001-first", "Source: feature:004-b"))
        write(specs, "archive/004-b/delta/auth/login-requirements.md",
              DELTA_V0.replace("Source: None", "Source: feature:003-a"))
        write(specs, "archive/003-a/spec.md", SPEC.format(slug="003-a"))
        write(specs, "archive/004-b/spec.md", SPEC.format(slug="004-b"))
        versions = HISTORY.chain(specs, "requirements", "auth/login-requirements.md", "AUTH-001")
        # цикл оборван
        assert [v.by for v in versions] == ["003-a", "004-b"], [v.by for v in versions]
        print("OK chain-missing-and-cycle")


def test_previous_version() -> None:
    with tempfile.TemporaryDirectory() as td:
        specs = build(Path(td))
        # Блок в main ещё с «Source:» фичи — версия из main.
        own = HISTORY.previous_version(specs, "requirements", "auth/login-requirements.md", "AUTH-001", "002-second")
        assert own is not None and own.prop("Source") == "feature:002-second" and "текст v1" not in text(own)
        # Уже заменён — версия из дельты той фичи.
        old = HISTORY.previous_version(specs, "requirements", "auth/login-requirements.md", "AUTH-001", "001-first")
        assert old is not None and "текст v0" in text(old)
        # Фичи нет в архиве — None (base только git).
        assert HISTORY.previous_version(specs, "requirements", "auth/login-requirements.md", "AUTH-001", "999-lost") is None
        print("OK previous-version")


def test_source_id() -> None:
    assert source_id("feature:007-login-lockout") == "007-login-lockout"
    assert source_id("None") is None and source_id(None) is None
    print("OK source-id")


def main() -> None:
    test_chain()
    test_chain_missing_and_cycle()
    test_previous_version()
    test_source_id()
    print("tests: OK")


if __name__ == "__main__":
    main()
