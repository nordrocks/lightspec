"""Проверить разметку содержательных итераций и пересчитать метрики без запуска агента."""

import argparse
import hashlib
import json
from pathlib import Path

from .journal import summarize


CATEGORIES = {'initial', 'self_check_fix', 'plan_revision', 'external_review_fix',
              'post_completion_fix', 'technical'}


def validate_annotations(events, annotations):
    if annotations.get('version') != 1 or not isinstance(annotations.get('iterations'), list):
        raise ValueError('Expected version: 1 and iterations array')
    by_id = {event['id']: event for event in events}
    positions = {event['id']: index for index, event in enumerate(events)}
    identifiers, assigned = set(), set()
    for iteration in annotations['iterations']:
        identifier = iteration['id']
        if not identifier or identifier in identifiers:
            raise ValueError('Iteration IDs must be unique')
        identifiers.add(identifier)
        if iteration['category'] not in CATEGORIES or not iteration.get('reason', '').strip():
            raise ValueError('Each iteration requires a category and a reason')
        batches = iteration['snapshots']
        if not batches or len(batches) != len(set(batches)):
            raise ValueError('Each iteration needs distinct file snapshot events')
        paths = iteration.get('paths')
        if paths is not None and (not isinstance(paths, list) or not paths
                                  or any(not isinstance(path, str) for path in paths)
                                  or len(paths) != len(set(paths))):
            raise ValueError('paths must be a nonempty array of distinct file paths')
        available_paths = set()
        for event_id in batches:
            event = by_id.get(event_id)
            if not event or event['kind'] != 'files.snapshot' or not event['data']['changes']:
                raise ValueError(f'{event_id} is not a changed snapshot')
            changed_paths = {change['path'] for change in event['data']['changes']}
            available_paths.update(changed_paths)
            selected = changed_paths if paths is None else changed_paths & set(paths)
            if not selected:
                raise ValueError(f'{event_id} contains none of the selected paths')
            for path in selected:
                key = event_id, path
                if key in assigned:
                    raise ValueError(f'{event_id}:{path} belongs to more than one iteration')
                assigned.add(key)
        if paths is not None and not set(paths) <= available_paths:
            raise ValueError('Selected path is absent from the referenced snapshots')
        triggers = iteration.get('triggers', [])
        if iteration['category'] in {'self_check_fix', 'external_review_fix', 'post_completion_fix'} and not triggers:
            raise ValueError('Correction requires links to check, review or completion events')
        if any(event_id not in by_id for event_id in triggers):
            raise ValueError('Unknown trigger event')
        if any(positions[event_id] >= min(positions[batch] for batch in batches) for event_id in triggers):
            raise ValueError('Trigger must precede the correction')
    changed = {(event['id'], change['path']) for event in events if event['kind'] == 'files.snapshot'
               for change in event['data']['changes']}
    if assigned != changed:
        raise ValueError(f'Unclassified snapshots: {sorted(changed - assigned)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--annotations', type=Path, required=True)
    args = parser.parse_args()
    events = [json.loads(line) for line in (args.run / 'events.jsonl').read_text().splitlines()]
    annotations = json.loads(args.annotations.read_text())
    validate_annotations(events, annotations)
    result = summarize(events, annotations)
    data = json.dumps(annotations, ensure_ascii=False, sort_keys=True).encode()
    digest = hashlib.sha256(data).hexdigest()
    (args.run / 'artifacts' / digest).write_bytes(data)
    result['annotations_sha256'] = digest
    result['classification_rules'] = 'manual-iterations-v2'
    (args.run / 'reviewed-metrics.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
