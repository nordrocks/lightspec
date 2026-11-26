"""Данные интеграционных тестов берутся только из текущего комплекта SDD."""

from pathlib import Path

from skills.engine3 import Source
from skills.engine3.adapters.inputs import load_profile
from skills.engine3.tests.support import OperationTestCase


SKILLS = Path(__file__).resolve().parents[3]
FORMATS = SKILLS / "formats"
PROFILE = SKILLS / "profiles/default.md"


def sdd_schemas(loader):
    definitions = []
    for path in sorted(FORMATS.glob("*.md")):
        source = Source(str(path), path.read_text(encoding="utf-8"))
        if "```lightspec" not in source.text:
            continue
        result = loader.parse(source)
        if not result.ok:
            raise AssertionError(result.diagnostics)
        definitions.append(result.tree)
    if not definitions:
        raise AssertionError("The shipped SDD Registry is missing")
    return definitions


class SddWorkspaceCase(OperationTestCase):
    def process_schemas(self):
        return sdd_schemas(self.loader)

    def make_profile(self, validator):
        return load_profile(PROFILE, validator)
