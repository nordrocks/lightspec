"""Локальные слияния Git с проверкой workspace и явным применением apply(T, D).

Репозитории создаются только во временных каталогах. Сценарии фиксируют
ограничения интеграции при текущей семантике MOVE."""

from __future__ import annotations

from skills.engine3.core.models.common.builtins import ChangeKind, Stage

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

from skills.engine3.adapters.assembly import assemble_workspace
from skills.engine3 import DocumentValidator, Serializer
from skills.engine3.core.models.process import Event, TransitionRequest
from skills.engine3.operations import FileImage
from skills.engine3.tests import test_operations as fixtures


A, F, Q, H, X = fixtures.A, fixtures.F, fixtures.examples.Q, fixtures.H, fixtures.X
Y, V, HB, Z, HC, W, ADDF, ADDQ, TR, BR, LEAF = (f"{i:016x}" for i in range(201, 212))
RESULTS = []
TREE = '''{type=tree}
# <text> {label=Header, identifiable, count=1, body=required}
Source: ref(spec) {count=1}
## <text> {label=Branch, identifiable, count=0..*, body=required}
Source: ref(spec) {count=1}
### Group {label=Group, count=1, body=none}
#### <text> {label=Leaf, identifiable, count=1..*, body=required}
Source: ref(spec) {count=1}
'''


class GitMergeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.OperationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        definitions, _ = self.fixture.prototypes()
        compiled = self.fixture.compiler.compile([*definitions, self.fixture.schema(TREE)])
        self.assertTrue(compiled.ok, compiled.diagnostics)
        self.validator = DocumentValidator(compiled.catalog)
        self.storage = self.fixture.storage
        self.operations = assemble_workspace(self.validator, self.storage)[0]
        self.fixture.put('.gitignore', b'.lightspec/\n')
        self.fixture.put('specs/archive/base/spec.md', self.fixture.spec(Stage.CLOSED, identifier=A))

        for path, root, children in [('api.md', H, (X, Y, V)), ('b.md', HB, (Z,)), ('c.md', HC, (W,))]:
            text = f'# API {path} {{type=contract, id="{root}"}}\nSource: [Feature](ref:{A})\n\nDescription.\n'

            for child in children:
                body = '\n'.join(f'Original {child} line {i}.' for i in range(8))
                text += f'\n## Node {child[-4:]} {{id="{child}"}}\nSource: [Feature](ref:{A})\nType: operation\n\n{body}\n'

            self.fixture.put('specs/main/' + path, text.encode())

        self.fixture.put('specs/main/tree.md', f'''# Tree {{type=tree, id="{TR}"}}
Source: [Feature](ref:{A})

Tree description.

## Node {BR[-4:]} {{id="{BR}"}}
Source: [Feature](ref:{A})

Branch description.

### Group
#### Node {LEAF[-4:]} {{id="{LEAF}"}}
Source: [Feature](ref:{A})

Deep description.
'''.encode())
        self.base = self.main_images()
        self.git('init', '-b', 'base')
        self.commit('base')

    def git(self, *args, codes=(0,)):
        # Переменные окружения не должны направлять тест в чужой репозиторий.
        env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0')
        result = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false',
            '-c', 'user.name=Engine test', '-c', 'user.email=engine-test@example.invalid', *args],
            cwd=self.root, env=env, capture_output=True, timeout=30)
        self.assertIn(result.returncode, codes, (args, result.stdout.decode(errors='replace'), result.stderr.decode(errors='replace')))

        return result

    def commit(self, message):
        self.git('add', '--all')
        self.git('commit', '-m', message)

    def main_images(self):
        prefix = 'specs/main/'

        return {path[len(prefix):]: image for path, image in self.storage.snapshot(('specs/main',)).files.items()}

    def good(self, result):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])

        return result

    def record(self, change, identifier, *, parent=H, feature=F, previous=A, body=None, level=2, typed=True):
        text = '#' * level + f' Node {identifier[-4:]} {{id="{identifier}"}}\nChange: {change}\nParent: [parent](ref:{parent})\n'

        if change != ChangeKind.ADDED:
            text += f'Previous: [Feature](ref:{previous})\n'

        if change != ChangeKind.REMOVED:
            text += f'Source: [Feature](ref:{feature})\n'

        if change in {ChangeKind.ADDED, ChangeKind.MODIFIED}:
            text += ('Type: operation\n' if typed else '') + '\n' + (body or 'New behavior.') + '\n'

        return text

    def branch(self, name, feature, delta):
        self.git('switch', '-c', name, 'base')
        active = 'specs/new/' + name
        self.fixture.put(active + '/spec.md', self.fixture.spec(identifier=feature))

        for path, text in delta.items():
            self.fixture.put(active + '/delta/' + path, text.encode())

        service = assemble_workspace(self.validator, self.storage, target_main=self.base)[0]
        self.materials(name, feature)
        for event in (Event.APPROVE_SPEC, Event.APPROVE_PLAN, Event.COMPLETE, Event.CLOSE):
            self.good(service.execute(name + '-' + event.value, name, TransitionRequest(event, confirmed=True)))
        self.commit(name)

        return self.main_images()

    def materials(self, name, feature):
        active = 'specs/new/' + name
        identifiers = [f"{int(feature, 16) * 10 + offset:016x}" for offset in (1, 2, 3)]
        plan, task, report = identifiers
        implements = set()
        for path in (self.root / active / 'delta').rglob('*.md'):
            if path.name != 'tree.md':
                implements.update(re.findall(r'id="([a-z0-9]+)"', path.read_text()))
        self.fixture.put(active + '/plan.md', self.fixture.plan(
            feature=feature, identifier=plan, task=task, status="done", implements=sorted(implements)))
        text = Serializer().document(self.fixture.report(feature=feature, task=task).tree)
        self.fixture.put(active + '/testrun.md', text.replace(fixtures.examples.R, report).encode())

    def merge(self, left, right):
        self.branch('left', F, left)
        target = self.branch('right', Q, right)
        self.git('switch', 'left')
        merged = self.git('merge', '--no-commit', '--no-ff', 'right', codes=(0, 1))
        self.result = {'scenario': self._testMethodName, 'git_clean': merged.returncode == 0,
                       'workspace_valid_before_close': self.operations.validate_workspace().ok}
        self.good(self.operations.execute('reopen-left', 'left', TransitionRequest(Event.REVISE_IMPLEMENTATION)))
        self.service = assemble_workspace(self.validator, self.storage, target_main=target)[0]

        return target

    def close(self, *, expected_error=None):
        self.materials('left', F)
        result = self.service.execute('complete-merged-left', 'left', TransitionRequest(Event.COMPLETE))

        if expected_error:
            self.assertFalse(result.ok)
            self.assertIn(expected_error, {item.code for item in result.diagnostics})
            self.result['initial_close_error'] = expected_error

            return

        self.good(result)
        self.closed_view = self.service.load("left").workspace.views[F]
        self.good(self.service.execute('close-merged-left', 'left', TransitionRequest(Event.CLOSE, confirmed=True)))

    def finish(self, note):
        self.good(self.operations.validate_workspace())
        self.git('add', '--all', '--', 'specs')
        self.git('commit', '-m', 'resolved with explicit target main')
        self.assertEqual(len(self.git('rev-list', '--parents', '-n', '1', 'HEAD').stdout.split()), 3)
        self.assertFalse(self.git('status', '--porcelain').stdout)
        self.result.update(close_succeeded=True, written_main_valid=True, note=note)
        RESULTS.append(self.result)

        return self.operations.load().workspace.views["main"]

    def test_different_children_keep_both_changes(self):
        self.merge({'api.md': self.record(ChangeKind.MODIFIED, X, body='Left behavior.')},
                   {'api.md': self.record(ChangeKind.MODIFIED, Y, feature=Q, body='Right behavior.')})
        self.assertTrue(self.result['git_clean'])
        self.close()
        view = self.finish('Independent child changes survive apply(T, D).')
        self.assertEqual((view.objects[X].source, view.objects[Y].source, view.objects[H].source), (F, Q, A))

    def test_parallel_additions_keep_distinct_ids(self):
        self.merge({'api.md': self.record(ChangeKind.ADDED, ADDF)}, {'api.md': self.record(ChangeKind.ADDED, ADDQ, feature=Q)})
        self.close()
        view = self.finish('Insertion text conflicts are resolved on close from independent ADDED records.')
        self.assertIn(ADDF, view.live)
        self.assertIn(ADDQ, view.live)

    def test_same_removal_requires_agent_to_drop_already_satisfied_record(self):
        self.merge({'api.md': self.record(ChangeKind.REMOVED, X)}, {'api.md': self.record(ChangeKind.REMOVED, X, feature=Q)})
        self.assertTrue(self.result['git_clean'])
        self.close(expected_error='delta.missing_object')
        (self.root / 'specs/new/left/delta/api.md').unlink()
        self.close()
        view = self.finish('Agent removes an already satisfied REMOVED; no implicit delta replay.')
        self.assertNotIn(X, view.live)

    def test_move_same_object_can_merge_cleanly_into_duplicate_ids(self):
        self.merge({'b.md': self.record(ChangeKind.MOVE, X, parent=HB)}, {'c.md': self.record(ChangeKind.MOVE, X, parent=HC, feature=Q)})
        self.assertTrue(self.result['git_clean'])
        self.assertFalse(self.result['workspace_valid_before_close'])
        self.close(expected_error='delta.previous')
        self.fixture.put('specs/new/left/delta/b.md', self.record(ChangeKind.MOVE, X, parent=HB, previous=Q).encode())
        self.close()
        view = self.finish('Git misses cross-file duplicate ID; workspace check detects it, agent chooses placement.')
        self.assertEqual(view.objects[X].parent_id, HB)
        self.assertEqual(view.objects[X].document.path, 'b.md')

    def test_moves_of_different_children_keep_both_placements(self):
        self.merge({'b.md': self.record(ChangeKind.MOVE, X, parent=HB)}, {'c.md': self.record(ChangeKind.MOVE, Y, parent=HC, feature=Q)})
        self.close()
        view = self.finish('Independent moves preserve both placements without changing parent Source.')
        self.assertEqual((view.objects[X].parent_id, view.objects[Y].parent_id), (HB, HC))
        self.assertEqual((view.objects[H].source, view.objects[HB].source, view.objects[HC].source), (A, A, A))

    def test_ancestor_removal_can_discard_a_deep_change_without_previous_conflict(self):
        self.merge({'tree.md': self.record(ChangeKind.REMOVED, BR, parent=TR)},
                   {'tree.md': self.record(ChangeKind.MODIFIED, LEAF, parent=BR, feature=Q, body='Remote deep change.', level=4, typed=False)})
        self.close()
        view = self.finish('Current mechanics remove the changed descendant; agent must review, parent Source does not propagate.')
        self.assertTrue(self.closed_view.objects[LEAF].removed)
        self.assertEqual(self.closed_view.objects[LEAF].source, Q)
        self.assertNotIn(LEAF, view.live)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GitMergeTests))

    if args.report and result.wasSuccessful():
        args.report.write_text(json.dumps(RESULTS, ensure_ascii=False, indent=2) + '\n')

    sys.exit(0 if result.wasSuccessful() else 1)
