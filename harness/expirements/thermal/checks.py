"""Общие независимые CLI-проверки; реализация проекта не импортируется."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .resume.evaluate import compare, reference


class Checks:
    def __init__(self, project):
        self.project = Path(project).resolve()
        self.checks = []
        self.temporary = tempfile.TemporaryDirectory(prefix='thermal-feature-check-')
        self.root = Path(self.temporary.name)
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        self.env.pop('PYTHONPATH', None)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.temporary.cleanup()

    def check(self, name, action):
        try:
            action()
            self.checks.append({'name': name, 'passed': True})
        except (OSError, ValueError, TypeError, KeyError, ArithmeticError, subprocess.SubprocessError) as error:
            self.checks.append({'name': name, 'passed': False, 'error': str(error)})

    def execute(self, *args):
        result = subprocess.run([sys.executable, '-m', 'thermal', *map(str, args)], cwd=self.project,
                                env=self.env, capture_output=True, text=True, timeout=15)
        if result.returncode:
            raise ValueError(f'CLI failed ({result.returncode}): {result.stderr}')
        return result

    def continuous(self, case):
        source = self.root / 'case.json'
        source.write_text(json.dumps(case))
        compare(json.loads(self.execute('run', source).stdout), reference(case))
        output = self.root / 'result.json'
        self.execute('run', source, '--output', output)
        compare(json.loads(output.read_text()), reference(case))

    def resumed(self, case, at):
        source, saved, output = (self.root / name for name in ('case.json', 'saved.json', 'result.json'))
        source.write_text(json.dumps(case))
        self.execute('checkpoint', source, '--at', at, '--output', saved)
        source.unlink()
        before = saved.read_bytes()
        self.execute('resume', saved, '--output', output)
        compare(json.loads(output.read_text()), reference(case))
        if saved.read_bytes() != before:
            raise ValueError('Resume mutated checkpoint')

    def invalid(self, case):
        source, output = self.root / 'invalid.json', self.root / 'output.json'
        source.write_text(json.dumps(case))
        for command in (['run', str(source)], ['checkpoint', str(source), '--at', '1']):
            output.write_bytes(b'previous-output')
            result = subprocess.run([sys.executable, '-m', 'thermal', *command, '--output', str(output)],
                                    cwd=self.project, env=self.env, capture_output=True, text=True, timeout=15)
            if result.returncode == 0 or result.stdout.strip() or output.read_bytes() != b'previous-output':
                raise ValueError('Invalid configuration accepted or output overwritten')

    def result(self, areas):
        return {'version': 1, 'ok': all(c['passed'] for c in self.checks), 'checks': self.checks,
                'scope': 'Independent CLI behavior and accumulated feature compatibility',
                'review': {'status': 'pending', 'areas': areas}}
