"""Снимки старых версий создаются до следующей фичи и не передаются агенту."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from .thermal.checks import Checks
from .thermal.resume.evaluate import cases as original_cases, compare, reference
from .thermal.observations.evaluate import cases as observation_cases


def capture(project, stage, directory):
    directory = Path(directory)
    directory.mkdir(exist_ok=True, parents=True)
    manifest_path = directory / 'manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {'version': 1, 'snapshots': [], 'unavailable': []}
    cases = [('periodic', original_cases()[0][1])]
    if stage in ('observations', 'exchange'):
        cases.append(('selected', observation_cases()[0][1]))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    env.pop('PYTHONPATH', None)
    for name, case in cases:
        prefix = stage + '-' + name
        source = directory / (prefix + '.case.json')
        saved = directory / (prefix + '.snapshot.json')
        output = directory / (prefix + '.result.json')
        source.write_text(json.dumps(case))
        try:
            for args in (['checkpoint', str(source), '--at', '3', '--output', str(saved)],
                         ['resume', str(saved), '--output', str(output)]):
                result = subprocess.run([sys.executable, '-m', 'thermal', *args], cwd=project, env=env,
                                        capture_output=True, text=True, timeout=15)
                if result.returncode:
                    raise ValueError(result.stderr)
            compare(json.loads(output.read_text()), reference(case))
            manifest['snapshots'].append({'name': prefix, 'path': saved.name, 'configuration': case,
                                          'sha256': hashlib.sha256(saved.read_bytes()).hexdigest()})
        except (OSError, ValueError, TypeError, KeyError, ArithmeticError, subprocess.SubprocessError) as error:
            manifest['unavailable'].append({'name': prefix, 'error': str(error)})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    return manifest


def evaluate(project, directory):
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_text())
    with Checks(project) as checks:
        for entry in manifest['snapshots']:
            def check(item=entry):
                saved = directory / item['path']
                if hashlib.sha256(saved.read_bytes()).hexdigest() != item['sha256']:
                    raise ValueError('Historical checkpoint artifact was changed')
                output = checks.root / 'result.json'
                checks.execute('resume', saved, '--output', output)
                compare(json.loads(output.read_text()), reference(item['configuration']))
                if hashlib.sha256(saved.read_bytes()).hexdigest() != item['sha256']:
                    raise ValueError('Resume mutated historical checkpoint')
            checks.check(entry['name'], check)
        result = checks.result(['documentation'])
        result['coverage_complete'] = not manifest['unavailable']
        result['unavailable_predecessor_snapshots'] = manifest['unavailable']
        return result
