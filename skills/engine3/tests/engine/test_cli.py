"""CLI движка с минимальным сторонним Registry и пустым профилем."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skills.engine3.adapters import FileStorage
from skills.engine3.adapters.assembly import assemble_workspace
from skills.engine3.adapters.commands.shared import CliCommandContext
from skills.engine3.adapters.inputs import load_catalog, load_profile

from skills.engine3.adapters.cli import main


class CustomRegistryTests(unittest.TestCase):
    def test_full_and_quick_with_renamed_controls_and_no_task_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            formats = root / "formats"
            formats.mkdir()
            for kind in ("spec", "plan", "testrun"):
                schema = f"{{type={kind}}}\n# <text> {{label=Document, identifiable, count=1, body=none}}\n"
                if kind == "spec":
                    schema += "Track: engine.route {count=1}\nProgress: engine.stage {count=1}\n"
                markdown = "# Schema\n\n## Registry\n\n~~~lightspec\n" + schema + "~~~\n"
                (formats / f"{kind}.md").write_bytes(markdown.replace("\n", "\r\n").encode())
            profile = root / "profile.json"
            profile.write_text('{"version": 1, "guards": []}')

            for route in ("full", "quick"):
                with self.subTest(route=route):
                    project = root / route
                    project.mkdir()

                    def run(*args, payload=""):
                        output = io.StringIO()
                        validator = load_catalog(formats)
                        storage = FileStorage(project)
                        operations, authoring = assemble_workspace(validator, storage, profile=load_profile(profile, validator))
                        with patch("skills.engine3.adapters.cli.command_context", return_value=
                                   CliCommandContext(storage, validator, operations, authoring)):
                            code = main(["--root", str(project), *args],
                                        stdin=io.StringIO(payload), stdout=output)
                        self.assertEqual(code, 0, output.getvalue())
                        return json.loads(output.getvalue())

                    run("new", "--feature", "change", "--route", route, "--input", "-", payload="# Change\n")
                    if route == "full":
                        run("transition", "--feature", "change", "approve-spec", "--confirmed")
                    run("create", "--feature", "change", "plan", "--input", "-", payload="# Work\n")
                    run("transition", "--feature", "change", "approve-plan", "--confirmed")
                    run("create", "--feature", "change", "testrun", "--input", "-", payload="# Results\n")
                    run("transition", "--feature", "change", "complete")
                    run("transition", "--feature", "change", "close", "--confirmed")
                    spec = (project / "specs/archive/change/spec.md").read_text()
                    self.assertIn(f"Track: {route}", spec)
                    self.assertIn("Progress: CLOSED", spec)
                    self.assertFalse((project / "specs/new/change").exists())


if __name__ == "__main__":
    unittest.main()
