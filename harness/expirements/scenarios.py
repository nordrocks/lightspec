"""Публичные задания и независимые проверки последовательности фич."""

from dataclasses import dataclass
from importlib import import_module
from pathlib import Path


@dataclass(frozen=True)
class Scenario:
    name: str
    feature: str
    predecessors: tuple[str, ...] = ()

    @property
    def directory(self):
        return Path(__file__).parent / 'thermal' / self.name

    def evaluate(self, project):
        module = import_module(f'{__package__}.thermal.{self.name}.evaluate')
        return module.evaluate(project)


SCENARIOS = {
    'resume': Scenario('resume', 'checkpoint-resume'),
    'observations': Scenario('observations', 'observation-times', ('resume',)),
    'exchange': Scenario('exchange', 'heat-exchange', ('resume', 'observations')),
}
