"""Интеграционные тесты используют поставляемые процессные форматы и default-пресет."""

from functools import lru_cache
from pathlib import Path

from skills.engine3.adapters.bootstrap import load_bootstrap
from skills.engine3.adapters.configuration import ProjectConfiguration
from skills.engine3.adapters.inputs import load_profile
from skills.engine3.tests.support import OperationTestCase

SKILLS = Path(__file__).resolve().parents[3]
FORMATS = SKILLS / "formats"
PRESET = SKILLS.parent / "presets/default"
PROFILE = PRESET / "profile.md"
KNOWLEDGE = PRESET / "formats"


@lru_cache(maxsize=1)
def sdd_package():
    return load_bootstrap(ProjectConfiguration(PRESET / "lightspec.json", PRESET))


def sdd_validator():
    return sdd_package().validator


def sdd_schemas(loader):
    return list(sdd_package().definitions)


class SddWorkspaceCase(OperationTestCase):
    def process_schemas(self):
        return sdd_schemas(self.loader)

    def make_profile(self, validator):
        return load_profile(PROFILE, validator)

    def plan(self, **kwargs):
        document = super().plan(**kwargs)
        task = document.tree.parts[0].children[1].children[0]
        ranks = {name: index for index, name in enumerate(("Status", "Expected", "Review", "Implements"))}
        task.properties.sort(key=lambda prop: ranks[prop.name.text])
        return document
