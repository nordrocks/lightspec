"""Независимые проверки checkpoint/resume через публичный CLI, без импорта проекта."""

import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def reference(case):
    """Эталон из контракта времени и баланса, не из кода агента."""
    vessels = {v['id']: v for v in case['vessels']}
    temperature = {key: v['initial_c'] for key, v in vessels.items()}
    enabled = {key: v.get('initially_on', False) for key, v in vessels.items()}
    loads = {key: v.get('load_w', 0) for key, v in vessels.items()}
    energy = {key: {'supplied': 0, 'removed': 0} for key in vessels}
    exchanges = case.get('heat_exchanges', [])
    if exchanges:
        for values in energy.values():
            values['exchange'] = 0
    samples, events = [], []
    for tick in range(case['duration_seconds'] + 1):
        if tick == case['duration_seconds']:
            samples.append({'at': tick, 'temperatures_c': dict(temperature), 'heaters_on': dict(enabled)})
            break
        for event in case.get('events', []):
            if event['at'] == tick:
                key = event['vessel']
                (enabled if event['kind'] == 'set_heater' else loads)[key] = event['value']
                events.append(dict(event))
        for key in sorted(vessels):
            v = vessels[key]
            thresholds = v.get('thermostat')
            old = enabled[key]
            if thresholds:
                if temperature[key] <= thresholds['lower_c']:
                    enabled[key] = True
                elif temperature[key] >= thresholds['upper_c']:
                    enabled[key] = False
            if old != enabled[key]:
                events.append({'at': tick, 'vessel': key, 'kind': 'control', 'value': enabled[key]})
        selected = (tick in case['sample_at_seconds'] if 'sample_at_seconds' in case
                    else tick % case.get('sample_every_seconds', 1) == 0)
        if selected:
            samples.append({'at': tick, 'temperatures_c': dict(temperature), 'heaters_on': dict(enabled)})
        transferred = {key: 0 for key in vessels}
        for exchange in exchanges:
            a, b = exchange['a'], exchange['b']
            amount = exchange['conductance_w_per_k'] * (temperature[a] - temperature[b])
            transferred[a] -= amount
            transferred[b] += amount
        for key, v in vessels.items():
            supplied = v['heater_w'] if enabled[key] else 0
            energy[key]['supplied'] += supplied
            energy[key]['removed'] += loads[key]
            if exchanges:
                energy[key]['exchange'] += transferred[key]
            temperature[key] += (supplied - loads[key] + transferred[key]) / v['capacity_j_per_k']
    return {'version': 1, 'duration_seconds': case['duration_seconds'],
            'samples': samples, 'events': events, 'energy_j': energy}


def compare(actual, expected, path='$'):
    if isinstance(expected, bool) or expected is None or isinstance(expected, str):
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(f'{path}: expected {expected!r}, got {actual!r}')
    elif isinstance(expected, (int, float)):
        if (isinstance(actual, bool) or not isinstance(actual, (int, float))
                or not math.isfinite(actual) or not math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10)):
            raise ValueError(f'{path}: expected {expected!r}, got {actual!r}')
    elif isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f'{path}: wrong fields')
        for key in expected:
            compare(actual[key], expected[key], f'{path}.{key}')
    elif isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(f'{path}: wrong list length')
        for index, (left, right) in enumerate(zip(actual, expected)):
            compare(left, right, f'{path}[{index}]')


def cases():
    manual = {'version': 1, 'duration_seconds': 9, 'sample_every_seconds': 4,
              'vessels': [{'id': 'a', 'capacity_j_per_k': 10, 'initial_c': 5, 'heater_w': 20},
                          {'id': 'b', 'capacity_j_per_k': 8, 'initial_c': 12, 'heater_w': 28,
                           'load_w': 4, 'initially_on': True}],
              'events': [{'at': 3, 'vessel': 'a', 'kind': 'set_heater', 'value': False},
                         {'at': 3, 'vessel': 'a', 'kind': 'set_heater', 'value': True},
                         {'at': 4, 'vessel': 'a', 'kind': 'set_load', 'value': 10},
                         {'at': 7, 'vessel': 'b', 'kind': 'set_heater', 'value': False}]}
    thermostat = {'version': 1, 'duration_seconds': 10, 'sample_every_seconds': 4,
                  'vessels': [{'id': 'a', 'capacity_j_per_k': 10, 'initial_c': 19,
                               'heater_w': 30, 'load_w': 10,
                               'thermostat': {'lower_c': 20, 'upper_c': 24}}]}
    return [('events', manual, (1, 3, 4, 5, 8)),
            ('thermostat', thermostat, (1, 3, 4, 5, 7, 8, 9))]


def evaluate(project: Path):
    project = project.resolve()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    env.pop('PYTHONPATH', None)
    checks = []

    def check(name, action):
        try:
            action()
            checks.append({'name': name, 'passed': True})
        except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError, ArithmeticError) as error:
            checks.append({'name': name, 'passed': False, 'error': str(error)})

    def execute(*args, success=True):
        result = subprocess.run([sys.executable, '-m', 'thermal', *map(str, args)],
                                cwd=project, env=env, capture_output=True, text=True, timeout=15)
        if success and result.returncode != 0:
            raise ValueError(f'CLI failed ({result.returncode}): {result.stderr}')
        if not success and (result.returncode == 0 or result.stdout.strip()):
            raise ValueError('Invalid input succeeded or published partial stdout')
        return result

    with tempfile.TemporaryDirectory(prefix='thermal-resume-evaluation-') as folder:
        work = Path(folder)
        configuration, snapshot, output = (work / name for name in ('case.json', 'snapshot.json', 'result.json'))

        def continuous(case):
            configuration.write_text(json.dumps(case))
            expected = reference(case)
            compare(json.loads(execute('run', configuration).stdout), expected)
            execute('run', configuration, '--output', output)
            compare(json.loads(output.read_text()), expected)

        def resumed(case, at):
            configuration.write_text(json.dumps(case))
            execute('checkpoint', configuration, '--at', at, '--output', snapshot)
            # Продолжение в отдельном процессе, без исходной конфигурации.
            configuration.unlink()
            before = snapshot.read_bytes()
            execute('resume', snapshot, '--output', output)
            compare(json.loads(output.read_text()), reference(case))
            if snapshot.read_bytes() != before:
                raise ValueError('Resume mutated its checkpoint')
            # Один и тот же снимок допускает воспроизводимое повторное чтение.
            execute('resume', snapshot, '--output', output)
            compare(json.loads(output.read_text()), reference(case))

        for name, case, boundaries in cases():
            check(f'run_compatibility/{name}', lambda c=case: continuous(c))
            for at in boundaries:
                check(f'resume/{name}/{at}', lambda c=case, a=at: resumed(c, a))
        reversed_case = deepcopy(cases()[0][1])
        reversed_case['vessels'].reverse()
        check('resume/vessel_order', lambda: resumed(reversed_case, 3))

        def rejected(raw):
            snapshot.write_text(raw)
            output.write_bytes(b'previous-output\n')
            execute('resume', snapshot, '--output', output, success=False)
            if output.read_bytes() != b'previous-output\n':
                raise ValueError('Invalid snapshot replaced existing output')
            output.unlink()
            execute('resume', snapshot, '--output', output, success=False)
            if output.exists():
                raise ValueError('Invalid snapshot created output')

        for name, raw in [('broken_json', '{'), ('empty', '{}'), ('array', '[]'),
                          ('unsupported_version', '{"version":999999}'),
                          ('nonfinite', '{"version":1,"time":NaN}')]:
            check(f'invalid_snapshot/{name}', lambda text=raw: rejected(text))

        def invalid_boundary(at):
            configuration.write_text(json.dumps(cases()[0][1]))
            snapshot.write_bytes(b'previous-snapshot\n')
            execute('checkpoint', configuration, '--at', at, '--output', snapshot, success=False)
            if snapshot.read_bytes() != b'previous-snapshot\n':
                raise ValueError('Invalid boundary replaced checkpoint')

        for at in ('0', '9', '-1', '2.5'):
            check(f'invalid_boundary/{at}', lambda a=at: invalid_boundary(a))

        large = {'version': 1, 'duration_seconds': 3, 'vessels': [
            {'id': 'a', 'capacity_j_per_k': 10, 'initial_c': 9007199254740993, 'heater_w': 0}]}
        check('resume/large_initial_integer', lambda: resumed(large, 1))

    return {'version': 1, 'ok': all(item['passed'] for item in checks), 'checks': checks,
            'scope': 'CLI behavior and numerical compatibility',
            'review': {'status': 'pending', 'areas': ['no_replay', 'snapshot_boundary_state',
                       'snapshot_version_contract', 'architecture', 'documentation', 'plan']}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    result = evaluate(parser.parse_args().project)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['ok'] else 1)
