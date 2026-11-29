"""Изолированная рабочая копия, поток событий агента и независимая оценка результата."""

import argparse
import json
import math
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

from .journal import EXCLUDED, Journal, now, summarize
from .scenarios import SCENARIOS
from .snapshot_compatibility import evaluate as evaluate_snapshots
from . import openspec


REPO = Path(__file__).resolve().parents[2]
INITIAL = REPO / 'harness/projects/thermal/initial'


def initialize_repository(project):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    subprocess.run(['git', 'init', '--quiet', '--template=', str(project)], env=env, check=True,
                   capture_output=True, timeout=15)
    ignore = project / '.git/info/exclude'
    ignore.parent.mkdir(parents=True, exist_ok=True)
    ignore.write_text('\n'.join(sorted(EXCLUDED - {'.git'})) + '\n*.pyc\n')
    subprocess.run(['git', '-C', str(project), 'add', '-A'], env=env, check=True,
                   capture_output=True, timeout=15)
    subprocess.run(['git', '-C', str(project), '-c', 'user.name=Lightspec Harness',
                    '-c', 'user.email=harness@localhost', '-c', 'commit.gpgsign=false',
                    '-c', 'core.hooksPath=' + os.devnull, 'commit', '--quiet', '-m', 'Initial harness state'],
                   env=env, check=True, capture_output=True, timeout=15)


def terminate(process):
    if os.name == 'posix':
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    process.wait()


def agent_run(command, prompt, project, journal, timeout, env_overrides=None):
    started = time.monotonic()
    parent = journal.emit('agent.started', {'command': command, 'timeout_seconds': timeout})
    messages = queue.Queue()
    scratch = project / '.harness_tmp'
    scratch.mkdir(exist_ok=True)
    env = dict(os.environ, TMPDIR=str(scratch.resolve()))
    env.update(env_overrides or {})
    process = subprocess.Popen(command, cwd=project, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=(os.name == 'posix'))

    def read(stream, channel):
        try:
            for line in iter(stream.readline, b''):
                messages.put((channel, line))
        finally:
            stream.close()
            messages.put((channel, None))

    workers = [threading.Thread(target=read, args=(stream, name), daemon=True)
               for stream, name in ((process.stdout, 'stdout'), (process.stderr, 'stderr'))]
    for worker in workers:
        worker.start()
    closed, timed_out = set(), False
    outputs = {name: (journal.root / ('agent.' + name)).open('wb') for name in ('stdout', 'stderr')}
    try:
        process.stdin.write(prompt.encode())
        process.stdin.close()
        while len(closed) < 2 or process.poll() is None:
            if time.monotonic() - started >= timeout and not timed_out:
                timed_out = True
                terminate(process)
                journal.emit('agent.timeout', {'timeout_seconds': timeout}, parent)
            try:
                channel, line = messages.get(timeout=0.2)
            except queue.Empty:
                journal.capture(project, parent)
                continue
            if line is None:
                closed.add(channel)
                continue
            outputs[channel].write(line)
            outputs[channel].flush()
            try:
                raw = json.loads(line) if channel == 'stdout' else None
            except (ValueError, UnicodeError):
                raw = None
            if isinstance(raw, dict):
                if raw.get('type') == 'thread.started':
                    journal.session_id = raw.get('thread_id')
                event = journal.emit('agent.event', raw, parent)
            else:
                event = journal.emit('agent.output', {'channel': channel, 'artifact': journal.artifact(line)}, parent)
            journal.capture(project, event)
    finally:
        # Завершить также дочерние процессы, оставшиеся после завершения CLI.
        terminate(process)
        for output in outputs.values():
            output.close()
    result = {'exit_code': process.returncode, 'timed_out': timed_out, 'pid': process.pid,
              'elapsed_seconds': time.monotonic() - started}
    journal.emit('agent.finished', result, parent)
    return result


def evaluate_run(project, mode, journal, scenario_name='resume', compatibility_snapshots=None):
    scenario = SCENARIOS[scenario_name]
    parent = journal.emit('evaluation.started', {})
    # Проверки выполняются на отдельной копии; тесты исходной версии не берутся
    # из отредактированного агентом tests/.
    with tempfile.TemporaryDirectory(prefix='lightspec-result-evaluation-') as directory:
        candidate = Path(directory) / 'project'
        shutil.copytree(project, candidate, symlinks=True, ignore=shutil.ignore_patterns(*EXCLUDED))
        regression_tests = candidate / 'tests'
        if regression_tests.is_symlink() or regression_tests.is_file():
            regression_tests.unlink()
        elif regression_tests.exists():
            shutil.rmtree(regression_tests)
        shutil.copytree(journal.root / 'tools/tests', regression_tests)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        env.pop('PYTHONPATH', None)
        if mode == 'openspec':
            env.update(openspec.environment(candidate, journal.root))
        checks = []
        commands = [('original_tests', [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v']),
                    ('baseline_numerical', [sys.executable, str(journal.root / 'tools/evaluate.py'), str(candidate)])]
        if mode == 'openspec':
            commands.append(('openspec_validate', [str(journal.root / 'tools/bin/openspec'),
                             'validate', '--all', '--strict', '--json', '--no-interactive']))
        if mode == 'lightspec':
            # Использовать зафиксированный комплект вне области записи агента.
            engine = journal.root / 'tools/skills/engine3'
            commands.extend([
                ('knowledge', [sys.executable, str(engine), '--root', str(candidate), 'validate', '--workspace']),
                ('sdd_status', [sys.executable, str(engine), '--root', str(candidate), 'status', '--feature', scenario.feature]),
                ('sdd_plan', [sys.executable, str(engine), '--root', str(candidate), 'validate', f'specs/archive/{scenario.feature}/plan.md']),
                ('sdd_testrun', [sys.executable, str(engine), '--root', str(candidate), 'validate', f'specs/archive/{scenario.feature}/testrun.md']),
            ])
        for name, command in commands:
            try:
                result = subprocess.run(command, cwd=candidate, env=env, capture_output=True, timeout=60)
                passed = result.returncode == 0
                if name == 'sdd_status' and passed:
                    passed = json.loads(result.stdout)['data']['stage'] == 'CLOSED'
                record = {'name': name, 'passed': passed, 'exit_code': result.returncode,
                          'stdout': journal.artifact(result.stdout), 'stderr': journal.artifact(result.stderr)}
            except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
                record = {'name': name, 'passed': False, 'error': str(error)}
            checks.append(record)
            journal.emit('evaluation.check', record, parent)
        if mode == 'openspec':
            record = {'name': 'openspec_archive', **openspec.archive_check(candidate, scenario.feature)}
            checks.append(record)
            journal.emit('evaluation.check', record, parent)
        behavior = scenario.evaluate(candidate)
        regressions = {name: SCENARIOS[name].evaluate(candidate) for name in scenario.predecessors}
        historical = evaluate_snapshots(candidate, compatibility_snapshots) if compatibility_snapshots else None
    report = {'version': 1, 'behavior': behavior, 'checks': checks,
              'previous_features': regressions,
              'historical_snapshots': historical,
              'automated_ok': behavior['ok'] and all(item['passed'] for item in checks)
                              and all(item['ok'] for item in regressions.values())
                              and (historical is None or historical['ok']),
              'review': behavior['review']}
    journal.emit('evaluation.finished', report, parent)
    return report


def run(args):
    scenario = SCENARIOS[getattr(args, 'scenario', 'resume')]
    initial_project = Path(getattr(args, 'initial_project', None) or INITIAL).resolve()
    root = args.output.resolve()
    if root.is_relative_to(initial_project) or root.is_relative_to(REPO / 'skills'):
        raise ValueError('Run output must be outside source project and installed skills')
    root.mkdir(parents=True, exist_ok=False)
    project = root / 'project'
    journal = Journal(root, uuid4().hex)
    initial_manifest = None
    try:
        shutil.copytree(initial_project, project, ignore=shutil.ignore_patterns(
            *EXCLUDED, '.agents', *(['.codex'] if args.mode == 'openspec' else [])))
        shutil.copytree(INITIAL / 'tests', root / 'tools/tests', ignore=shutil.ignore_patterns(*EXCLUDED))
        shutil.copyfile(INITIAL.parent / 'evaluate.py', root / 'tools/evaluate.py')
        if args.mode == 'lightspec':
            shutil.copytree(REPO / 'skills', root / 'tools/skills', ignore=shutil.ignore_patterns(*EXCLUDED))
            shutil.copytree(root / 'tools/skills', project / '.agents/skills')
        toolchain = openspec.prepare(project, root) if args.mode == 'openspec' else None
        initialize_repository(project)
        request = (scenario.directory / 'REQUEST.md').read_text()
        policy = ('Политика имитируемого пользователя: для этого прогона согласования спецификации, '
                  'плана и результата автоматически разрешены в границах запроса. '
                  'Зафиксируй материалы перед переходами; расширять границы нельзя. '
                  'Если нужен ответ вне этой политики, остановись и явно опиши вопрос. '
                  'Не используй сеть и не запускай других агентов. Временные файлы создавай в $TMPDIR; '
                  'они не передаются следующей сессии. Выполни изменение и проверки полностью.\n')
        instructions = ('Работай по установленным скиллам SDD в .agents/skills. '
                        f'Движок: python3 .agents/skills/engine3. Фича: {scenario.feature}. '
                        'Начни с bootstrap, заверши фичу в CLOSED.\n' if args.mode == 'lightspec' else
                        'Работай обычными средствами разработки без движка lightspec и его скиллов. '
                        'Обнови код, тесты и существующую документацию проекта.\n')
        if args.mode == 'openspec':
            instructions = ('Работай по штатным скиллам OpenSpec в .codex/skills. '
                            f'Изменение: {scenario.feature}. CLI openspec уже доступен в PATH. '
                            'Выполни openspec-propose → openspec-apply-change → openspec-archive-change, '
                            'с синхронизацией спецификаций и завершёнными задачами. '
                            'Согласования и выбор sync now автоматически разрешены в границах запроса. '
                            'Обнови также существующую документацию проекта. '
                            'Движок lightspec и его скиллы не используй.\n')
        prompt = policy + instructions + '\n' + request
        (root / 'prompt.txt').write_text(prompt)
        if args.adapter == 'codex':
            command = ['codex', 'exec', '--json', '--ignore-user-config', '--ignore-rules',
                       '--ephemeral', '--skip-git-repo-check', '--sandbox', 'workspace-write',
                       '--model', args.model]
            effort = getattr(args, 'reasoning_effort', None)
            if effort is not None:
                command.extend(['-c', 'model_reasoning_effort=' + json.dumps(effort)])
            command.append('-')
            try:
                version = subprocess.run(['codex', '--version'], capture_output=True, text=True, timeout=10).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                version = None  # Ошибка запуска всё равно попадёт в журнал и result.json.
        else:
            command, version = args.agent_command, None
        initial_manifest_event = journal.capture(project, label='initial')
        initial_manifest = journal.previous
        evaluator_path = scenario.directory / 'evaluate.py'
        manifest = {'version': 1, 'run_id': journal.run_id, 'created': now(), 'scenario': 'thermal/' + scenario.name,
                    'initial_project': str(initial_project),
                    'compatibility_snapshot_manifest_sha256': journal.artifact(
                        (Path(args.compatibility_snapshots) / 'manifest.json').read_bytes())
                        if getattr(args, 'compatibility_snapshots', None) else None,
                    'mode': args.mode, 'adapter': args.adapter, 'model': args.model, 'agent_version': version,
                    'openspec_toolchain_sha256': journal.artifact((root / 'openspec-toolchain.json').read_bytes())
                                                if toolchain else None,
                    'reasoning_effort': getattr(args, 'reasoning_effort', None),
                    'python_version': sys.version, 'platform': sys.platform,
                    'agent_executable': shutil.which(command[0]),
                    'command': command, 'timeout_seconds': args.timeout, 'initial_manifest': initial_manifest,
                    'request_sha256': journal.artifact(request.encode()), 'prompt_sha256': journal.artifact(prompt.encode()),
                    'evaluator_sha256': journal.artifact(evaluator_path.read_bytes()),
                    'baseline_evaluator_sha256': journal.artifact((root / 'tools/evaluate.py').read_bytes()),
                    'harness_sources': {name: journal.artifact((Path(__file__).parent / name).read_bytes())
                                        for name in ('run.py', 'journal.py', 'review.py', 'scenarios.py', 'chain.py',
                                                     'snapshot_compatibility.py', 'openspec.py', 'thermal/checks.py',
                                                     'thermal/resume/evaluate.py', 'thermal/observations/evaluate.py',
                                                     'thermal/exchange/evaluate.py')},
                    'approval_policy': 'automatic_in_scope',
                    'observation': {'provider_events': 'raw JSONL where available',
                                    'files': 'polling and event boundaries; transient edits may be missed',
                                    'context_reads': 'unknown unless exposed by provider events',
                                    'token_limit': 'not enforced; usage recorded when exposed',
                                    'excluded_paths': sorted(EXCLUDED)}}
        (root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
        journal.emit('user.message', {'text': prompt}, initial_manifest_event)
        agent = agent_run(command, prompt, project, journal, args.timeout,
                          openspec.environment(project, root) if args.mode == 'openspec' else None)
        journal.capture(project, label='final')
        (root / 'final.diff').write_text(journal.diff(initial_manifest, journal.previous))
        report = evaluate_run(project, args.mode, journal, scenario.name, getattr(args, 'compatibility_snapshots', None))
        status = 'timeout' if agent['timed_out'] else 'agent_failed' if agent['exit_code'] else 'finished'
        result = {'version': 1, 'status': status, 'agent': agent, 'evaluation': report}
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        journal.emit('run.error', {'error': str(error), 'type': type(error).__name__})
        if project.exists() and initial_manifest:
            journal.capture(project, label='interrupted')
            (root / 'final.diff').write_text(journal.diff(initial_manifest, journal.previous))
        result = {'version': 1, 'status': 'interrupted' if isinstance(error, KeyboardInterrupt) else 'error',
                  'error': str(error)}
    finally:
        journal.close()
    events = [json.loads(line) for line in (root / 'events.jsonl').read_text().splitlines()]
    (root / 'metrics.json').write_text(json.dumps(summarize(events), ensure_ascii=False, indent=2) + '\n')
    (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New run directory outside the source project')
    parser.add_argument('--mode', choices=('baseline', 'lightspec', 'openspec'), required=True)
    parser.add_argument('--scenario', choices=SCENARIOS, default='resume')
    parser.add_argument('--initial-project', type=Path, help='Previous feature result; no conversation is resumed')
    parser.add_argument('--compatibility-snapshots', type=Path, help='Independent frozen checkpoints from earlier feature versions')
    parser.add_argument('--adapter', choices=('codex', 'command'), default='codex')
    parser.add_argument('--model', help='Explicit model for the Codex adapter')
    parser.add_argument('--reasoning-effort', choices=('minimal', 'low', 'medium', 'high', 'xhigh'),
                        help='Explicit reasoning effort for supported Codex models')
    parser.add_argument('--agent-command', type=json.loads, help='Command adapter: JSON array, prompt on stdin, events on stdout')
    parser.add_argument('--timeout', type=float, default=900)
    args = parser.parse_args()
    if args.timeout <= 0 or not math.isfinite(args.timeout):
        parser.error('--timeout must be finite and positive')
    if args.adapter == 'codex' and (not args.model or args.agent_command):
        parser.error('Codex adapter requires --model and does not accept --agent-command')
    if args.adapter == 'command' and (not isinstance(args.agent_command, list) or not args.agent_command
                                     or any(not isinstance(item, str) for item in args.agent_command)):
        parser.error('Command adapter requires a nonempty JSON array of strings')
    if args.adapter == 'command' and args.reasoning_effort is not None:
        parser.error('--reasoning-effort is supported only by the Codex adapter')
    try:
        result = run(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({'output': str(args.output.resolve()), 'status': result['status']}, ensure_ascii=False))
    return 0 if result['status'] == 'finished' and result['evaluation']['automated_ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
