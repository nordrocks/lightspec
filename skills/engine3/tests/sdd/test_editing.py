"""Новый документный CLI: реальные файлы, пакетные изменения и переходы."""
from __future__ import annotations

import io
import json
from pathlib import Path
import unittest

from skills.engine3.adapters.cli import main
from skills.engine3.core.editing import DocumentEditor, strip_guidance
from skills.engine3.core.models.common import Source
from skills.engine3.core.models.syntax import DocumentSyntax
from skills.engine3.core.syntax import Serializer
from skills.engine3.tests.sdd import test_cli
from skills.engine3.tests.sdd.support import sdd_validator


class DocumentEditingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_cli.CLITests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.cli = self.fixture.run_cli
        self.editor = DocumentEditor(sdd_validator())

    def read(self, path, feature='revision'):
        return self.cli('get', path, '--feature', feature, '--json')['data']['documents'][0]

    def edited(self, path):
        return self.root / 'specs/new/revision/delta' / path.replace('.md', '.edit')

    def test_get_edits_complete_file_hides_metadata_and_preserves_draft(self):
        previous, feature, header, child = self.fixture.revision()
        doc = self.read('_contracts/api.md')
        self.assertIn(header, doc['markdown'])
        self.assertIn(child, doc['markdown'])
        self.assertNotIn('Source:', doc['markdown'])
        self.assertIn('lightspec:guide', doc['markdown'])
        path = self.root / doc['edit']
        original_main = (self.root / 'specs/main/_contracts/api.md').read_bytes()
        changed = path.read_text().replace('Открывает сессию.', 'New behavior.')
        path.write_text(changed)
        self.assertEqual(self.read('_contracts/api.md')['markdown'], changed)
        self.cli('delta', '--feature', 'revision')
        delta_path = path.with_suffix('.md')
        delta = delta_path.read_bytes()
        self.assertNotIn(b'lightspec:guide', delta)
        self.assertNotIn(header.encode() + b'"}', delta.splitlines()[0])
        self.assertIn(child.encode(), delta)
        self.assertEqual((self.root / 'specs/main/_contracts/api.md').read_bytes(), original_main)
        self.cli('delta', '--feature', 'revision')
        self.assertEqual(delta_path.read_bytes(), delta)
        # Возврат к исходному тексту снимает прежнюю модификацию.
        path.write_text(path.read_text().replace('New behavior.', 'Открывает сессию.'))
        self.cli('delta', '--feature', 'revision')
        self.assertFalse(delta_path.exists())

    def test_new_section_gets_id_and_whole_file_removal_is_not_inferred_for_other_files(self):
        self.fixture.revision()
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        p.write_text(p.read_text() + '\n## logout\nType: operation\n\nClose session.\n')
        result = self.cli('delta', '--feature', 'revision')
        self.assertEqual(len(result['data']['ids']), 1)
        self.assertIn(result['data']['ids'][0], p.read_text())
        text = strip_guidance(p.read_text())
        p.write_text(text.split('\n## logout', 1)[0] + '\n')
        self.cli('delta', '--feature', 'revision')
        self.assertFalse(p.with_suffix('.md').exists())

    def test_rename_is_move_and_changed_id_cannot_be_duplicated(self):
        self.fixture.revision()
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        moved = p.with_name('renamed.edit')
        moved.write_text(p.read_text())
        before = self.fixture.files()
        self.cli('delta', '--feature', 'revision', ok=False)
        self.assertEqual(self.fixture.files(), before)
        p.unlink()
        self.cli('get', '_contracts/api.md', '--feature', 'revision', '--json', ok=False)
        self.assertFalse(p.exists())
        self.cli('delta', '--feature', 'revision')
        delta = moved.with_suffix('.md').read_text()
        self.assertIn('Change: MOVE', delta)
        self.assertNotIn('Change: ADDED', delta)

    def test_create_skeleton_is_not_validated_as_complete_until_compilation(self):
        self.fixture.revision()
        result = self.cli('create', 'adr', '--feature', 'revision', '--path', '_project/adr/sessions.md', '--title', 'Server sessions')['data']
        p = self.root / result['edit']
        self.assertTrue(p.exists())
        self.assertIn('## Контекст', result['markdown'])
        self.assertIn('Replaces', result['markdown'])
        before = self.fixture.files()
        self.cli('delta', '--feature', 'revision', ok=False)
        self.assertEqual(self.fixture.files(), before)
        tree = self.editor.parse(Source(str(p), p.read_text()))
        for section in tree.parts[0].children:
            from skills.engine3.core.models.syntax import TextSyntax
            section.body = [TextSyntax('Meaningful content.\n')]
        p.write_text(Serializer().document(tree))
        self.cli('delta', '--feature', 'revision')
        self.assertIn('Change: ADDED', p.with_suffix('.md').read_text())

    def test_new_feature_and_material_skeletons_compile_and_close_without_edit_artifacts(self):
        result = self.cli('new', '--feature', 'simple', '--route', 'quick')['data']
        spec = self.root / result['edit']
        tree = self.editor.parse(Source(str(spec), spec.read_text()))
        from skills.engine3.core.models.syntax import TextSyntax
        for section in tree.parts[0].children:
            section.body = [TextSyntax('A scoped change.\n')]
        spec.write_text(Serializer().document(tree))
        plan_data = self.cli('create', 'plan', '--feature', 'simple')['data']
        plan = self.root / plan_data['edit']
        tree = self.editor.parse(Source(str(plan), plan.read_text()))
        tree.parts[0].children[0].body = [TextSyntax('Implement the change.\n')]
        task = tree.parts[0].children[1].children[0]
        task.body = [TextSyntax('Change files and check behavior.\n')]
        for prop in task.properties:
            if prop.name.text in ('Expected', 'Review'):
                prop.value.items[0].text = 'Expected behavior is verified.'
        plan.write_text(Serializer().document(tree))
        # Ошибка перехода не сохраняет даже успешно разобранный spec.
        valid_plan = plan.read_text()
        plan.write_text(valid_plan.replace('Expected behavior is verified.', '', 1))
        before = self.fixture.files()
        self.cli('transition', '--feature', 'simple', 'approve-plan', '--confirmed', ok=False)
        self.assertEqual(self.fixture.files(), before)
        plan.write_text(valid_plan)
        # transition собирает актуальные .edit без отдельного validate/status.
        self.cli('transition', '--feature', 'simple', 'approve-plan', '--confirmed')
        plan.write_text(plan.read_text().replace('Status: pending', 'Status: done'))
        report = self.cli('create', 'testrun', '--feature', 'simple')['data']
        p = self.root / report['edit']
        raw = p.read_text()
        start = raw.index('## <Название Check>')
        sample = raw[start:raw.index('\n-->', start)]
        tree = self.editor.parse(Source(str(p), strip_guidance(raw) + '\n' + sample + '\n'))
        check = tree.parts[0].children[0]
        from skills.engine3.core.models.syntax import PropertySyntax, SymbolSyntax, ValueSyntax, ReferenceSyntax, StringSyntax
        task_id = next(item.value.text for item in task.annotation.items if item.name.text == 'id')
        check.body = [TextSyntax('Behavior checked.\n')]
        check.properties = [PropertySyntax(SymbolSyntax('Task'), ValueSyntax([ReferenceSyntax('Work', task_id)])),
            PropertySyntax(SymbolSyntax('Result'), ValueSyntax([SymbolSyntax('passed')])),
            PropertySyntax(SymbolSyntax('Ran'), ValueSyntax([StringSyntax('2026-11-29T12:00:00+01:00')]))]
        p.write_text(Serializer().document(tree))
        self.cli('transition', '--feature', 'simple', 'complete')
        report_bytes = p.read_bytes()
        p.unlink()
        before = self.fixture.files()
        self.cli('transition', '--feature', 'simple', 'close', '--confirmed', ok=False)
        self.assertEqual(self.fixture.files(), before)
        p.write_bytes(report_bytes)
        self.cli('transition', '--feature', 'simple', 'close', '--confirmed')
        archive = self.root / 'specs/archive/simple'
        self.assertTrue((archive / 'spec.md').exists())
        self.assertEqual(list(archive.rglob('*.edit')), [])
        self.assertEqual(list(archive.rglob('.edit.json')), [])

    def test_deletion_and_cross_file_move_are_distinguished_by_ids(self):
        self.fixture.revision()
        source = self.read('_contracts/api.md')
        destination = self.cli('create', 'contract', '--feature', 'revision', '--path', '_contracts/second.md', '--title', 'Second')['data']
        src = self.root / source['edit']
        dst = self.root / destination['edit']
        left = self.editor.parse(Source(str(src), src.read_text()))
        right = self.editor.parse(Source(str(dst), dst.read_text()))
        # Новый каркас имеет обязательный Element; заменяем его перенесённым.
        right.parts[0].children = left.parts[0].children
        left.parts[0].children = []
        from skills.engine3.core.models.syntax import TextSyntax
        right.parts[0].body = [TextSyntax('Second interface.\n')]
        # contract требует минимум один Element: исходный документ удаляется целиком.
        src.unlink()
        dst.write_text(Serializer().document(right))
        self.cli('delta', '--feature', 'revision')
        old_delta = src.with_suffix('.md').read_text()
        new_delta = dst.with_suffix('.md').read_text()
        self.assertIn('Change: REMOVED', old_delta)
        self.assertIn('Change: MOVE', new_delta)
        self.assertIn('Change: ADDED', new_delta)

    def test_independent_target_change_is_preserved_and_overlapping_change_is_atomic(self):
        previous, _, _, child = self.fixture.revision()
        main_path = self.root / 'specs/main/_contracts/api.md'
        main_path.write_text(main_path.read_text() + f'\n## Other {{id="0000000000000999"}}\nSource: [Base](ref:{previous})\nType: operation\n\nOther behavior.\n')
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        p.write_text(p.read_text().replace('Открывает сессию.', 'Local change.'))
        main_path.write_text(main_path.read_text().replace('Other behavior.', 'Remote change.'))
        self.cli('delta', '--feature', 'revision')
        self.assertIn('Remote change.', p.read_text())
        delta = p.with_suffix('.md').read_bytes()
        self.cli('delta', '--feature', 'revision')
        self.assertEqual(p.with_suffix('.md').read_bytes(), delta)
        main_path.write_text(main_path.read_text().replace('Открывает сессию.', 'Conflicting change.'))
        before = self.fixture.files()
        result = self.cli('delta', '--feature', 'revision', ok=False)
        self.assertIn('edit.conflict', {d['code'] for d in result['diagnostics']})
        self.assertEqual(before, self.fixture.files())
        # После просмотра цели агент передаёт объединённый текст и явный экспорт.
        import shutil
        target = Path(self.fixture.temp.name) / 'updated-target'
        shutil.copytree(self.root / 'specs/main', target)
        p.write_text(p.read_text().replace('Local change.', 'Merged local and remote change.'))
        self.cli('delta', '--feature', 'revision', '--target-main-root', str(target))
        self.assertIn('Merged local and remote', p.read_text())

    def test_invalid_batch_and_repeated_creation_do_not_partially_write(self):
        self.fixture.revision()
        args = ('create', 'adr', '--feature', 'revision', '--path', '_project/adr/sessions.md', '--operation-id', 'create-retry')
        first = self.cli(*args)
        before = self.fixture.files()
        self.assertEqual(self.cli(*args)['status'], 'replayed')
        self.assertEqual(before, self.fixture.files())
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        p.write_text(p.read_text().replace('Открывает сессию.', 'Valid changed behavior.'))
        before = self.fixture.files()
        # ADR ещё не заполнен: ни одна из правок не фиксируется в compact-дельту.
        self.cli('delta', '--feature', 'revision', ok=False)
        self.assertEqual(before, self.fixture.files())

    def test_target_file_move_preserves_local_edit_and_relocates_working_copy(self):
        self.fixture.revision()
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        p.write_text(p.read_text().replace('Открывает сессию.', 'Local behavior.'))
        main_path = self.root / 'specs/main/_contracts/api.md'
        main_path.rename(main_path.with_name('renamed.md'))
        self.cli('delta', '--feature', 'revision')
        self.assertFalse(p.exists())
        moved = p.with_name('renamed.edit')
        self.assertIn('Local behavior.', moved.read_text())
        first = moved.with_suffix('.md').read_bytes()
        self.cli('delta', '--feature', 'revision')
        self.assertEqual(moved.with_suffix('.md').read_bytes(), first)

    def test_get_is_atomic_and_new_id_mapping_avoids_reading_files_again(self):
        self.fixture.revision()
        before = self.fixture.files()
        self.cli('get', '_contracts/api.md', 'missing.md', '--feature', 'revision', '--json', ok=False)
        self.assertEqual(before, self.fixture.files())
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        p.write_text(p.read_text() + '\n## logout\nType: operation\n\nClose session.\n')
        result = self.cli('delta', '--feature', 'revision', '--input', str(p))['data']
        self.assertEqual(result['assigned'], [{'id': result['ids'][0], 'path': '_contracts/api.md', 'title': 'logout', 'part': 'Element'}])
        p.with_suffix('.md').chmod(0o600)
        self.cli('delta', '--feature', 'revision')
        self.assertEqual(p.with_suffix('.md').stat().st_mode & 0o777, 0o600)

    def test_explicit_target_get_can_prepare_documents_from_conflicting_compact_delta(self):
        previous, _, _, child = self.fixture.revision()
        local = f'## login {{id="{child}"}}\nType: operation\n\nLocal intent.\n'
        self.cli('delta', '--feature', 'revision', '--input', '-', payload=local)
        compact = (self.root / 'specs/new/revision/delta/_contracts/api.md').read_bytes()
        remote_id = '0000000000000888'
        remote = self.root / 'specs/archive/remote/spec.md'
        remote.parent.mkdir(parents=True)
        remote.write_text((self.root / 'specs/archive/login/spec.md').read_text().replace(previous, remote_id))
        import shutil
        target = Path(self.fixture.temp.name) / 'target'
        shutil.copytree(self.root / 'specs/main', target)
        p = target / '_contracts/api.md'
        p.write_text(p.read_text().replace(previous, remote_id).replace('Открывает сессию.', 'Remote intent.'))
        doc = self.cli('get', '_contracts/api.md', '--feature', 'revision', '--target-main-root', str(target), '--json')['data']['documents'][0]
        self.assertIn('Local intent.', doc['markdown'])
        self.assertEqual((self.root / 'specs/new/revision/delta/_contracts/api.md').read_bytes(), compact)
        edit = self.root / doc['edit']
        edit.write_text(edit.read_text().replace('Local intent.', 'Reviewed merged intent.'))
        self.cli('delta', '--feature', 'revision', '--target-main-root', str(target))
        self.assertIn('Reviewed merged intent.', edit.read_text())

    def test_new_sibling_order_is_preserved_and_unsupported_reordering_is_reported(self):
        self.fixture.revision()
        self.read('_contracts/api.md')
        p = self.edited('_contracts/api.md')
        p.write_text(p.read_text() + '\n## first new\nType: operation\n\nFirst.\n\n## second new\nType: operation\n\nSecond.\n')
        self.cli('delta', '--feature', 'revision')
        tree = self.editor.parse(Source(str(p), p.read_text()))
        self.assertEqual([c.title.text for c in tree.parts[0].children], ['login','first new','second new'])
        # Существующие после предыдущей сборки новые объекты ещё не входят в T;
        # порядок их записи можно пересобрать, но перестановка объектов T запрещена.
        main = self.root / 'specs/main/_contracts/api.md'
        previous = self.fixture.source({'markdown': main.read_text()})
        main.write_text(main.read_text() + f'\n## existing {{id="0000000000000777"}}\nSource: [Base](ref:{previous})\nType: operation\n\nExisting.\n')
        self.cli('delta', '--feature', 'revision')
        tree = self.editor.parse(Source(str(p), p.read_text()))
        tree.parts[0].children[0], tree.parts[0].children[1] = tree.parts[0].children[1], tree.parts[0].children[0]
        p.write_text(Serializer().document(tree))
        before = self.fixture.files()
        result = self.cli('delta', '--feature', 'revision', ok=False)
        self.assertIn('edit.order', {d['code'] for d in result['diagnostics']})
        self.assertEqual(self.fixture.files(), before)

    def test_links_between_new_objects_and_materials_exist_before_first_delta(self):
        from skills.engine3.core.editing import annotation
        from skills.engine3.core.models.syntax import PartSyntax, PropertySyntax, ReferenceSyntax, StringSyntax, SymbolSyntax, TextSyntax, ValueSyntax
        self.fixture.revision()
        operation_id, task_id = self.cli('id', '--count', '2')['data']['ids']
        api = self.read('_contracts/api.md')
        p = self.root / api['edit']
        p.write_text(p.read_text() + f'\n## New operation {{id="{operation_id}"}}\nType: operation\n\nNew behavior.\n')
        req = self.cli('create', 'requirements', '--feature', 'revision', '--path', 'auth/new-requirements.md')['data']
        q = self.root / req['edit']
        tree = self.editor.parse(Source(str(q), q.read_text()))
        tree.parts[0].body = [TextSyntax('Rules for the change.\n')]
        rule = tree.parts[0].children[0]
        requirement_id = next(item.value.text for item in rule.annotation.items if item.name.text == 'id')
        scenario = rule.children[0]
        scenario.body = [TextSyntax('The new operation satisfies the rule.\n')]
        scenario.properties = [PropertySyntax(SymbolSyntax('Contracts'), ValueSyntax([ReferenceSyntax('New operation', operation_id)]))]
        q.write_text(Serializer().document(tree))
        plan = self.cli('create', 'plan', '--feature', 'revision')['data']
        plan_path = self.root / plan['edit']
        tree = self.editor.parse(Source(str(plan_path), plan_path.read_text()))
        tree.parts[0].children[0].body = [TextSyntax('Implement the operation.\n')]
        task = tree.parts[0].children[1].children[0]
        task.annotation = annotation(None, task_id)
        task.title = TextSyntax('Implement additions')
        task.body = [TextSyntax('Implement and check the changed behavior.\n')]
        task.properties = [PropertySyntax(SymbolSyntax('Status'), ValueSyntax([SymbolSyntax('done')])),
            PropertySyntax(SymbolSyntax('Expected'), ValueSyntax([StringSyntax('New behavior holds.')])),
            PropertySyntax(SymbolSyntax('Review'), ValueSyntax([StringSyntax('Run focused checks.')])),
            PropertySyntax(SymbolSyntax('Implements'), ValueSyntax([ReferenceSyntax('Rule', requirement_id), ReferenceSyntax('Operation', operation_id)]))]
        plan_path.write_text(Serializer().document(tree))
        report = self.cli('create', 'testrun', '--feature', 'revision')['data']
        report_path = self.root / report['edit']
        tree = self.editor.parse(Source(str(report_path), report_path.read_text()))
        check = PartSyntax(2, TextSyntax('Synthetic review'), properties=[
            PropertySyntax(SymbolSyntax('Task'), ValueSyntax([ReferenceSyntax('Implement additions', task_id)])),
            PropertySyntax(SymbolSyntax('Result'), ValueSyntax([SymbolSyntax('passed')])),
            PropertySyntax(SymbolSyntax('Ran'), ValueSyntax([StringSyntax('2026-11-29T12:00:00+01:00')]))],
            body=[TextSyntax('Synthetic fixture for checking reference resolution.\n')])
        tree.parts[0].children = [check]
        report_path.write_text(Serializer().document(tree))
        # Все ссылки записаны до единственной пакетной сборки.
        result = self.cli('delta', '--feature', 'revision')
        self.assertEqual(set(result['data']['ids']), {operation_id, task_id})
        self.assertIn(f'ref:{operation_id}', (self.root / 'specs/new/revision/delta/auth/new-requirements.md').read_text())
        self.assertIn(f'ref:{task_id}', (self.root / 'specs/new/revision/testrun.md').read_text())

    def test_removed_cli_commands_and_old_get_flags_are_rejected(self):
        for args in [('schema',), ('config',), ('get', 'id', '--text'), ('get', 'id', '--metadata-only')]:
            with self.subTest(args=args):
                output = io.StringIO()
                self.assertEqual(main(list(args), stdout=output), 1)
                self.assertEqual(json.loads(output.getvalue())['diagnostics'][0]['code'], 'cli.input')
