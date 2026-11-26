# engine3

Общие модели, syntax, схемы, проверка/создание документов, Workspace,
индексы ID, ссылки, запросы графа, delta, история и машина состояний
с проверками стадий, операции и файловая запись через независимый [filetx](../filetx/README.md). Только стандартная библиотека
Python 3.10+; файловый адаптер использует POSIX. Все семь этапов реализованы.
Переносимый CLI и рабочие Registry: [CLI.md](CLI.md).

## Использование

Из корня репозитория:

```python
from skills.engine3 import Lexer, Parser, Serializer, Source

parser = Parser(Lexer())
source = Source("spec.md", '# Пример {type=spec, id="abc"}\nStatus: DRAFT\n')
result = parser.parse_document(source)

if result.ok:
    text = Serializer().document(result.tree)
else:
    for diagnostic in result.diagnostics:
        print(diagnostic)
```

ID abc в примере намеренно синтаксически допустим. Parser сохраняет
его в AST; DocumentValidator сообщит об ошибке формата ID.

Один Lexer передаётся Parser через конструктор. parse_document и
parse_schema используют общую лексику и отдельные точки входа грамматики.
Состояние сканирования принадлежит одному вызову, экземпляры сервисов
можно переиспользовать.

## Разбор Registry

Внешний документ разбирается через parse_document. Выбранный кодовый блок
с info lightspec содержит content_span, который можно передать напрямую:

```python
schema_result = parser.parse_schema(code_block.content_span)
```

Все диапазоны и диагностические позиции остаются в координатах исходного
файла. Source и сервисы syntax не обращаются к файловой системе.
FormatLoader(parser).parse(source) выполняет оба разбора: выбирает
единственный `## Registry` и единственный прямой lightspec-блок его тела.

## Компиляция, проверка и создание

```python
from skills.engine3 import DocumentFactory, DocumentValidator, SchemaCompiler
from skills.engine3.core.models.formats import PartInput
from skills.engine3.core.models.syntax import StringSyntax, ValueSyntax

definition = parser.parse_schema(Source("sample.registry", """{type=sample}
# <text> {label=Root, identifiable, count=1, body=optional}
Name: text {count=1}
"""))
assert definition.ok
compiled = SchemaCompiler().compile([definition.tree])
assert compiled.ok, compiled.diagnostics
validator = DocumentValidator(compiled.catalog)
factory = DocumentFactory(validator, parser)
created = factory.create("sample", PartInput(
    "Root", "Пример", {"Name": ValueSyntax([StringSyntax("Значение")])},
))
assert created.ok, created.diagnostics
assert validator.validate(created.document).ok
text = Serializer().document(created.document)
```

Компилятор принимает весь набор AST определений. Сначала объявляет имена,
затем разрешает локальные и квалифицированные enum, условия и цели типов
ref. Порядок загрузки не влияет на результат. При ошибках catalog=None;
частично проверенный каталог не публикуется. Диагностики определения
имеют префикс schema., документа — doc., запроса создания — create.

DocumentValidator возвращает диагностики, привязки исходных частей к
PartSchema и PendingReference с ожидаемыми типами целей. Он проверяет
свойства, типы, ID, собственное тело, count/body/when и строгий порядок.
При неверном дискриминаторе when зависимые проверки подавляются.
Фиксированный заголовок всегда имеет приоритет перед свободным.
AST не изменяется; результат проверки при ошибке может содержать частичные
привязки. Существование и фактический тип объектов по ID проверяет Workspace.

PartInput задаёт метку части, свободный заголовок, значения свойств, тело
и данные включаемых детей. Фиксированный заголовок берётся из схемы;
порядок свойств и детей — тоже. Все обязательные данные передаются сразу,
отсутствующие разделы и значения диагностируются. Необязательные узлы
без данных не создаются. Тело разбирается тем же Parser и не может вводить
структурные заголовки за пределами блоков кода.

DocumentFactory выдаёт ID адресуемым узлам и проверяет результат тем же
валидатором. При ошибке возвращает document=None и пустой набор выданных ID.
occupied_ids — известные занятые ID, переданные вызывающим компонентом;
дополнительные ID текущего создания учитываются автоматически.
Для проверки занятости во всём загруженном проекте передаётся
workspace.ids.occupied_ids. Контекстное заполнение служебных свойств
выполняет Authoring. Сама фабрика не записывает файлы; compose_object
собирает собственную версию без предков, её контекст проверяет DeltaApplier.

Модели схем, проверки и создания разделены в core/models/formats/;
сервисы — в core/formats. Подробнее: [семантический этап](../../engine2g/17-schemas.md).

## Workspace и запросы

```python
from skills.engine3 import WorkspaceBuilder, WorkspaceQueries
from skills.engine3.core.models.workspace import DocumentInput

# created и validator — из примера выше; чтение файлов ядру не требуется.
built = WorkspaceBuilder(validator).build([
    DocumentInput("main/sample.md", created.document),
])
assert built.ok, built.diagnostics
workspace = built.workspace
queries = WorkspaceQueries(workspace, "main")  # Состояние выбирается явно.
page = queries.search("Пример")
identifier = page.items[0].reference.target
content = queries.get(identifier)
context = queries.context(identifier, depth=1)
if context.incomplete:
    continuation = queries.continue_context(context.cursor)
```

Builder проверяет полные документы, разрешает ref по ID и типу,
строит граф ссылочных свойств и отдельно проверяет inline doc-ссылки тела.
Внутри ограждённого и строчного кода ссылки считаются примерами.
Источником связи из части без ID служит ближайший содержащий объект с ID;
конкретная часть/свойство и исходная позиция сохраняются в Relation.

views={feature_id: documents} принимает отдельное **полное** состояние
фичи. Оно не объединяется с main автоматически. Сырые активные/архивные
delta передаются отдельно как history=[HistoryInput(feature_id, document)].
Builder извлекает из них свидетельства идентичности, но не применяет
изменения. Для применения используется DeltaApplier; полную согласованность
архива и main проверяет HistoryChecker.

Один ID может иметь несколько версий при подтверждённой связи Source/Previous.
Два ADDED с одним ID — коллизия; удалённые исторические ID остаются занятыми.
Если происхождение разных Source не подтверждено, построение возвращает
identity_unproven вместо догадки. Для узла без Source можно совместно
использовать один неизменённый AST в нескольких состояниях; отдельные
деревья не объединяются только по одинаковым заголовку или пути.

Запросы: поиск с фильтрами формата/метки, своё содержимое по ID, входящие/
исходящие связи и BFS-контекст. Поиск ранжирует точный заголовок, слова
заголовка, затем собственное тело; по умолчанию 20 результатов с next_offset.
Контекст по умолчанию ограничен одним переходом, 20 объектами и 20 000
символами содержимого; курсор продолжает обход без повторов. Слишком большой
объект не обрезается — возвращается required_characters. Ошибочные запросы
дают QueryError с Diagnostic. Все чтения сохраняют исходные деревья.

Устаревшая подпись ref не ломает связь: label_updates содержит ожидаемый
заголовок для будущей операции записи. Авторские подписи doc не заменяются.
После внешней правки AST Workspace следует пересобрать; индексы — снимок.
Подробнее: [Workspace и запросы](../../engine2g/18-workspace.md).

## Delta и история

`DeltaCompiler().compile(feature_id, delta_documents)` проверяет матрицу
ADDED/MODIFIED/MOVE/REMOVED, обязательные служебные поля, уникальность
операций и минимальную форму MOVE/REMOVED. Общий Parser уже разобрал файлы;
повторный Lexer и контекстный Header не требуются.

`HistoryChecker(validator).check(main_view, completed_features)` получает
FeatureHistory(spec, deltas) завершённых фич. Проверяет Based-on, Previous,
независимые создания, параллельные версии и ожидаемые данные main. MOVE
находит содержимое по предыдущей версии; quick без delta входит в heads,
но не меняет Source объектов. Подписи ref при сравнении не учитываются.

После отдельной проверки архива/состояния применяется delta:

```python
from skills.engine3 import DeltaApplier
from skills.engine3.core.models.delta import BaseSnapshot

# Входы подготовлены вызывающей операцией; base_view получен по Base-commit.
# workspace, validator, feature_id, delta_documents, base_view, base_sha
# — уже загруженные данные, чтения диска и Git внутри apply нет.
applied = DeltaApplier(validator).apply(
    workspace, feature_id, delta_documents,
    base=BaseSnapshot(base_view, base_sha),
)
if applied.ok:
    result_view = applied.workspace.views[feature_id]
```

BaseSnapshot обязателен; SHA сверяется с Base-commit spec. Проверяются
исходные/актуальные версии, Parent, пути, схема и ссылки полного результата.
Предполагаемое состояние построено отдельно; исходные AST и метаданные
не переписываются. Служебные поля сохраняются в applied.batch, main-проекция
содержит Source без Change/Parent/Previous.

Изменение родителя сохраняет независимых детей; MOVE переносит актуальное
поддерево. Каскадное удаление сравнивает обе стороны базы и учитывает явные
переносы наружу. Старые объекты остаются в applied.removed для анализа.
Удалённый объект сохраняется в рабочем дереве и едином индексе с change=REMOVED.
Материалы фичи разрешают ссылки на него обычным поиском ID и проверкой типа.
Живые знания не могут ссылаться на REMOVED: это нарушило бы целостность main.
Для чтения удаления: queries.get(id, include_removed=True) либо такой же
флаг context; результат явно помечен removed. Поиск выдаёт действующие объекты.

Подробнее и границы проверок: [delta и история](../../engine2g/19-delta-and-history.md).

## Как читать код

В коде добавлены описания ролей классов, контрактов методов и примеры
неочевидных случаев. Удобный порядок чтения:

1. [Исходник и позиции](core/models/common/source.py), [значения](core/models/syntax/values.py)
   и [деревья AST](core/models/syntax/trees.py): что сохраняет синтаксический разбор.
2. [Lexer](core/syntax/lexer.py) и [Parser](core/syntax/parser.py): границы тела,
   аннотации, ссылки, точки входа и физическое дерево заголовков.
3. [Модели схем](core/models/formats/schemas.py) и [компилятор](core/formats/compiler.py):
   когда синтаксическое имя становится разрешённым типом.
4. [Валидатор](core/formats/validator.py): три результата when, приоритет
   фиксированного заголовка, количество и порядок экземпляров.
5. [Фабрика](core/formats/factory.py) и [Serializer](core/syntax/serializer.py):
   создание с выдачей ID и обратная запись без файловых операций.
6. [Проверка грамматики](tests/check_grammar.py): FIRST/FOLLOW/SELECT,
   LL(1)-таблица и независимый распознаватель для сравнения с Parser.
7. [Workspace](core/models/workspace/state.py), [сборка](core/workspace/builder.py),
   [идентичность](core/workspace/identity.py) и [запросы](core/workspace/queries.py):
   границы состояний, история ID, разрешение ссылок и ограниченная выдача контекста.
8. [Delta](core/delta/compiler.py), [применение](core/delta/applier.py),
   [версии и сборка](core/delta/state.py), [история](core/history/checker.py):
   матрица операций, независимые ID, точная база и проверка архива/main.

## Модели и запись

Модели разделены на слои; `core.models` не импортирует их все сразу.
Используйте конкретные подпакеты:

| Подпакет | Данные |
|---|---|
| `core.models.common` | Исходный текст, позиции и диагностика |
| `core.models.syntax` | Значения, AST и результат разбора |
| `core.models.formats` | Схемы, проверка и создание документов |
| `core.models.workspace` | Входы, состояния, индексы и результаты запросов |
| `core.models.delta` | Изменения, версии, база и данные существующей истории |
| `core.models.process` | Стадии, события, свидетельства и переходы |

В `operations/models` находятся `layout`, `requests`, `results`. Файловые
модели и StoragePort принадлежат соседнему пакету [filetx](../filetx/README.md);
`operations/ports.py` подключает этот контракт. Адаптер FileStorage выбирает
прежний журнал `.lightspec`. Правила применения, базы и истории пока не меняются.

- Source хранит исходный текст без нормализации LF/CRLF/CR; Span —
  полуоткрытый диапазон в символах, строки и столбцы считаются с 1.
- PartSyntax[P] переиспользуется для свойств документа и объявлений схемы.
- Свойства, параметры и члены enum хранят порядок и повторы.
- Флаг аннотации — элемент с value=None. Строка и символ имеют разные узлы.
- Ссылки, диапазоны и условия разобраны структурно, без разрешения имён.
- При ошибке ParseResult содержит диагностику и tree=None. Лексический
  результат сохраняет незакрытый кодовый блок для диагностики.
- Serializer канонически оформляет служебные строки, сохраняет текст тела
  и исходные блоки кода. CodeBlockSyntax — неизменяемый буквальный фрагмент;
  для изменения кода можно заменить его новым разобранным фрагментом.
  Наличие BOM и финального перевода сохраняется у существующего источника.
- Сериализация возвращает текст и не выполняет неявную семантическую проверку.
  Main-проекцию вычисляет delta, запись выполняют Operations/FileStorage.

Грамматики и решения — в [engine2g](../../engine2g/NEXT.md).

## Грамматика LL(1)

Единая [BNF](grammar/lightspec.bnf) проверяется для стартов Document и Schema.
Для обоих построены однозначные таблицы FIRST/FOLLOW/SELECT без конфликтов.
Лексический контракт и [полный отчёт](grammar/ll1-report.json) описаны
в [grammar/README](grammar/README.md). Ручной Parser сопоставляется
с независимым табличным распознавателем.

Модуль syntax не импортирует json. Общий strings.py непосредственно читает
и записывает строковые литералы с согласованным JSON-экранированием,
включая Unicode и суррогатные пары. json используется только в тестах как
независимый эталон и в утилите сохранения машинного отчёта LL(1).

## Проверка

```sh
python3 -m unittest discover -s skills/engine3/tests -v
python3 -m unittest discover -s skills/filetx/tests -v
python3 -m skills.engine3.tests.check_grammar
```

Проверяются согласованные прототипы spec/plan/testrun/contract, отдельные
документы и delta без предков, обратная сборка, исходные позиции Registry,
строки и ссылки с экранированием, аннотации, кодовые блоки и граница
свойств/тела. Семантически неверные, но грамматически корректные значения
сохраняются в AST и отдельно отклоняются валидатором. Всего 178 тестов engine3,
включая совместную компиляцию четырёх прототипов с тестовой схемой
requirements, ошибочные схемы/документы и создание с обратным разбором.
Проверяются также граф четырёх прототипов, версии/коллизии/удалённые ID,
разделение состояний, навигация вне кода, собственное содержимое,
ранжирование поиска и продолжение контекста с ограничениями объёма.
Delta/история: матрица, порядок, forward Parent, группировки без ID, актуальные
поддеревья MOVE, каскад и спасение потомков, удаляемые цели Task, CRLF/позиции,
Based-on/Previous, quick, параллельные ветви и расхождения main с архивом.

## Профили правил

Registry описывает структуру, enum и ref; профиль задаёт дополнительные
условия прямых переходов. CLI загружает [sdd.md](../profiles/sdd.md) по умолчанию.
Другой Markdown/JSON-файл выбирается глобальным `--profile <path>`.
Для учебного набора из трёх форматов есть [minimal.md](../profiles/minimal.md).

В профиле только `version: 1` и `guards`. Guard содержит `before`, необязательный
`when` и одну или несколько операций:

- `count`: `format.Label` → численность частей, включая части без ID.
- `equals`: `format.Label.Property` → литерал enum/text из Registry для каждого владельца.
- `coverage`: ref-свойство `format.Label.Property` → число различных исходных частей на каждую цель.

Count и coverage принимают одну строковую форму: `"0"`, `"1"`, `"0..1"`,
`"2..5"`, `"1..*"`. When сравнивает типизированные свойства однозначного владельца.
Все применимые проверки соединены через И. Неизвестные селекторы, значения,
поля, события, численности, повторные JSON-ключи отвергаются до исполнения.
При отсутствии свойства equals нарушается; пустой набор владельцев/целей
проходит. Нужные материалы обязаны присутствовать; пустой plan не заменяет отсутствующий.

Компиляция — `ProfileLoader(catalog).parse(Source(...))` либо
`ProfileCompiler(catalog).compile(data)`. Исполнение — `ProfileEvaluator` над
`RuleContext`; прямые вызовы StateMachine/Operations принимают скомпилированный
`profile`, скомпилированный по тому же каталогу. Без него библиотека применяет только встроенные проверки движка,
без дополнительных guards. CLI всегда явно загружает выбранный профиль.

Единый контекст правил включает текущие материалы и узлы с отметками применения delta.
Части без ID принадлежат своему независимому владельцу; неизменённые ID потомков
не считаются изменениями родителя. Неизменённые знания main доступны для ссылок,
но не становятся обязательными целями coverage. Удалённые объекты и их собственные
части участвуют в том же контексте. Coverage считает прямые связи, не наследует
связь от удаляемого родителя и не считает ref-атомы вместо исходных частей.

Встроенные типы `engine.change`, `engine.stage`, `engine.route` берутся из
`core/models/common/builtins.py`; пространство engine зарезервировано.
В корне spec требуется ровно одно обязательное, безусловное свойство каждого
из engine.stage и engine.route. Процесс и Authoring находят их по типу,
поэтому Status/Route можно переименовать. Проверка контракта производится
перед процессом/созданием spec; компилятор произвольных схем не требует spec.
Обычные enum задач/результатов остаются данными Registry.

Рабочее состояние хранит один индекс `WorkspaceView.objects: ID → ObjectNode`.
`roots` и `ObjectNode.children` образуют дерево из тех же экземпляров узлов.
Узел содержит ссылку на AST, схему, родителя, размещение, Source и отметку
`change: None | ADDED | MODIFIED | MOVE | REMOVED`. Removed вычисляется из change;
`view.live`/`view.removed` — производные выборки, а не отдельные хранилища.
Исходное состояние остаётся неизменным; новый снимок содержит свои рабочие узлы.

Delta сначала применяет добавления, изменения и переносы, затем помечает каскад
REMOVED по получившимся родителям. Перенесённый наружу потомок сохраняется.
Удалённый узел сохраняет тип, содержимое и исходное размещение; ID остаётся
в индексе. Части без ID следуют своему адресуемому владельцу.

Ссылки материалов разрешаются по этому индексу, включая помеченные цели,
с обычной проверкой ref-типа. Контекст операции `current={format: root_id}`
связывает текущие материалы по объявлениям ref; Source/Previous/Based-on
сохраняют протокол происхождения. Аннотация scope из Registry удалена.

`view.documents` содержит файловую проекцию живого дерева, проверенную Registry.
Узлы REMOVED исключаются из неё при проецировании. Ссылка живого объекта знаний
на REMOVED отвергается; ссылка задачи плана может описывать удаление.
Процесс, Authoring и загрузка активной фичи передают рабочее состояние
в WorkspaceBuilder через previous; новые отметки применения передаются через
changes. Повторная сборка сохраняет узлы и их отметки в одном индексе.
Глобальный `Workspace.ids` отдельно учитывает идентичность/занятые ID разных
состояний и истории; он не выбирает версию объекта текущей фичи.

## Подготовка переходов

```python
from skills.engine3 import StateMachine
from skills.engine3.core.models.process import Event, StageEvidence, TransitionRequest

# main_docs — документы знаний; completed — FeatureHistory архива.
# base — точный BaseSnapshot из Base-commit, подготовленный агентом.
evidence = StageEvidence(main=tuple(main_docs), completed=tuple(completed),
                         delta=tuple(delta_docs), base=base, plan=plan)
from skills.engine3.adapters.inputs import load_profile
profile = load_profile("skills/profiles/sdd.md", validator)
result = StateMachine(validator, profile).prepare(
    spec, TransitionRequest(Event.APPROVE_PLAN, confirmed=True), evidence=evidence)
if result.ok:
    prepared = result.transition  # новое дерево spec, view, batch и действие
```

Full/quick используют одну таблицу. Перед PLAN_APPROVED проверяются plan,
его Spec, ссылки и покрытия полного SDD. Перед IMPLEMENTED/CLOSED нужны
все Task done и ровно одна passed Check на каждую; ручная проверка допустима.
CLOSE повторяет проверку базы и предполагаемого main с будущим архивом.
Материалы требуются таблицей события и селекторами его guards. Возвраты
допускают конфликтную delta; решение о возврате и причина принадлежат агенту. EXPAND переводит
активную quick в full/DRAFT. Подтверждение относится к одному переходу.

prepare ничего не записывает. Действие close/reopen должно выполняться
слоем операций вместе с архивированием/возвратом материалов через журнал;
подготовленный Status сам по себе не означает завершение операции.
Контракты, ограничения покрытия и продолжение — в
[машине состояний](../../engine2g/20-state-machine.md).


## Файловые операции

```python
from skills.engine3.adapters import FileStorage
from skills.engine3.operations import Operations

operations = Operations(validator, FileStorage(workspace_root), profile=profile)
result = operations.execute(
    operation_id, "login-timeout", TransitionRequest(Event.CLOSE, confirmed=True),
    base=base)  # точную BaseSnapshot по Base-commit подготавливает агент

# Явное восстановление незавершённой записи:
# result = operations.recover()               # продолжить сохранённое направление
# result = operations.recover(rollback=True)  # восстановить прежние файлы
```

Для нового запроса нужен новый operation_id (например UUID). Повтор того же
ключа/запроса проверяет квитанцию и конечные файлы и возвращает replayed.
Незавершённый журнал блокирует обычные записи и загрузку; сторонние правки
останавливают восстановление, их версии не затираются. Копии и квитанции
хранятся в .lightspec; хешей нет. Поддерживаются создание, замена и удаление
файлов с сохранением режимов доступа. Блокировка — неблокирующий flock.

Реализация и файловые модели находятся в [filetx](../filetx/README.md).
Engine3 вызывает библиотеку напрямую. Для восстановления без загрузки
движка и Registry можно использовать самостоятельный CLI:

```sh
python3 skills/filetx --root /project --journal-dir .lightspec recover --complete
```

prepare(...) позволяет отдельно просмотреть PreparedOperation до commit(...).
Закрытие сохраняет main, все материалы архива и CLOSED одним набором.
Повторное открытие принимает полное reopen_main с FileImage подготовленного
main без F, проверяет его по остальному архиву и возвращает материалы F
в активные. Delta F при этом может оставаться конфликтной.

load() загружает проверенный main, load(slug, base=...) — также отдельный
view активной фичи по её ID; результат передаётся WorkspaceQueries.
По умолчанию используется specs/main, specs/new/<slug>, specs/archive/<slug>,
а сырые записи находятся в delta/<logical-path>. Размещение задаёт WorkspaceLayout.

20 тестов операций покрывают полный маршрут, quick без delta, повторное
открытие, восстановление через адаптер и подписи без переписывания старого
архива. Проверки самой файловой записи перенесены в `filetx/tests`.
Контракты и ограничения — в [операциях и записи](../../engine2g/21-operations-and-storage.md).


## CLI и создание материалов

```sh
python3 skills/engine3 --help
python3 -m skills.engine3 schema
```

После установки engine3, filetx, formats и profiles рядом работает `python3 <skills>/engine3`.
CLI вызывает Authoring/Operations, а не назначает состояния самостоятельно.
Authoring.create_feature заполняет ID и метаданные spec, create_material —
Spec/Plan, delta — записи по матрице с Source/Previous/Parent. Документы
создаются из PartInput, изменение delta — атомарный список ChangeInput.
Операции записи проходят через прежний журнал. Схемы читаются из рабочих
formats/*.md, содержащих lightspec Registry, а не из отдельной копии таблиц.

Operations.check возвращает ready без записи согласования и без commit-набора.
Для реального перехода по-прежнему нужны условия и подтверждение текущих
материалов. Authoring.refresh явно проверяет старую/новую базу; пересечение
версии, размещения или каскада требует reviewed и DRAFT. До успешной проверки
прежние метаданные не меняются. Экспорт Git-состояния читается без записи.

Запросы CLI возвращают компактные JSON-представления, search — next_offset,
context — курсор и required_characters. Курсор продолжает обход текущего
чтения и отклоняется при изменении его состава; исторический снимок не хранится.
Graph — JSON выбранного view. --dry-run показывает полные файловые изменения,
recover не зависит от доступности актуального Registry.

17 сквозных тестов проверяют полный цикл, quick, все четыре действия delta,
вложенные версии, каскад, реестр/примеры, refresh, бюджеты контекста, повтор
закрытия, переносимую установку и восстановление. Уникальность документа
истории теперь определяется (feature, logical path), а не одним путём.
Руководство и входные JSON-структуры — в [CLI.md](CLI.md).
