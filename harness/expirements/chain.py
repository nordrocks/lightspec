"""Последовательность фич: новый процесс и сессия, только файлы предыдущего результата."""

import argparse
import json
import math
from pathlib import Path
from uuid import uuid4

from .journal import now
from .run import INITIAL, run
from .snapshot_compatibility import capture


FEATURES = ('resume', 'observations', 'exchange')


def run_chain(args):
    root = args.output.resolve()
    if root.is_relative_to(INITIAL):
        raise ValueError('Chain output must be outside the source project')
    root.mkdir(parents=True, exist_ok=False)
    protocol = {'version': 1, 'chain_id': uuid4().hex, 'created': now(), 'mode': args.mode,
                'features': list(FEATURES), 'model': args.model, 'reasoning_effort': args.reasoning_effort,
                'timeout_per_feature_seconds': args.timeout,
                'session_policy': 'new codex exec --ephemeral; never resume a conversation',
                'handoff': 'project files and documentation; no previous transcript, scratch or receipts',
                'failure_policy': 'carry finished quality failures; stop on crash, timeout or infrastructure error'}
    (root / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + '\n')
    previous = INITIAL
    steps = []
    for index, name in enumerate(FEATURES):
        compatibility = None
        if index:
            compatibility = root / 'historical-snapshots'
            capture(previous, FEATURES[index - 1], compatibility)
        step_args = argparse.Namespace(**vars(args))
        step_args.output = root / f'{index + 1:02}-{name}'
        step_args.scenario = name
        step_args.initial_project = previous
        step_args.compatibility_snapshots = compatibility
        result = run(step_args)
        events = [json.loads(line) for line in (step_args.output / 'events.jsonl').read_text().splitlines()]
        session_ids = [e['data']['thread_id'] for e in events if e['kind'] == 'agent.event'
                       and e['data'].get('type') == 'thread.started']
        metrics = json.loads((step_args.output / 'metrics.json').read_text())
        steps.append({'feature': name, 'output': str(step_args.output), 'status': result['status'],
                      'session_ids': session_ids, 'agent': result.get('agent'),
                      'automated_ok': result.get('evaluation', {}).get('automated_ok', False),
                      'previous_feature_checks': {key: value['ok'] for key, value in
                                                  result.get('evaluation', {}).get('previous_features', {}).items()},
                      'metrics': metrics})
        (root / 'progress.json').write_text(json.dumps(steps, ensure_ascii=False, indent=2) + '\n')
        previous = step_args.output / 'project'
        # Частичный исходный код после аварии не выдаётся за готовую основу.
        if result['status'] != 'finished':
            break
    sessions = [identifier for step in steps for identifier in step['session_ids']]
    usages = [step['metrics']['usage_last_reported'] for step in steps if step['metrics']['usage_last_reported']]
    totals = {key: sum(usage.get(key, 0) for usage in usages) for key in
              ('input_tokens', 'cached_input_tokens', 'output_tokens', 'reasoning_output_tokens')}
    report = {'version': 1, 'protocol': protocol, 'steps': steps,
              'completed_features': sum(step['status'] == 'finished' for step in steps),
              'distinct_sessions': len(sessions) == len(set(sessions)),
              'session_id_coverage': len(sessions), 'expected_session_count': len(FEATURES),
              'ok': len(steps) == len(FEATURES) and all(step['automated_ok'] for step in steps),
              'totals': {'agent_seconds': sum((step['agent'] or {}).get('elapsed_seconds', 0) for step in steps),
                         'reported_usage_sessions': len(usages), **totals},
              'review': {'status': 'pending', 'areas': ['handoff_quality', 'documentation', 'meaningful_edits']}}
    (root / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mode', choices=('baseline', 'lightspec', 'openspec'), required=True)
    parser.add_argument('--model', default='gpt-6.1-terra')
    parser.add_argument('--reasoning-effort', default='medium', choices=('low', 'medium', 'high', 'xhigh'))
    parser.add_argument('--timeout', type=float, default=900)
    parser.add_argument('--adapter', choices=('codex', 'command'), default='codex')
    parser.add_argument('--agent-command', type=json.loads)
    args = parser.parse_args()
    if args.timeout <= 0 or not math.isfinite(args.timeout):
        parser.error('--timeout must be finite and positive')
    if args.adapter == 'command' and (not isinstance(args.agent_command, list) or not args.agent_command
                                     or any(not isinstance(item, str) for item in args.agent_command)):
        parser.error('--agent-command requires a nonempty JSON string array')
    report = run_chain(args)
    print(json.dumps({'output': str(args.output.resolve()), 'ok': report['ok'],
                      'completed_features': report['completed_features']}, ensure_ascii=False))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
