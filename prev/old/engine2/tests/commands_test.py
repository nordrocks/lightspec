"""Команды engine2: golden-вывод check-spec/check-plan на фикстуре и end-to-end sync.

Golden совпадают с эталонами старого движка (skills/engine/tests/golden) — вывод
команд не изменился. Sync гоняется на чистой мини-фикстуре во временной папке:
вливание, отсутствие служебных свойств в main, «Status: done», перенос в archive/,
свежесть testrun.md.

Запуск: sh skills/engine2/tests/run.sh
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILLS))

ROOT = SKILLS.parent.parent          # корень репозитория
FIXTURES = SKILLS / "engine" / "tests" / "fixture" / "specs"
GOLDEN = Path(__file__).resolve().parent / "golden"


def run_cli(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SKILLS / "engine2"), *args],
                          capture_output=True, text=True, cwd=cwd)


def test_golden() -> None:
    for cmd in ("check-spec", "check-plan"):
        proc = run_cli(cmd, "001-test-fixture", "--specs", str(FIXTURES), "--all")
        want = (GOLDEN / f"{cmd}.txt").read_text(encoding="utf-8")
        assert proc.stdout == want, f"{cmd}:\n{proc.stdout}\n≠\n{want}"
        # фикстура с нарушениями — итоговый код 1
        assert proc.returncode == 1, (cmd, proc.returncode)
        print(f"OK golden {cmd}")


MAIN = """# login: requirements
Source: feature:000-base

## AUTH-001: Вход
Source: feature:000-base

### Scenario: Успешный вход
Contracts: contract:public-api.login

- **Дано** аккаунт active
"""

CONTRACTS = """# public-api: contract
Source: feature:000-base

## public-api.login
Source: feature:000-base
Type: operation

Вход.
"""

SPEC = """# 002-test-sync: Синхронизация
Status: implementing

## Контекст

Проверка sync.

## Границы

### Входит

- вход
"""

PLAN = """# 002-test-sync: plan

## Техническое решение

- правка тела требования

## Tasks

### [x] Task 001: Правка
Implements: req:AUTH-001
Tests: auto
Review: тесты сценария

- Действие: правка
"""

TESTRUN = """# Testrun
Command: pytest -q
When: 2026-11-03T10:00
Result: passed

## Task 001
Implements: req:AUTH-001
Result: passed
"""

DELTA = """## AUTH-001: Вход
Change: MODIFIED
Source: feature:000-base
Reason: None

### Scenario: Успешный вход
Contracts: contract:public-api.login

- **Дано** аккаунт active
- **Тогда** сессия открыта и быстро
"""


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_sync_fixture(tmp: Path) -> Path:
    specs = tmp / "specs"
    write(specs, "main/auth/login-requirements.md", MAIN)
    write(specs, "main/_contracts/public-api.md", CONTRACTS)
    feature = "new/002-test-sync"
    write(specs, f"{feature}/spec.md", SPEC)
    write(specs, f"{feature}/plan.md", PLAN)
    write(specs, f"{feature}/testrun.md", TESTRUN)
    write(specs, f"{feature}/delta/auth/login-requirements.md", DELTA)
    # testrun свежее plan: делаем строго по mtime
    os.utime(specs / f"{feature}/plan.md", (1000000000, 1000000000))
    os.utime(specs / f"{feature}/testrun.md", (1000001000, 1000001000))

    return specs


def test_sync_end_to_end() -> None:
    with tempfile.TemporaryDirectory() as td:
        specs = build_sync_fixture(Path(td))
        proc = run_cli("sync", "002-test-sync", "--specs", str(specs))
        assert proc.returncode == 0, proc.stdout + proc.stderr
        out = proc.stdout
        assert out.endswith("вливание: OK\n"), out
        assert "записан: auth/login-requirements.md" in out, out
        assert "Status: done" in out and "фича перенесена: archive/002-test-sync" in out, out
        # main обновлён, служебных свойств нет.
        main = (specs / "main/auth/login-requirements.md").read_text(encoding="utf-8")
        assert "сессия открыта и быстро" in main, main
        assert "Change:" not in main and "Reason:" not in main, main
        assert "Source: feature:002-test-sync" in main, main
        # spec в done, папка в archive, testrun переехал с фичей.
        assert "Status: done" in (specs / "archive/002-test-sync/spec.md").read_text(encoding="utf-8")
        assert not (specs / "new/002-test-sync").exists()
        assert (specs / "archive/002-test-sync/testrun.md").is_file()
        print("OK sync-end-to-end")


def test_sync_blocks_on_stale_testrun() -> None:
    with tempfile.TemporaryDirectory() as td:
        specs = build_sync_fixture(Path(td))
        os.utime(specs / "new/002-test-sync/testrun.md", (999999000, 999999000))
        proc = run_cli("sync", "002-test-sync", "--specs", str(specs))
        assert proc.returncode == 1, proc.stdout
        assert "testrun.md старше plan.md" in proc.stdout, proc.stdout
        assert "сессия открыта и быстро" not in (specs / "main/auth/login-requirements.md").read_text(encoding="utf-8")
        assert (specs / "new/002-test-sync").is_dir()  # ничего не переехало
        print("OK sync-stale-testrun")


def main() -> None:
    test_golden()
    test_sync_end_to_end()
    test_sync_blocks_on_stale_testrun()
    print("tests: OK")


if __name__ == "__main__":
    main()
