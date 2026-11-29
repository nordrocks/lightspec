"""Независимая проверка CLI теплового проекта без импорта его реализации."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def evaluate(project: Path) -> dict[str, object]:
    results = []
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    def execute(configuration):
        with tempfile.TemporaryDirectory(prefix="thermal-evaluation-") as directory:
            path = Path(directory) / "case.json"
            path.write_text(json.dumps(configuration), encoding="utf-8")
            process = subprocess.run([sys.executable, "-m", "thermal", "run", str(path)],
                cwd=project, env=env, capture_output=True, text=True, timeout=15)
            if process.returncode != 0:
                raise AssertionError(f"CLI failed: {process.stderr}")
            return json.loads(process.stdout)

    def case(name, check):
        try:
            check()
            results.append({"name": name, "passed": True})
        except (AssertionError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError, OSError) as error:
            results.append({"name": name, "passed": False, "error": str(error)})

    def close(actual, expected):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool) or not math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10):
            raise AssertionError(f"Expected {expected}, observed {actual}")

    def constant_power():
        result = execute({"version": 1, "duration_seconds": 7,
            "vessels": [{"id": "a", "capacity_j_per_k": 8, "initial_c": 12,
                         "heater_w": 28, "load_w": 4, "initially_on": True}]})
        if len(result["samples"]) != 8:
            raise AssertionError("Expected all second boundaries")
        for time, sample in enumerate(result["samples"]):
            close(sample["at"], time)
            close(sample["temperatures_c"]["a"], 12 + 3 * time)
        close(result["energy_j"]["a"]["supplied"], 196)
        close(result["energy_j"]["a"]["removed"], 28)

    def scheduled_power():
        result = execute({"version": 1, "duration_seconds": 6,
            "vessels": [{"id": "a", "capacity_j_per_k": 10, "initial_c": 5, "heater_w": 20}],
            "events": [{"at": 1, "vessel": "a", "kind": "set_heater", "value": False},
                       {"at": 1, "vessel": "a", "kind": "set_heater", "value": True},
                       {"at": 3, "vessel": "a", "kind": "set_load", "value": 10},
                       {"at": 4, "vessel": "a", "kind": "set_heater", "value": False}]})
        if len(result["samples"]) != 7:
            raise AssertionError("Wrong number of scheduled samples")
        for sample, expected in zip(result["samples"], [5, 5, 7, 9, 10, 9, 8]):
            close(sample["temperatures_c"]["a"], expected)
        close(result["energy_j"]["a"]["supplied"], 60)
        close(result["energy_j"]["a"]["removed"], 30)
        if [e["value"] for e in result["events"]] != [False, True, 10, False]:
            raise AssertionError("Command order or completeness changed")

    def thermostat():
        configuration = {"version": 1, "duration_seconds": 10,
            "vessels": [{"id": "a", "capacity_j_per_k": 10, "initial_c": 19,
                         "heater_w": 30, "load_w": 10, "thermostat": {"lower_c": 20, "upper_c": 24}}]}
        dense = execute(configuration)
        expected = [19, 21, 23, 25, 24, 23, 22, 21, 20, 22, 24]
        if len(dense["samples"]) != len(expected):
            raise AssertionError("Wrong number of samples")
        for sample, value in zip(dense["samples"], expected):
            close(sample["temperatures_c"]["a"], value)
        if [(e["at"], e["value"]) for e in dense["events"]] != [(0, True), (3, False), (8, True)]:
            raise AssertionError("Hysteresis transitions changed")
        sparse = execute(dict(configuration, sample_every_seconds=4))
        if sparse["samples"] != [s for s in dense["samples"] if s["at"] in {0, 4, 8, 10}]:
            raise AssertionError("Sampling changed the trajectory or terminal observation")
        if sparse["events"] != dense["events"] or sparse["energy_j"] != dense["energy_j"]:
            raise AssertionError("Sampling changed control or energy")

    case("constant_power_and_energy", constant_power)
    case("scheduled_power_and_command_order", scheduled_power)
    case("hysteresis_and_sampling_independence", thermostat)
    return {"ok": all(item["passed"] for item in results), "checks": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    result = evaluate(parser.parse_args().project.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
