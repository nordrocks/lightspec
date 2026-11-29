"""Проверить исходную тепловую основу в новой изолированной копии."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def verify() -> dict[str, object]:
    thermal = Path(__file__).resolve().parent
    repo = thermal.parents[2]
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory(prefix="lightspec-harness-") as directory:
        project = Path(directory) / "project"
        shutil.copytree(thermal / "initial", project,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".lightspec", ".filetx"))
        checks = []
        for name, command in [
            ("project_tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]),
            ("numerical_evaluator", [sys.executable, str(thermal / "evaluate.py"), str(project)]),
            ("preset_bootstrap", [sys.executable, str(repo / "skills/engine3"), "--root", str(project), "bootstrap", "--json"]),
            ("knowledge_workspace", [sys.executable, str(repo / "skills/engine3"), "--root", str(project), "validate", "--workspace"]),
            ("baseline_plan", [sys.executable, str(repo / "skills/engine3"), "--root", str(project), "validate", "specs/archive/baseline/plan.md"]),
            ("baseline_testrun", [sys.executable, str(repo / "skills/engine3"), "--root", str(project), "validate", "specs/archive/baseline/testrun.md"]),
        ]:
            process = subprocess.run(command, cwd=project, env=env, capture_output=True, text=True, timeout=60)
            output = process.stdout
            if name == "preset_bootstrap" and process.returncode == 0:
                package = json.loads(output)["data"]
                output = json.dumps({"version": package["version"], "revision": package["revision"],
                                     "markdown_characters": len(package["markdown"])}, ensure_ascii=False)
            checks.append({"name": name, "passed": process.returncode == 0,
                           "stdout": output, "stderr": process.stderr})
        return {"ok": all(item["passed"] for item in checks), "checks": checks}


if __name__ == "__main__":
    result = verify()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
