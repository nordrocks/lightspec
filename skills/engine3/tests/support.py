"""Самостоятельные схемы и профиль для тестов механизмов движка.

Здесь нет чтения рабочих форматов, документации или архивов. Интеграционные
тесты SDD загружают поставляемые Registry и профиль отдельно.
"""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from skills.engine3 import (
    DocumentValidator, FormatLoader, Lexer, Parser, ProcessStateMachine,
    SchemaCompiler, Serializer, Source, WorkspaceBuilder,
)
from skills.engine3.adapters import FileStorage
from skills.engine3.adapters.assembly import assemble_workspace
from skills.engine3.core.models.common.builtins import Route, Stage
from skills.engine3.core.models.process import Event, StageEvidence, TransitionRequest
from skills.engine3.core.models.workspace import DocumentInput
from skills.engine3.core.profiles import ProfileCompiler


ROOT_ID = "0000000000000001"
OTHER_ID = "0000000000000002"
THIRD_ID = "0000000000000003"
HEADER = '# Document {type=sample, id="' + ROOT_ID + '"}\n'
SCHEMA = """{type=sample}
kind: enum(a, b)

# <text> {label=Root, identifiable, count=1, body=none}
Type: kind {count=1}
Name: text {count=0..1}
Related: list(ref(sample.Item)) {count=0..1, when=Type:a}
## <text> {label=Item, identifiable, count=0..*, body=required}
Name: text {count=1}
## Details {label=Details, count=1, body=required, when=Type:b}
## Notes {label=Notes, count=0..1, body=required}
"""

# Минимальные материалы для проверки таблицы переходов, ссылок и файловых
# операций. Имена разделов позволяют использовать общие построители документов.
PROCESS_SCHEMAS = (
    """{type=spec}
# <text> {label=Header, identifiable, count=1, body=none}
Route: engine.route {count=1}
Status: engine.stage {count=1}
## Контекст {label=Context, count=1, body=required}
## Границы {label=Scope, count=1, body=required}
## Открытые вопросы {label=OpenQuestions, count=0..1, body=required}
""",
    """{type=plan}
progress: enum(pending, in-progress, done)
# <text> {label=Header, identifiable, count=1, body=none}
## Техническое решение {label=TechnicalSolution, count=1, body=required}
## Tasks {label=Tasks, count=1, body=none}
### <text> {label=Task, identifiable, count=1..*, body=required}
Status: progress {count=1}
Implements: list(ref(requirements.Requirement, contract.Element)) {count=0..1}
Expected: text {count=1}
Review: text {count=1}
## Открытые вопросы {label=OpenQuestions, count=0..1, body=required}
""",
    """{type=testrun}
outcome: enum(passed, failed)
# <text> {label=Header, identifiable, count=1, body=none}
## <text> {label=Check, count=0..*, body=required}
Task: ref(plan.Task) {count=1}
Result: outcome {count=1}
Ran: text {count=1}
""",
    """{type=contract}
kind: enum(operation, model)
# <text> {label=Header, identifiable, count=1, body=required}
## <text> {label=Element, identifiable, count=1..*, body=required}
Type: kind {count=1}
Input: list(ref(contract.Element)) {count=0..1}
""",
    """{type=requirements}
# <text> {label=Header, identifiable, count=1, body=none}
## <text> {label=Requirement, identifiable, count=1..*, body=required}
""",
)


def process_profile(validator):
    """Явный тестовый набор guards, независимый от профиля поставки SDD."""
    forward = ["approve-plan", "complete", "close"]
    result = ProfileCompiler(validator.catalog).compile({"version": 1, "guards": [
        {"before": ["approve-spec", *forward], "count": {"spec.OpenQuestions": "0"}},
        {"before": forward, "count": {"plan.OpenQuestions": "0"},
         "coverage": {"plan.Task.Implements": "1..*"}},
        {"before": ["complete", "close"],
         "equals": {"plan.Task.Status": "done", "testrun.Check.Result": "passed"},
         "coverage": {"testrun.Check.Task": "1"}},
    ]})
    if not result.ok:
        raise AssertionError(result.diagnostics)
    return result.profile


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self.parser = Parser(Lexer())
        self.compiler = SchemaCompiler()
        self.loader = FormatLoader(self.parser)

    def schema(self, value=SCHEMA):
        result = self.parser.parse_schema(Source("schema.md", value))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        return result.tree

    def catalog(self, *values):
        result = self.compiler.compile(self.schema(value) for value in (values or (SCHEMA,)))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        return result.catalog

    def document(self, value):
        result = self.parser.parse_document(Source("document.md", value))
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        return result.tree

    def validate(self, value, schema=SCHEMA):
        return DocumentValidator(self.catalog(schema)).validate(self.document(value))

    def assert_codes(self, result, *codes):
        self.assertFalse(result.ok)
        self.assertEqual({item.code for item in result.diagnostics}, set(codes),
                         [str(item) for item in result.diagnostics])

    def process_schemas(self):
        return [self.schema(value) for value in PROCESS_SCHEMAS]


F, A, Q, H, X, P, T, R, P2, T2 = (f"{value:016x}" for value in range(101, 111))
ACTIVE = "specs/new/login"
ARCHIVED = "specs/archive/login"


class ProcessTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        definitions = self.process_schemas()
        compiled = self.compiler.compile(definitions)
        self.assertTrue(compiled.ok, compiled.diagnostics)
        self.validator = DocumentValidator(compiled.catalog)
        self.profile = self.make_profile(self.validator)
        self.machine = ProcessStateMachine(self.validator, self.profile)
        empty = WorkspaceBuilder(self.validator).build([])
        self.assertTrue(empty.ok, empty.diagnostics)

    def doc(self, path, text):
        return DocumentInput(path, self.document(text))

    def spec(self, stage=Stage.DRAFT, route=Route.FULL, identifier=F):
        return self.doc(f"features/{identifier}/spec.md", f'''# Feature {{type=spec, id="{identifier}"}}
Route: {route}
Status: {stage}

## Контекст

Исправить поведение.

## Границы

Проверить результат.
''')

    def plan(self, *, feature=F, identifier=P, task=T, status="pending", implements=()):
        links = ""

        if implements:
            links = "Implements: " + ", ".join(f"[object](ref:{item})" for item in implements) + "\n"

        return self.doc(f"features/{feature}/plan-{identifier}.md", f'''# Plan {{type=plan, id="{identifier}"}}

## Техническое решение

Использовать существующий обработчик.

## Tasks

### Implementation {{id="{task}"}}
Status: {status}
{links}Expected: "Ожидаемое поведение."
Review: "Проверить вручную."

Настройка обработчика нужна для выполнения изменения.
''')

    def report(self, *, feature=F, task=T, result="passed", duplicate=False, empty=False):
        check = f'''## Manual review
Task: [task](ref:{task})
Result: {result}
Ran: "2026-11-20T12:00:00+01:00"

Проверено вручную, результат соответствует ожиданию.
'''

        return self.doc(f"features/{feature}/testrun.md", f'# Results {{type=testrun, id="{R}"}}\n\n'
                        + ("" if empty else check * (2 if duplicate else 1)))

    def contract(self, feature=F, added=False):
        operation = "Change: ADDED\n" if added else ""
        parent = f"Parent: [API](ref:{H})\n" if added else ""

        return self.doc("api.md", f'''# API {{type=contract, id="{H}"}}
{operation}Source: [feature](ref:{feature})

Описание API.

## Login {{id="{X}"}}
{operation}{parent}Source: [feature](ref:{feature})
Type: operation

Вход пользователя.
''')

    def evidence(self, **values):
        return replace(StageEvidence(), **values)

    def prepare(self, spec, event, evidence=None, confirmed=True):
        return self.machine.prepare(spec, TransitionRequest(event, confirmed), evidence=evidence)

    def good(self, result, stage):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.transition.after, stage)
        self.assertTrue(self.validator.validate(result.transition.spec.tree).ok)

        return result.transition

    def bad(self, result, *codes):
        self.assertFalse(result.ok)
        self.assertIsNone(result.transition)
        self.assertTrue(set(codes) <= {item.code for item in result.diagnostics},
                        [str(item) for item in result.diagnostics])

    def archive(self):
        archived = self.spec(Stage.CLOSED, identifier=A)
        main = self.contract(A)
        history = archived
        built = WorkspaceBuilder(self.validator).build([archived, main])
        self.assertTrue(built.ok, built.diagnostics)

        return self.evidence(main=(main,), completed=(history,))

    def make_profile(self, validator):
        return process_profile(validator)


class OperationTestCase(ProcessTestCase):
    def setUp(self):
        super().setUp()
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.storage = FileStorage(self.root)
        self.operations = assemble_workspace(self.validator, self.storage, profile=self.profile)[0]

    def put(self, path, value, mode=0o644):
        if hasattr(value, "tree"):
            from skills.engine3 import Serializer
            value = Serializer().document(value.tree).encode("utf-8")

        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)
        target.chmod(mode)

    def read(self, path):
        return (self.root / path).read_bytes()

    def files(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file() and ".lightspec" not in path.parts}

    def seed(self, *, stage=Stage.IMPLEMENTED, route=Route.FULL, delta=True):
        self.put(ACTIVE + "/spec.md", self.spec(stage, route))
        self.put(ACTIVE + "/plan.md", self.plan(status="done", implements=(X,) if delta else ()))
        self.put(ACTIVE + "/testrun.md", self.report())

        if delta:
            self.put(ACTIVE + "/delta/api.md", self.contract(added=True))

    def request(self, event, confirmed=True):
        return TransitionRequest(event, confirmed)

    def close(self, identifier="close-login", service=None):
        return (service or self.operations).execute(identifier, "login", self.request(Event.CLOSE))

    def good(self, result, status="committed"):
        self.assertTrue(result.ok, [str(item) for item in result.diagnostics])
        self.assertEqual(result.status, status)

        return result

    def bad(self, result, code):
        self.assertFalse(result.ok)
        self.assertIn(code, {item.code for item in result.diagnostics}, [str(item) for item in result.diagnostics])

    def seed_archive(self, main, delta):
        archived = self.spec(Stage.CLOSED, identifier=A)
        self.put("specs/archive/base/spec.md", archived)
        self.put("specs/archive/base/delta/api.md", delta)
        self.put("specs/main/api.md", main)
        built = WorkspaceBuilder(self.validator).build([archived, main])
        self.assertTrue(built.ok, built.diagnostics)

    def target_service(self, target, storage=None):
        return assemble_workspace(self.validator, storage or self.storage,
                          profile=self.operations.process.profile, target_main=target)[0]

    def modified_delta(self, previous=A, body="Reviewed behavior."):
        return f'''## Login {{id="{X}"}}
Change: MODIFIED
Parent: [API](ref:{H})
Previous: [previous](ref:{previous})
Source: [feature](ref:{F})
Type: operation

{body}
'''.encode()
