"""Внешний контракт конфигурации, результата и ошибок."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from thermal.adapters.configuration import parse
from thermal.cli import main


CONFIG = {"version": 1, "duration_seconds": 3,
          "vessels": [{"id": "tank", "capacity_j_per_k": 10, "initial_c": 20,
                       "heater_w": 20, "initially_on": True}]}


class CliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = self.root / "case.json"
        self.config.write_text(json.dumps(CONFIG))

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_stdout_and_file_have_the_same_result(self):
        code, text, errors = self.invoke("run", str(self.config))
        self.assertEqual((code, errors), (0, ""))
        result = json.loads(text)
        self.assertEqual(result["samples"][-1]["temperatures_c"]["tank"], 26)
        output = self.root / "result.json"
        self.assertEqual(self.invoke("run", str(self.config), "--output", str(output)), (0, "", ""))
        self.assertEqual(output.read_text(), text)

    def test_failure_preserves_existing_output_and_produces_json_diagnostic(self):
        output = self.root / "result.json"
        output.write_text("previous result")
        self.config.write_text('{"version":1,"version":1}')
        code, text, errors = self.invoke("run", str(self.config), "--output", str(output))
        self.assertEqual((code, text), (1, ""))
        self.assertEqual(json.loads(errors)["code"], "invalid_configuration")
        self.assertEqual(output.read_text(), "previous result")

    def test_output_cannot_overwrite_configuration(self):
        original = self.config.read_text()
        code, _, errors = self.invoke("run", str(self.config), "--output", str(self.config))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(errors)["code"], "invalid_configuration")
        self.assertEqual(self.config.read_text(), original)

    def test_missing_input_is_an_io_error(self):
        code, text, errors = self.invoke("run", str(self.root / "absent.json"))
        self.assertEqual((code, text), (1, ""))
        self.assertEqual(json.loads(errors)["code"], "io_error")

    def test_invalid_json_structures_and_numeric_types_are_rejected(self):
        for raw in ('[]', '{"version":true}', json.dumps(dict(CONFIG, typo=1)),
                    json.dumps(dict(CONFIG, duration_seconds=True)),
                    json.dumps(dict(CONFIG, vessels=[dict(CONFIG["vessels"][0], heater_w=float("inf"))]))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse(raw)


if __name__ == "__main__":
    unittest.main()
