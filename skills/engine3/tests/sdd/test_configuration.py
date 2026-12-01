"""Проектные схемы, расширения, единственный профиль и bootstrap через CLI."""

import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from skills.engine3.adapters.cli import main
from skills.engine3.adapters.bootstrap import load_bootstrap
from skills.engine3.adapters.configuration import read_configuration
from skills.engine3.adapters.output import schema_part
from skills.engine3.core.models.common import Source
from skills.engine3.core.models.syntax import CodeBlockSyntax
from skills.engine3.core.syntax import Lexer, Parser
from skills.engine3.tests.sdd.support import FORMATS, PROFILE


class ProjectConfigurationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.preset = self.root / 'lightspec'
        (self.preset / 'formats').mkdir(parents=True)
        self.format_text = '''# Политики проекта

## Registry
Purpose: "Проверяемые правила проекта."
Placement: "specs/main/policies/<topic>.md"

```lightspec
{type=policies}
# <text> {label=Root, identifiable, count=1, body=none}
## <text> {label=Policy, identifiable, count=1..*, body=required}
```

## Содержание

Policy описывает проверяемое правило проекта.

## Пример

```markdown
# Policies {type=policies, id="0000000000000001"}

## Rule {id="0000000000000002"}

The rule holds.
```
'''
        self.policy_file = self.preset / 'formats/policies.md'
        self.policy_file.write_text(self.format_text)
        # Учебный Markdown нужен только фикстуре; bootstrap его не интерпретирует.
        example = (FORMATS / 'plan.md').read_text().split('```markdown\n', 1)[1].split('```', 1)[0]
        example = example.replace('\n\n**Изменение:**', '\nCovers: [Rule](ref:0000000000000002)\n\n**Изменение:**')
        self.extension_file = self.preset / 'formats/task.md'
        self.extension_file.write_text('''# Task extension

## Extension

```lightspec
Covers: list(ref(policies.Policy)) {count=0..1}
```

## Содержание

Covers names the implemented policies.

## Пример

```markdown
''' + example + '```\n')
        self.profile_file = self.preset / 'profile.md'
        self.profile_file.write_text(PROFILE.read_text().replace('Implements', 'Covers'))
        self.config = self.root / 'lightspec.json'
        self.config.write_text('{"version":1,"preset":"lightspec"}')

    def run_cli(self, *args, payload='', ok=True, text=False):
        output = io.StringIO()
        code = main(['--root', str(self.root), *args], stdin=io.StringIO(payload), stdout=output)
        self.assertEqual(code, 0 if ok else 1, output.getvalue())
        return output.getvalue() if text else json.loads(output.getvalue())

    def package(self):
        return load_bootstrap(read_configuration(self.root))

    def test_custom_extension_and_profile_work_through_full_and_quick_cycles(self):
        catalog = self.package().validator.catalog.schemas
        self.assertEqual(set(catalog), {'spec', 'plan', 'testrun', 'policies'})
        settings = read_configuration(self.root).describe()
        self.assertEqual(settings['preset'], str(self.preset.resolve()))
        self.assertEqual(settings['profile'], str(self.profile_file.resolve()))
        for route in ('full', 'quick'):
            with self.subTest(route=route):
                slug = 'policy-' + route
                self.run_cli('new', '--feature', slug, '--route', route, '--input', '-',
                             payload='# Change\n\n## Контекст\n\nAdd a rule.\n\n## Границы\n\nOne rule.\n')
                target = self.run_cli('delta', '--feature', slug, '--path', route + '.md', '--input', '-',
                    payload='# Rules {type=policies}\n\n## Rule\n\nThe rule holds.\n')['data']['ids'][1]
                if route == 'full':
                    self.run_cli('transition', '--feature', slug, 'approve-spec', '--confirmed')
                plan = self.run_cli('create', '--feature', slug, 'plan', '--input', '-', payload='''# Plan

## Техническое решение

Use the project rule.

## Tasks

### Work
Status: done
Expected: "Rule holds."
Review: "Inspect the rule."

Implement the rule.
''')
                failed = self.run_cli('transition', '--feature', slug, 'approve-plan', '--confirmed', ok=False)
                self.assertIn('profile.coverage', {item['code'] for item in failed['diagnostics']})
                path = self.root / f'specs/new/{slug}/plan.md'
                path.write_text(path.read_text().replace('Review: "Inspect the rule."', f'Review: "Inspect the rule."\nCovers: [Rule](ref:{target})'))
                self.run_cli('transition', '--feature', slug, 'approve-plan', '--confirmed')
                task = plan['data']['ids'][1]
                self.run_cli('create', '--feature', slug, 'testrun', '--input', '-', payload=f'''# Results

## Review
Task: [Work](ref:{task})
Result: passed
Ran: "2026-11-28T12:00:00+01:00"

Synthetic test fixture: reviewed the rule.
''')
                self.run_cli('transition', '--feature', slug, 'complete')
                self.run_cli('transition', '--feature', slug, 'close', '--confirmed')
                self.run_cli('validate', '--workspace')
                self.assertTrue((self.root / f'specs/main/{route}.md').is_file())

    def test_bootstrap_appends_author_markdown_without_registry_or_profile(self):
        package = self.run_cli('bootstrap', '--json')['data']
        text = self.run_cli('bootstrap', text=True)
        self.assertEqual(text.rstrip(), package['markdown'].rstrip())
        self.assertRegex(package['revision'], r'^sha256:[0-9a-f]{64}$')
        self.assertFalse(package['unchanged'])
        plan = self.package().descriptions['plan']
        self.assertIn(plan.strip(), text)
        self.assertIn('Covers names the implemented policies.', plan)
        self.assertIn('specs/new/<slug>/plan.md', plan)
        self.assertNotIn('## Registry', text)
        self.assertNotIn('```lightspec', text)
        self.assertNotIn('"guards"', text)
        self.assertNotIn('# Профиль пресета', text)
        parsed = Parser(Lexer()).parse_document(Source('plan.md', plan))
        self.assertTrue(parsed.ok, parsed.diagnostics)
        examples = [block for section in parsed.tree.parts[0].children
                    if section.title.text == 'Пример' for block in section.body
                    if isinstance(block, CodeBlockSyntax)]
        self.assertEqual(len(examples), 2)
        self.assertNotIn('Covers: [Rule]', examples[0].content_span.text)
        self.assertIn('Covers: [Rule]', examples[1].content_span.text)
        task = schema_part(self.package().validator.catalog.schemas['plan'].root)['children'][1]['children'][0]
        self.assertTrue(task['extendable'])
        self.assertIn('Covers', [prop['name'] for prop in task['properties']])
        self.run_cli('schema', '--text', ok=False)

    def test_bootstrap_is_read_only_deterministic_and_independent_of_workspace(self):
        def files():
            return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        before = files()
        first = self.run_cli('bootstrap', '--json')['data']
        self.assertEqual(files(), before)
        self.assertEqual(self.run_cli('bootstrap', '--json')['data'], first)
        (self.root / 'specs/main').mkdir(parents=True)
        (self.root / 'specs/main/broken.md').write_bytes(b'\xff')
        self.assertEqual(self.run_cli('bootstrap', '--json')['data'], first)
        self.assertFalse((self.root / '.lightspec').exists())
        self.extension_file.write_text(self.extension_file.read_text().replace('Covers names', 'Covers explicitly names'))
        second = self.run_cli('bootstrap', '--json')['data']
        self.assertNotEqual(second['revision'], first['revision'])
        self.profile_file.write_text(self.profile_file.read_text() + '\nProfile explanation.\n')
        self.assertNotEqual(self.run_cli('bootstrap', '--json')['data']['revision'], second['revision'])
        copied = self.root / 'copied-preset'
        shutil.copytree(self.preset, copied)
        self.config.write_text('{"version":1,"preset":"copied-preset"}')
        expected = self.run_cli('bootstrap', '--json')['data']
        self.config.write_text('{"version":1,"preset":"lightspec"}')
        self.assertEqual(self.run_cli('bootstrap', '--json')['data'], expected)

    def test_required_extension_checks_documents_without_interpreting_prose_examples(self):
        original = self.extension_file.read_text()
        required = original.replace('Covers: list(ref(policies.Policy)) {count=0..1}',
                                    'Covers: list(ref(policies.Policy)) {count=1}')
        self.extension_file.write_text(required)
        package = self.run_cli('bootstrap', '--json')['data']
        self.assertIn('Covers: [Rule]', package['markdown'])
        self.extension_file.write_text(required.replace('Covers: [Rule](ref:0000000000000002)\n', ''))
        self.run_cli('bootstrap', '--json')
        example = self.extension_file.read_text().split('```markdown\n', 1)[1].split('```', 1)[0]
        document = self.root / 'plan.md'
        document.write_text(example)
        failed = self.run_cli('validate', str(document), ok=False)
        self.assertEqual(failed['data'], {})
        self.assertIn('doc.missing_property', {item['code'] for item in failed['diagnostics']})
        self.extension_file.write_text(required.replace('**Изменение:**', '**Изменение:** уточнение'))
        changed = self.run_cli('bootstrap', '--json')['data']
        self.assertNotEqual(changed['revision'], package['revision'])

    def test_revision_tracks_hidden_registry_even_when_agent_description_does_not_change(self):
        before = self.run_cli('bootstrap', '--json')['data']
        description = self.package().descriptions['plan']
        self.extension_file.write_text(self.extension_file.read_text().replace(
            'Covers: list(ref(policies.Policy)) {count=0..1}',
            'Covers: list(ref(policies.Policy)) {count=1}'))
        after = self.run_cli('bootstrap', '--json')['data']
        self.assertEqual(self.package().descriptions['plan'], description)
        self.assertNotEqual(before['revision'], after['revision'])

    def test_bootstrap_appends_all_sections_with_arbitrary_author_headings(self):
        self.policy_file.write_text(self.policy_file.read_text().replace(
            '## Registry', '## Policy declarations').replace('## Содержание', '## Policy guidance').replace(
            '## Пример', '## Policy sample'))
        self.extension_file.write_text(self.extension_file.read_text().replace(
            '## Extension', '## Extra declarations').replace('## Содержание', '## Task guidance').replace(
            '## Пример', '## Complete project plan'))
        text = self.run_cli('bootstrap', text=True)
        plan = self.package().descriptions['plan']
        self.assertIn('## Policy guidance', text)
        self.assertIn('## Policy sample', text)
        self.assertIn('## Complete project plan', plan)
        self.assertIn('## Пример', plan)
        self.assertLess(plan.index('## Пример'), plan.index('## Complete project plan'))
        self.assertIn('Covers: [Rule]', plan)
        self.assertIn('Covers names the implemented policies.', plan)

    def test_extension_metadata_and_broken_declaration_fail_without_partial_output(self):
        original = self.extension_file.read_text()
        for field in ('Purpose', 'Placement'):
            self.extension_file.write_text(original.replace('## Extension\n', f'## Extension\n{field}: "forbidden"\n'))
            failed = self.run_cli('bootstrap', '--json', ok=False)
            self.assertEqual(failed['data'], {})
            self.assertEqual(failed['diagnostics'][0]['code'], 'schema.description_metadata')
        self.extension_file.write_text(original.replace('ref(policies.Policy)', 'ref(absent.Item)'))
        failed = self.run_cli('bootstrap', '--json', ok=False)
        self.assertIn('schema.reference_format', {item['code'] for item in failed['diagnostics']})
        self.assertFalse((self.root / '.lightspec').exists())

    def test_invalid_configuration_reserved_formats_and_missing_profile_fail_before_writes(self):
        original = self.config.read_text()
        invalid = ['{"version":1,"version":1}', '{"version":true,"preset":"lightspec"}',
                   '{"version":1,"unknown":[]}', '{"version":1,"preset":"missing"}',
                   '{"version":1,"task_targets":[]}', '{"version":1,"formats":[]}',
                   '{"version":1,"preset":"lightspec","profile":"other.md"}']
        for raw in invalid:
            with self.subTest(raw=raw):
                self.config.write_text(raw)
                self.run_cli('id', ok=False)
                self.assertFalse((self.root / '.lightspec').exists())
        self.config.unlink()
        self.run_cli('id', ok=False)
        self.config.write_text(original)
        self.profile_file.unlink()
        self.run_cli('bootstrap', ok=False)
        self.profile_file.write_text(PROFILE.read_text().replace('Implements', 'Covers'))
        override = self.preset / 'formats/override.md'
        override.write_text(self.format_text.replace('type=policies', 'type=spec'))
        result = self.run_cli('bootstrap', ok=False)
        self.assertIn('schema.duplicate_format', {item['code'] for item in result['diagnostics']})
        override.unlink()
        self.run_cli('--profile', str(PROFILE), 'schema', ok=False)
        self.run_cli('--formats', str(FORMATS), 'schema', ok=False)


if __name__ == '__main__':
    unittest.main()
