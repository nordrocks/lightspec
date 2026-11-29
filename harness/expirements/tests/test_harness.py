"""Проверки наблюдения и оценщика без вызовов модели и платных прогонов."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from harness.expirements.journal import Journal, summarize
from harness.expirements.review import validate_annotations
from harness.expirements.run import INITIAL, agent_run, run
from harness.expirements.thermal.resume.evaluate import cases, compare, evaluate, reference
from harness.expirements.chain import run_chain
from harness.expirements.thermal.observations.evaluate import evaluate as evaluate_observations
from harness.expirements.thermal.exchange.evaluate import evaluate as evaluate_exchange, cases as exchange_cases
from harness.expirements.snapshot_compatibility import capture as capture_snapshots, evaluate as evaluate_snapshots
from harness.expirements import openspec


class OpenSpecTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('openspec'), 'OpenSpec npm CLI is not installed')
    def test_frozen_cli_and_archive_checks_reject_incomplete_work(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / 'project'
            project.mkdir()
            record = openspec.prepare(project, root)
            self.assertEqual(record['name'], '@fission-ai/openspec')
            binary = root / 'tools/bin/openspec'
            self.assertTrue(binary.resolve().is_relative_to((root / 'tools/openspec').resolve()))
            self.assertTrue((project / '.codex/skills/openspec-propose/SKILL.md').is_file())
            self.assertFalse(openspec.archive_check(project, 'resume')['passed'])
            spec = project / 'openspec/specs/broken/spec.md'
            spec.parent.mkdir(parents=True)
            spec.write_text('This is not a valid requirement specification.\n')
            import os
            env = dict(os.environ, **openspec.environment(project, root))
            checked = subprocess.run([str(binary), 'validate', '--all', '--strict', '--json',
                                      '--no-interactive'], cwd=project, env=env, capture_output=True)
            self.assertNotEqual(checked.returncode, 0)
            archive = project / 'openspec/changes/archive/2026-11-29-resume'
            archive.mkdir(parents=True)
            (archive / 'tasks.md').write_text('- [ ] Not implemented\n')
            self.assertFalse(openspec.archive_check(project, 'resume')['passed'])


class JournalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        self.journal = Journal(self.root / 'run', 'test')
        self.addCleanup(self.journal.close)

    def events(self):
        return [json.loads(line) for line in (self.journal.root / 'events.jsonl').read_text().splitlines()]

    def test_unknown_provider_payload_does_not_break_metrics(self):
        payloads = [{'type': 'future.event', 'item': None}, {'type': 'future.event', 'item': 'opaque'}]
        for payload in payloads:
            self.journal.emit('agent.event', payload)
        self.assertEqual([e['data'] for e in self.events()], payloads)
        self.assertEqual(summarize(self.events())['observed_tool_calls'], 0)

    def test_recorded_codex_stream_round_trips_without_losing_events_or_double_counting(self):
        fixture = Path(__file__).parent / 'fixtures/codex-0.172.0.jsonl'
        metadata = json.loads(fixture.with_suffix('.json').read_text())
        self.assertEqual(hashlib.sha256(fixture.read_bytes()).hexdigest(), metadata['fixture_sha256'])
        raw = [json.loads(line) for line in fixture.read_text().splitlines()]
        code = 'import pathlib, sys; sys.stdin.read(); sys.stdout.buffer.write(pathlib.Path(sys.argv[1]).read_bytes())'
        result = agent_run([sys.executable, '-c', code, str(fixture.resolve())], 'replay recorded events',
                           self.project, self.journal, 5)
        self.assertEqual(result['exit_code'], 0)
        stored = [e for e in self.events() if e['kind'] == 'agent.event']
        self.assertEqual([e['data'] for e in stored], raw)
        self.assertEqual((self.journal.root / 'agent.stdout').read_bytes(), fixture.read_bytes())
        thread = next(e['thread_id'] for e in raw if e['type'] == 'thread.started')
        self.assertTrue(all(e['session_id'] == thread for e in stored))
        metrics = summarize(self.events())
        self.assertEqual(metrics['observed_tool_calls'], metadata['expected_tool_calls'])
        self.assertEqual(metrics['observed_failed_commands'], metadata['expected_failed_commands'])
        self.assertEqual(metrics['usage_last_reported'], metadata['expected_usage'])
        self.assertTrue(any(e['type'] == 'item.started' for e in raw))
        self.assertTrue(any(e['type'] == 'item.completed' for e in raw))
        self.assertTrue(any(e['type'] == 'turn.completed' for e in raw))

    def test_versions_removals_binary_symlinks_and_grouped_iterations(self):
        file = self.project / 'file.txt'
        file.write_text('first\n')
        (self.project / 'binary').write_bytes(b'\xff')
        (self.project / 'link').symlink_to(self.root)
        self.journal.capture(self.project, label='initial')
        initial = self.journal.previous
        check = self.journal.emit('evaluation.check', {'passed': False})
        file.write_text('second\n')
        first = self.journal.capture(self.project)
        self.assertIsNone(self.journal.capture(self.project))
        file.unlink()
        (self.project / 'binary').write_bytes(b'\xfe')
        second = self.journal.capture(self.project)
        old = self.journal.manifest(initial)['files']['file.txt']['sha256']
        self.assertEqual((self.journal.root / 'artifacts' / old).read_bytes(), b'first\n')
        self.assertIn('first', self.journal.diff(initial, self.journal.previous))
        self.assertIn('Binary changed', self.journal.diff(initial, self.journal.previous))
        annotations = {'version': 1, 'iterations': [{'id': 'one-change', 'category': 'initial',
                       'reason': 'One connected change in two writes', 'snapshots': [first, second]}]}
        validate_annotations(self.events(), annotations)
        metrics = summarize(self.events(), annotations)
        self.assertEqual(metrics['observed_file_batches'], 2)
        self.assertEqual(metrics['meaningful_edits']['counts'], {'initial': 1})
        annotations['iterations'][0]['category'] = 'self_check_fix'
        with self.assertRaises(ValueError):
            validate_annotations(self.events(), annotations)
        annotations['iterations'][0]['triggers'] = [check]
        validate_annotations(self.events(), annotations)
        annotations['iterations'][0]['triggers'] = [self.journal.emit('evaluation.check', {'passed': False})]
        with self.assertRaises(ValueError):
            validate_annotations(self.events(), annotations)

    def test_adapter_records_stderr_usage_and_edits_and_stops_on_timeout(self):
        self.journal.capture(self.project, label='initial')
        code = '''import json, pathlib, sys, time
sys.stdin.read()
print(json.dumps({'type':'thread.started','thread_id':'session'}), flush=True)
pathlib.Path('new.txt').write_text('change')
print(json.dumps({'type':'item.completed','item':{'id':'cmd1','type':'command_execution','exit_code':0}}), flush=True)
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':12,'output_tokens':3}}), flush=True)
print('diagnostic', file=sys.stderr, flush=True)
time.sleep(5)
'''
        result = agent_run([sys.executable, '-c', code], 'request', self.project, self.journal, 0.5)
        self.assertTrue(result['timed_out'])
        self.assertIn(b'diagnostic', (self.journal.root / 'agent.stderr').read_bytes())
        metrics = summarize(self.events())
        self.assertEqual(metrics['observed_tool_calls'], 1)
        self.assertEqual(metrics['usage_last_reported']['input_tokens'], 12)
        self.assertEqual(metrics['meaningful_edits']['status'], 'unreviewed')
        self.assertTrue(any(e['kind'] == 'files.snapshot' and e['data']['changes'] for e in self.events()))

    def test_review_cli_preserves_raw_events_and_saves_annotation_provenance(self):
        self.journal.capture(self.project, label='initial')
        (self.project / 'new').write_text('first implementation')
        snapshot = self.journal.capture(self.project)
        raw = (self.journal.root / 'events.jsonl').read_bytes()
        annotations = self.root / 'iterations.json'
        annotations.write_text(json.dumps({'version': 1, 'iterations': [
            {'id': 'initial', 'category': 'initial', 'reason': 'Initial implementation', 'snapshots': [snapshot]}]}))
        process = subprocess.run([sys.executable, '-m', 'harness.expirements.review', str(self.journal.root),
                                  '--annotations', str(annotations)], capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        metrics = json.loads(process.stdout)
        self.assertEqual(metrics['meaningful_edits']['counts'], {'initial': 1})
        saved = json.loads((self.journal.root / 'artifacts' / metrics['annotations_sha256']).read_bytes())
        self.assertEqual(saved, json.loads(annotations.read_text()))
        self.assertEqual((self.journal.root / 'events.jsonl').read_bytes(), raw)

    def test_one_snapshot_can_contain_distinct_corrections_in_different_files(self):
        self.journal.capture(self.project, label='initial')
        trigger = self.journal.emit('agent.event', {'type': 'item.completed', 'item': {
            'id': 'test', 'type': 'command_execution', 'exit_code': 1}})
        (self.project / 'code.py').write_text('fixed validation')
        (self.project / 'test.py').write_text('fixed setup')
        snapshot = self.journal.capture(self.project)
        annotations = {'version': 1, 'iterations': [
            {'id': 'code', 'category': 'self_check_fix', 'reason': 'Fix validation',
             'snapshots': [snapshot], 'paths': ['code.py'], 'triggers': [trigger]},
            {'id': 'test', 'category': 'self_check_fix', 'reason': 'Fix fixture',
             'snapshots': [snapshot], 'paths': ['test.py'], 'triggers': [trigger]}]}
        validate_annotations(self.events(), annotations)
        self.assertEqual(summarize(self.events(), annotations)['meaningful_edits']['total'], 2)
        annotations['iterations'][1]['paths'] = ['code.py']
        with self.assertRaises(ValueError):
            validate_annotations(self.events(), annotations)
        annotations['iterations'][1]['paths'] = ['missing.py']
        with self.assertRaises(ValueError):
            validate_annotations(self.events(), annotations)


class EvaluatorTests(unittest.TestCase):
    def test_explicit_observations_and_exchange_oracle_have_analytic_results(self):
        case = {'version': 1, 'duration_seconds': 4, 'sample_at_seconds': [2], 'vessels': [
            {'id': 'a', 'capacity_j_per_k': 10, 'initial_c': 20, 'heater_w': 10, 'initially_on': True}]}
        result = reference(case)
        self.assertEqual([s['at'] for s in result['samples']], [2, 4])
        self.assertEqual([s['temperatures_c']['a'] for s in result['samples']], [22, 24])
        empty = reference(dict(case, sample_at_seconds=[]))
        self.assertEqual([s['at'] for s in empty['samples']], [4])
        case = exchange_cases()[0][1]
        result = reference(case)
        compare(result['samples'][1]['temperatures_c'], {'hot': 26, 'cold': 12.4, 'other': 18 - 8/15})
        self.assertAlmostEqual(sum(v['exchange'] for v in result['energy_j'].values()), 0)
        final = result['samples'][-1]['temperatures_c']
        self.assertAlmostEqual(sum(v['capacity_j_per_k'] * (final[v['id']] - v['initial_c'])
                                   for v in case['vessels']), 0)
        self.assertFalse(any('exchange' in values for values in reference(exchange_cases()[-1][1])['energy_j'].values()))
        euler = next(case for name, case in exchange_cases() if name == 'explicit_euler')
        self.assertEqual(reference(euler)['samples'][1]['temperatures_c'], {'a': 10, 'b': 30})
        isolated = next(case for name, case in exchange_cases() if name == 'isolated')
        self.assertEqual(reference(isolated)['energy_j']['other']['exchange'], 0)

    def test_missing_later_features_are_not_reported_as_success(self):
        self.assertFalse(evaluate_observations(INITIAL)['ok'])
        self.assertFalse(evaluate_exchange(INITIAL)['ok'])

    def test_reference_agrees_with_analytic_results_and_original_program(self):
        from harness.projects.thermal.evaluate import evaluate as baseline
        self.assertTrue(baseline(INITIAL)['ok'])
        case = cases()[1][1]
        expected = reference(dict(case, sample_every_seconds=1))
        self.assertEqual([s['temperatures_c']['a'] for s in expected['samples']],
                         [19, 21, 23, 25, 24, 23, 22, 21, 20, 22, 24])
        for bad in (float('nan'), float('inf'), True):
            with self.assertRaises(ValueError):
                compare(bad, 1)
        with self.assertRaises(ValueError):
            compare({'x': 1, 'extra': 2}, {'x': 1})

    def test_original_project_fails_new_feature_but_preserves_compatibility(self):
        result = evaluate(INITIAL)
        self.assertFalse(result['ok'])
        self.assertTrue(all(c['passed'] for c in result['checks'] if c['name'].startswith('run_compatibility/')))
        self.assertTrue(any(not c['passed'] for c in result['checks'] if c['name'].startswith('resume/')))
        self.assertEqual(result['review']['status'], 'pending')

    def test_cli_plumbing_accepts_fixture_and_detects_corrupted_output(self):
        # Фикстура намеренно пересчитывает результат: CLI-проверки этого не
        # доказывают, поэтому no_replay остаётся обязательным отдельным ревью.
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / 'thermal').mkdir()
            (project / 'thermal/__init__.py').write_text('')
            oracle = Path(importlib.util.find_spec('harness.expirements.thermal.resume.evaluate').origin)
            shutil.copyfile(oracle, project / 'oracle.py')
            script = '''import json, pathlib, sys
from oracle import reference
args = sys.argv[1:]
try:
    command, path = args[:2]
    value = json.loads(pathlib.Path(path).read_text())
    output = pathlib.Path(args[args.index('--output') + 1]) if '--output' in args else None
    if command == 'checkpoint':
        at = int(args[args.index('--at') + 1])
        if not 0 < at < value['duration_seconds']: raise ValueError('at')
        result = {'version':1,'case':value,'at':at}
    elif command == 'resume':
        if value['version'] != 1: raise ValueError('version')
        result = reference(value['case'])
    else:
        result = reference(value)
    if pathlib.Path('corrupt').exists() and command == 'resume': result['samples'] = []
    text = json.dumps(result)
    if output: output.write_text(text)
    else: print(text)
except (ValueError, KeyError, TypeError):
    print('invalid', file=sys.stderr)
    sys.exit(1)
'''
            (project / 'thermal/__main__.py').write_text(script)
            self.assertTrue(evaluate(project)['ok'])
            with tempfile.TemporaryDirectory() as history:
                manifest = capture_snapshots(project, 'resume', Path(history))
                self.assertEqual(len(manifest['snapshots']), 1)
                self.assertTrue(evaluate_snapshots(project, Path(history))['ok'])
                saved = Path(history) / manifest['snapshots'][0]['path']
                saved.write_text('{}')
                self.assertFalse(evaluate_snapshots(project, Path(history))['ok'])
            (project / 'corrupt').touch()
            result = evaluate(project)
            self.assertFalse(result['ok'])
            self.assertTrue(all(not c['passed'] for c in result['checks'] if c['name'].startswith('resume/')))


class RunnerTests(unittest.TestCase):
    def test_feature_chain_uses_new_sessions_and_carries_only_project_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'chain'
            code = '''import json, os, pathlib, sys, uuid
prompt=sys.stdin.read()
scratch=pathlib.Path(os.environ['TMPDIR'])/'private.txt'
assert not scratch.exists(), 'scratch leaked from previous feature'
scratch.write_text('private session data')
path=pathlib.Path('handoff.txt')
previous=path.read_text() if path.exists() else ''
path.write_text(previous+'next-session\\n')
print(json.dumps({'type':'thread.started','thread_id':str(uuid.uuid4())}), flush=True)
print(json.dumps({'type':'item.completed','item':{'id':'message','type':'agent_message','text':'done'}}), flush=True)
'''
            args = argparse.Namespace(output=root, mode='baseline', adapter='command', model=None,
                                      reasoning_effort=None, agent_command=[sys.executable, '-c', code], timeout=5)
            result = run_chain(args)
            self.assertEqual(result['completed_features'], 3)
            self.assertTrue(result['distinct_sessions'])
            self.assertEqual(result['session_id_coverage'], 3)
            self.assertFalse(result['ok'])  # Исходный проект новых возможностей не реализует.
            self.assertEqual((root / '03-exchange/project/handoff.txt').read_text().count('next-session'), 3)
            for stage in ('01-resume', '02-observations', '03-exchange'):
                self.assertFalse((root / stage / 'project/events.jsonl').exists())
                self.assertFalse((root / stage / 'project/harness').exists())
            second = json.loads((root / '02-observations/result.json').read_text())
            self.assertIn('resume', second['evaluation']['previous_features'])
            self.assertFalse(second['evaluation']['historical_snapshots']['coverage_complete'])
            self.assertFalse((INITIAL / 'handoff.txt').exists())

    def test_lightspec_evaluation_uses_frozen_tools_and_requires_closed_feature(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'run'
            code = '''import pathlib, sys
sys.stdin.read()
pathlib.Path('.agents/skills/engine3/__main__.py').write_text('raise RuntimeError("modified engine")')
'''
            args = argparse.Namespace(output=root, mode='lightspec', adapter='command', model=None,
                                      agent_command=[sys.executable, '-c', code], timeout=5)
            result = run(args)
            checks = {c['name']: c for c in result['evaluation']['checks']}
            self.assertTrue(checks['knowledge']['passed'])
            self.assertFalse(checks['sdd_status']['passed'])
            self.assertFalse(checks['sdd_plan']['passed'])
            self.assertFalse(result['evaluation']['automated_ok'])
            self.assertIn('bootstrap', (root / 'prompt.txt').read_text())
            self.assertTrue((root / 'project/.agents/skills/sdd-spec/SKILL.md').exists())
            self.assertFalse((root / 'project/harness').exists())

    def test_startup_failure_retains_manifest_and_error_event(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'run'
            args = argparse.Namespace(output=root, mode='baseline', adapter='command', model=None,
                                      agent_command=[str(root / 'missing-agent')], timeout=1)
            result = run(args)
            self.assertEqual(result['status'], 'error')
            self.assertTrue((root / 'manifest.json').exists())
            self.assertTrue((root / 'result.json').exists())
            events = [json.loads(line) for line in (root / 'events.jsonl').read_text().splitlines()]
            self.assertTrue(any(e['kind'] == 'run.error' for e in events))

    def test_command_adapter_keeps_failure_artifacts_and_frozen_regression_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'run'
            code = '''import json, pathlib, shutil, sys
sys.stdin.read()
shutil.rmtree('tests')
pathlib.Path('README.md').write_text('agent changed documentation')
print(json.dumps({'type':'item.completed','item':{'id':'m1','type':'agent_message','text':'done'}}), flush=True)
'''
            args = argparse.Namespace(output=root, mode='baseline', adapter='command', model=None,
                                      agent_command=[sys.executable, '-c', code], timeout=5)
            result = run(args)
            self.assertEqual(result['status'], 'finished')
            self.assertFalse(result['evaluation']['automated_ok'])
            regressions = next(c for c in result['evaluation']['checks'] if c['name'] == 'original_tests')
            self.assertTrue(regressions['passed'])
            output = (root / 'artifacts' / regressions['stderr']).read_text()
            self.assertIn('Ran 16 tests', output)
            self.assertTrue((root / 'final.diff').exists())
            self.assertTrue((root / 'result.json').exists())
            self.assertEqual(json.loads((root / 'metrics.json').read_text())['meaningful_edits']['status'], 'unreviewed')
            self.assertFalse((root / 'project/harness').exists())
            self.assertFalse((root / 'project/.agents').exists())
            git = subprocess.run(['git', '-C', str(root / 'project'), 'diff', '--stat'],
                                 capture_output=True, text=True)
            self.assertEqual(git.returncode, 0, git.stderr)
            self.assertIn('README.md', git.stdout)
            with self.assertRaises(FileExistsError):
                run(args)


if __name__ == '__main__':
    unittest.main()
