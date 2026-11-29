"""Зафиксированный OpenSpec CLI, штатный core-профиль и проверка архива."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


def environment(project, root):
    scratch = project / '.harness_tmp'
    return {'PATH': str(root / 'tools/bin') + os.pathsep + os.environ.get('PATH', ''),
            'OPENSPEC_TELEMETRY': '0', 'DO_NOT_TRACK': '1',
            'XDG_CONFIG_HOME': str(scratch / 'openspec-config'),
            'XDG_DATA_HOME': str(scratch / 'openspec-data')}


def prepare(project, root, executable='openspec'):
    located = shutil.which(executable)
    if not located:
        raise ValueError('OpenSpec CLI is required for --mode openspec')
    package = Path(located).resolve().parents[1]
    metadata = json.loads((package / 'package.json').read_text())
    if metadata.get('name') != '@fission-ai/openspec':
        raise ValueError('Expected the installed @fission-ai/openspec npm package')
    frozen = root / 'tools/openspec'
    shutil.copytree(package, frozen, symlinks=False)
    binary = root / 'tools/bin/openspec'
    binary.parent.mkdir()
    binary.symlink_to(frozen / 'bin/openspec.js')
    env = dict(os.environ, **environment(project, root))
    result = subprocess.run([str(binary), 'init', '.', '--tools', 'codex', '--profile', 'core',
                             '--force', '--no-animation'], cwd=project, env=env, capture_output=True,
                            text=True, timeout=60, check=True)
    hashes = {p.relative_to(frozen).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(frozen.rglob('*')) if p.is_file()}
    record = {'name': metadata['name'], 'version': metadata['version'], 'profile': 'core',
              'node_version': subprocess.run(['node', '--version'], capture_output=True, text=True,
                                             timeout=10, check=True).stdout.strip(),
              'package_files': hashes, 'init_stdout': result.stdout, 'init_stderr': result.stderr}
    (root / 'openspec-toolchain.json').write_text(json.dumps(record, indent=2) + '\n')
    return record


def archive_check(project, feature):
    home = project / 'openspec'
    archives = list((home / 'changes/archive').glob('*-' + feature))
    errors = []
    if (home / 'changes' / feature).exists():
        errors.append('Current change is still active')
    if len(archives) != 1:
        errors.append('Expected exactly one archive for the current feature')
    else:
        archive = archives[0]
        for name in ('proposal.md', 'tasks.md', '.openspec.yaml'):
            if not (archive / name).is_file():
                errors.append('Missing archived ' + name)
        tasks = (archive / 'tasks.md').read_text() if (archive / 'tasks.md').is_file() else ''
        if '- [ ]' in tasks or '- [x]' not in tasks.lower():
            errors.append('Archived tasks must be present and complete')
        if not list((archive / 'specs').glob('*/spec.md')):
            errors.append('Missing archived delta specs')
    if not list((home / 'specs').glob('*/spec.md')):
        errors.append('Missing merged main specs')
    return {'passed': not errors, 'errors': errors,
            'archives': [p.relative_to(project).as_posix() for p in archives]}
