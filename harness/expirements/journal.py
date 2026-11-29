"""Неизменяемые артефакты, наблюдаемые версии файлов и журнал JSONL."""

from datetime import datetime, timezone
from collections import Counter
import difflib
import hashlib
import json
import os
from pathlib import Path
import stat
import time


EXCLUDED = {'.git', '.lightspec', '.filetx', '__pycache__', '.DS_Store', '.harness_tmp'}


def now():
    return datetime.now(timezone.utc).isoformat()


class Journal:
    def __init__(self, root: Path, run_id: str):
        self.root, self.run_id = root, run_id
        self.session_id = None
        self.sequence = 0
        self.started = time.monotonic()
        self.previous = None
        (root / 'artifacts').mkdir(parents=True)
        self.stream = (root / 'events.jsonl').open('w', encoding='utf-8')

    def close(self):
        self.stream.close()

    def artifact(self, data: bytes):
        digest = hashlib.sha256(data).hexdigest()
        path = self.root / 'artifacts' / digest
        if not path.exists():
            path.write_bytes(data)
        return digest

    def emit(self, kind, data, parent=None):
        self.sequence += 1
        event_id = f'e{self.sequence:06}'
        record = {'version': 1, 'id': event_id, 'run_id': self.run_id,
                  'session_id': self.session_id, 'parent': parent, 'time': now(),
                  'elapsed_seconds': time.monotonic() - self.started, 'kind': kind, 'data': data}
        self.stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        self.stream.flush()
        return event_id

    def capture(self, project: Path, parent=None, label=None):
        files, errors = {}, []
        for directory, children, names in os.walk(project, followlinks=False):
            children[:] = sorted(name for name in children if name not in EXCLUDED)
            # Ссылки на каталоги записываются как ссылки, а не обходятся.
            entries = sorted(names + [name for name in children if (Path(directory) / name).is_symlink()])
            for name in entries:
                if name in EXCLUDED or name.endswith('.pyc'):
                    continue
                path = Path(directory) / name
                relative = path.relative_to(project).as_posix()
                try:
                    info = path.lstat()
                    if stat.S_ISLNK(info.st_mode):
                        data, kind = os.readlink(path).encode(), 'symlink'
                    elif stat.S_ISREG(info.st_mode):
                        data, kind = path.read_bytes(), 'file'
                    else:
                        errors.append({'path': relative, 'error': 'Not a regular file or symlink'})
                        continue
                    files[relative] = {'sha256': self.artifact(data), 'bytes': len(data),
                                       'kind': kind, 'mode': stat.S_IMODE(info.st_mode)}
                except OSError as error:
                    errors.append({'path': relative, 'error': str(error)})
        manifest = {'files': files, 'errors': errors}
        digest = self.artifact(json.dumps(manifest, sort_keys=True).encode())
        if digest == self.previous and label is None:
            return None
        changes = []
        if self.previous:
            old = self.manifest(self.previous)['files']
            for name in sorted(files.keys() | old.keys()):
                if old.get(name) != files.get(name):
                    changes.append({'path': name, 'before': old.get(name), 'after': files.get(name)})
        event = self.emit('files.snapshot', {'manifest': digest, 'previous': self.previous,
                          'label': label, 'changes': changes, 'complete': not errors}, parent)
        self.previous = digest
        return event

    def manifest(self, digest):
        return json.loads((self.root / 'artifacts' / digest).read_bytes())

    def diff(self, before, after):
        old, new = self.manifest(before)['files'], self.manifest(after)['files']
        lines = []
        for name in sorted(old.keys() | new.keys()):
            if old.get(name) == new.get(name):
                continue
            try:
                left = (self.root / 'artifacts' / old[name]['sha256']).read_text().splitlines(keepends=True) if name in old else []
                right = (self.root / 'artifacts' / new[name]['sha256']).read_text().splitlines(keepends=True) if name in new else []
                lines.extend(difflib.unified_diff(left, right, fromfile='a/' + name, tofile='b/' + name))
                if left == right:
                    lines.append(f'Metadata changed: {name}\n')
            except UnicodeError:
                lines.append(f'Binary changed: {name}\n')
        return ''.join(lines)


def summarize(events, annotations=None):
    snapshots = [event for event in events if event['kind'] == 'files.snapshot']
    tool_items = {}
    usage = None
    for event in events:
        if event['kind'] != 'agent.event':
            continue
        raw = event['data']
        if raw.get('type') == 'turn.completed' and isinstance(raw.get('usage'), dict):
            usage = raw.get('usage')  # Не суммировать повторно накопительный usage.
        item = raw.get('item')
        if not isinstance(item, dict):
            continue  # Неизвестные события сохраняются без требований к их полям.
        if item.get('type') in {'command_execution', 'file_change', 'mcp_tool_call', 'web_search'}:
            tool_items[item.get('id', event['id'])] = item
    meaningful = None
    if annotations is not None:
        meaningful = {}
        for iteration in annotations['iterations']:
            if iteration['category'] != 'technical':
                key = iteration['category']
                meaningful[key] = meaningful.get(key, 0) + 1
    return {'version': 1, 'observed_file_batches': sum(bool(s['data']['changes']) for s in snapshots),
            'snapshot_reads_complete': bool(snapshots) and all(s['data']['complete'] for s in snapshots),
            'observed_tool_calls': len(tool_items), 'usage_last_reported': usage,
            'tool_calls_by_type': dict(Counter(item['type'] for item in tool_items.values())),
            'observed_failed_commands': sum(item['type'] == 'command_execution'
                                           and (item.get('exit_code') not in (None, 0) or item.get('status') == 'failed')
                                           for item in tool_items.values()),
            'meaningful_edits': {'status': 'reviewed' if annotations is not None else 'unreviewed',
                                 'total': sum(meaningful.values()) if meaningful is not None else None,
                                 'counts': meaningful}}
