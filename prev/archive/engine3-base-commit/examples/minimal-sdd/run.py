"""Run the synthetic full SDD cycle in a fresh temporary workspace."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[1] / "skills/engine3"
SLUG = "greeting"
TITLE = "Синтетическое приветствие"
CODE = '''def greet(name):
    return f"Hello, {name}!"
'''
CHECK = "from greeting import greet; assert greet('SDD') == 'Hello, SDD!'; assert greet('World') == 'Hello, World!'"


def command(args, **kwargs):
    result = subprocess.run(args, capture_output=True, text=True, timeout=30, **kwargs)
    if result.returncode:
        raise RuntimeError(f"Command failed: {args}\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def run(output=None):
    if output is not None and output.exists():
        raise ValueError(f"Output must be a new directory: {output}")
    with tempfile.TemporaryDirectory(prefix="lightspec-minimal-sdd-") as temporary:
        root = Path(temporary) / "project"
        base = Path(temporary) / "base"
        root.mkdir()
        base.mkdir()
        # This runner performs the agent's preparation outside the engine.
        # The initial Git commit has no files: its main/archive export is empty.
        command(["git", "init", "--quiet", str(root)])
        command(["git", "-C", str(root), "-c", "user.name=Synthetic SDD",
                 "-c", "user.email=example@localhost", "-c", "commit.gpgsign=false",
                 "commit", "--allow-empty", "--quiet", "-m", "Empty synthetic base"])
        sha = command(["git", "-C", str(root), "rev-parse", "HEAD"])
        assert command(["git", "-C", str(root), "ls-tree", "-r", "--name-only", "HEAD"]) == ""
        base_args = ["--base-root", str(base), "--base-commit", sha]
        counter = 0
        stages = []

        def cli(*args, payload=None, write=False, needs_base=False, ok=True):
            nonlocal counter
            argv = [sys.executable, str(ENGINE), "--root", str(root),
                    "--formats", str(HERE / "formats"), "--profile", str(HERE / "profile.md"), *args]
            if needs_base:
                argv.extend(base_args)
            if write:
                counter += 1
                argv.extend(["--operation-id", f"synthetic-{counter}"])
            process = subprocess.run(argv, input=json.dumps(payload, ensure_ascii=False),
                capture_output=True, text=True, timeout=30)
            value = json.loads(process.stdout)
            if process.returncode != (0 if ok else 1) or value["ok"] != ok:
                raise RuntimeError(f"Unexpected CLI result for {args}: {value}\n{process.stderr}")
            return value

        active = root / "specs/new" / SLUG
        archive = root / "specs/archive" / SLUG

        def stage():
            spec = (archive if archive.exists() else active) / "spec.md"
            status = next(line.removeprefix("Status: ") for line in spec.read_text().splitlines()
                          if line.startswith("Status: "))
            stages.append(status)
            print(status, flush=True)

        schemas = cli("schema")["data"]
        assert set(schemas) == {"spec", "plan", "testrun"}
        feature = cli("new", SLUG, "--route", "full", "--input", "-", write=True, needs_base=True,
            payload={"label": "Header", "title": TITLE, "children": [
                {"label": "Context", "body": "Нужна функция greet(name), возвращающая приветствие. Это синтетический пример процесса без изменения знаний."},
                {"label": "Scope", "body": "Добавить greeting.py и проверить два имени. Новые документы знаний и delta не требуются."}]})["data"]["ids"][0]
        stage()
        cli("check", SLUG, "--event", "approve-spec", needs_base=True)
        cli("transition", SLUG, "approve-spec", "--confirmed", write=True, needs_base=True)
        stage()
        created = cli("create", SLUG, "plan", "--input", "-", write=True, needs_base=True,
            payload={"label": "Header", "title": "План приветствия", "children": [
                {"label": "TechnicalSolution", "body": "Одна чистая функция Python возвращает строку. Проверка запускается отдельным процессом Python."},
                {"label": "Tasks", "children": [
                    {"label": "Task", "title": "Добавить greet и проверить результат",
                     "properties": {"Status": {"symbol": "pending"},
                                    "Expected": "Для SDD и World возвращаются Hello, SDD! и Hello, World!",
                                    "Review": "Запустить две проверки assert отдельным процессом Python."},
                     "body": "Создать greeting.py. Задача меняет только код, поэтому Implements не нужен."}]}]})
        plan_id, task_id = created["data"]["ids"]
        cli("check", SLUG, "--event", "approve-plan", needs_base=True)
        cli("transition", SLUG, "approve-plan", "--confirmed", write=True, needs_base=True)
        stage()
        # A meaningful negative check: an approved plan alone is not implementation.
        blocked = cli("check", SLUG, "--event", "complete", needs_base=True, ok=False)
        assert any(item["code"] == "operation.missing_file" and "testrun.md" in item["message"]
                   for item in blocked["diagnostics"]), blocked
        (root / "greeting.py").write_text(CODE)
        command([sys.executable, "-c", CHECK], cwd=root)
        ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
        plan = active / "plan.md"
        original = plan.read_text()
        assert original.count("Status: pending") == 1
        plan.write_text(original.replace("Status: pending", "Status: done", 1))
        cli("create", SLUG, "testrun", "--input", "-", write=True, needs_base=True,
            payload={"label": "Header", "title": "Проверки приветствия", "children": [
                {"label": "Check", "title": "Два приветствия",
                 "properties": {"Task": {"ref": task_id, "label": "Добавить greet и проверить результат"},
                                "Result": {"symbol": "passed"}, "Ran": ran},
                 "body": f"Выполнено отдельным процессом из корня проекта:\n\n```sh\npython3 -c \"{CHECK}\"\n```\n\nОбе проверки завершились успешно, код выхода 0."}]})
        cli("check", SLUG, "--event", "complete", needs_base=True)
        cli("transition", SLUG, "complete", write=True, needs_base=True)
        stage()
        cli("check", SLUG, "--event", "close", needs_base=True)
        cli("transition", SLUG, "close", "--confirmed", write=True, needs_base=True)
        stage()
        assert stages == ["DRAFT", "SPEC_APPROVED", "PLAN_APPROVED", "IMPLEMENTED", "CLOSED"]
        assert not active.exists()
        assert {p.name for p in archive.iterdir()} == {"spec.md", "plan.md", "testrun.md"}
        assert not (root / "specs/main").exists()
        for path in archive.glob("*.md"):
            cli("validate", str(path))
        cli("graph")  # Read the closed archive through normal workspace loading.
        report = {"route": "full", "formats": sorted(schemas), "stages": stages,
                  "feature": feature, "plan": plan_id, "task": task_id, "base_commit": sha,
                  "code_check": {"command": f'python3 -c "{CHECK}"', "exit_code": 0, "ran": ran},
                  "guard_check": "complete rejected without testrun",
                  "delta": False, "final_documents": sorted(p.name for p in archive.iterdir())}
        if output is not None:
            output.mkdir(parents=True)
            shutil.copyfile(root / "greeting.py", output / "greeting.py")
            shutil.copytree(root / "specs", output / "specs")
            (output / "cycle.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Export the finished example to a new directory")
    args = parser.parse_args()
    result = run(args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
