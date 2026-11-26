# engine3

Общие модели, syntax, схемы, проверка/создание документов, Workspace,
индексы ID, ссылки, запросы графа, delta и машина состояний
с проверками стадий, операции и файловая запись через независимый [filetx](../filetx/README.md). Только стандартная библиотека
Python 3.10+; файловый адаптер поддерживает POSIX и Windows с разными
гарантиями блокировки и сохранности, описанными в filetx. Все семь этапов реализованы.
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
выполняет AuthoringOperations. Сама фабрика не записывает файлы; compose_object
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
delta могут передаваться как deltas=[DeltaInput(feature_id, document)].
Из них извлекаются адресованные ID и независимые создания ADDED; операции
не исполняются и исторические версии не восстанавливаются. Проверка
Previous выполняется при применении к текущему main. Архивные материалы
не становятся действующими объектами знаний.

Уникальность проверяется внутри каждого view. Два независимых ADDED одного
ID — коллизия; MODIFIED/MOVE/REMOVED не считаются новыми созданиями. Даже
после удаления ID остаётся занятым. Source и Previous разрешаются на
метаданные spec; совпадение Source не доказывает равенство ревизий текста.

Запросы get/search/relations/context читают выбранный view. Части без ID
сохраняют привязку к схеме и ближайшему адресуемому владельцу. Контекст
поддерживает продолжение с бюджетами числа объектов и размера текста.

## Применение delta

`DeltaCompiler().compile(feature_id, delta_documents)` проверяет встроенную
матрицу Change/Parent/Previous/Source. Отдельного type=delta или Registry
дельты нет; обычное содержание проверяется по Registry изменяемого объекта.
Самостоятельная запись требует identifiable. В каталоге SDD с материалами
spec/plan/testrun адресуемые знания автоматически получают Source: ref(spec)
с count=1; в Registry оно не объявляется. Материалы процесса исключены.
Некорректные Source и конфликтующие декларации служебных полей
диагностируются до записи. Части без ID входят в собственное содержание.

Команда создания delta отсекает пустые MODIFIED до записи: хеш собственного
содержания сравнивается с main, родитель и путь проверяются отдельно.
Служебные поля, производные подписи ref/doc и самостоятельные потомки в хеш
не входят; сам хеш не сохраняется. При совпадении Source не меняется.
Смешанный пакет сохраняет реальные операции; полностью пустой результат
успешно фиксируется журналом без файлов delta. Проверки всего результата
сохраняются. Это фильтр создания записей, существующие raw delta не меняются.

```python
from skills.engine3 import DeltaApplier

applied = DeltaApplier(validator).apply(workspace, feature_id, delta_documents)
if applied.ok:
    result_view = applied.workspace.views[feature_id]
```

Применение получает текущий Workspace, проверяет наличие объектов,
Previous == текущий Source, занятость ID, родителей, типы, пути и циклы.
Затем выполняет изменения/переносы и помечает каскад REMOVED. Перенесённый
наружу потомок сохраняется. Все узлы остаются в рабочем дереве и индексе;
файловая проекция содержит живые узлы с Source без Change/Parent/Previous.
Материалы могут ссылаться на REMOVED; живые знания не могут.

Без исходного снимка не проверяется прежнее содержимое и поддерево. Правка
текста с сохранённым Source или изменение потомка при прежнем Source родителя
сами по себе не обнаруживаются через Previous. Пересечения оценивает агент
по Git и результату применения. Получение main целевой ветки — следующий
этап рефакторинга; текущие операции читают main предоставленного workspace.

Старая реализация с обязательной базой и воспроизведением архива сохранена
в [archive/engine3-base-commit](../../archive/engine3-base-commit/README.md).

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
   [версии и сборка](core/delta/state.py):
   матрица операций, независимые ID, текущий main и живые проекции.

## Модели и запись

Модели разделены на слои; `core.models` не импортирует их все сразу.
Используйте конкретные подпакеты:

| Подпакет | Данные |
|---|---|
| `core.models.common` | Исходный текст, позиции и диагностика |
| `core.models.syntax` | Значения, AST и результат разбора |
| `core.models.formats` | Схемы, проверка и создание документов |
| `core.models.workspace` | Входы, состояния, индексы и результаты запросов |
| `core.models.delta` | Изменения, рабочие версии и результат применения |
| `core.models.process` | Стадии, события, свидетельства и переходы |

В `operations/models` находятся `layout`, `requests`, `results`, `errors`. Файловые
модели и StoragePort принадлежат соседнему пакету [filetx](../filetx/README.md);
`operations/ports.py` подключает этот контракт. Адаптер FileStorage выбирает
прежний журнал `.lightspec`. Файловый протокол и формат журнала сохраняются.

Пакет `operations` выполняет прикладные сценарии. Его классы имеют общую
форму имён: `WorkspaceOperations` отвечает за загрузку и переходы,
`AuthoringOperations` — за создание материалов и подготовку delta.
Они получают зависимости явно и не используют друг друга как контейнер.
`adapters/assembly.py:assemble_workspace` собирает общие зависимости
и возвращает пару `(operations, authoring)`. Аргумент `operation_id`
остаётся обязательным ключом каждой команды записи; повторы проверяются
по сохранённому статусу, как и раньше.

`WorkspaceFiles` владеет размещением, портом хранилища и выбранным T.
Он открывает `WorkspaceSnapshotReader` с отдельным кэшем разбора одного снимка.
`open_current()` явно читает рабочий main без подстановки T.
Функция `render_document` синхронизирует подписи, сериализует AST и выбирает
режим файла; её можно заменить через `render=`. Отдельных классов и протоколов
для этой функции нет. Проверка имени компонента находится в `paths.py`,
преобразование ошибок в `OperationResult` — в `models/results.py`.
`OperationError` описывает ошибки входа/состояния приложения, а
`OperationDiagnosticsError` переносит диагностики ядра; они не являются
ошибками файлового хранилища. `StorageError` остаётся ошибкой внешнего filetx.

`FeatureWorkspaceComposer` организует сборку T + delta + материалов фичи.
Он вызывает существующие `WorkspaceBuilder` и `DeltaApplier`: первый проверяет
полный набор документов и строит индексы, второй применяет изменения.
Один composer используется загрузкой, созданием материалов и проверкой стадии.

`ProcessStateMachine` использует `ProcessStageChecker`, возвращающий единый
`ProcessStageCheckResult`: view, batch, rule_context и diagnostics.
`ProcessConfiguration` содержит неизменяемые имена управляющих свойств и
диагностики каталога; та же конфигурация передаётся в AuthoringOperations.
Для одной проверки создаётся отдельный `_ProcessStageCheck`, поэтому сервис
можно переиспользовать после ошибки. `DeltaApplySession` хранит промежуточные
версии одного применения delta с отдельными этапами проверки записей,
родителей, путей, каскада удаления и размещения.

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
  Main-проекцию вычисляет delta, запись выполняют WorkspaceOperations/FileStorage.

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
python3 -m unittest discover -s skills/engine3/tests/engine -v
python3 -m unittest discover -s skills/engine3/tests/sdd -v
python3 -m unittest discover -s skills/filetx/tests -v
python3 -m skills.engine3.tests.check_grammar
```

В engine3 две группы тестов. `tests/engine` проверяет механизмы движка
на самостоятельных схемах и профиле из `tests/support.py`, без чтения
форматов SDD, примеров или архивов. `tests/sdd` проверяет интеграцию
с актуальными `skills/formats/` и `skills/profiles/default.md`.
Обе группы вместе запускаются через `python3 -m unittest discover -s skills/engine3/tests`.
Тесты `filetx` проверяют отдельную библиотеку файловых транзакций.

Типы рабочего кода engine3 проверяются отдельно в строгом режиме:

```sh
python3 -m mypy --config-file skills/engine3/mypy.ini
```

Команда запускается из корня репозитория и требует установленного `mypy`.
Он нужен только для разработки; движок по-прежнему работает на стандартной
библиотеке. На входе JSON используется `object` до проверки формы, затем
данные передаются через `PartInput` и конкретные варианты `DeltaChangeInput`.
Аннотации коллекций указывают типы элементов; ошибки результата проверяются
до обращения к его AST или Workspace. Внешний filetx здесь используется
через публичные типы и проверяется отдельно.

Строки протокола объявлены в `core/models/common/builtins.py`: действия delta
в `ChangeKind`, стадии и маршруты в `Stage`/`Route`, имена служебных свойств
в `*_PROPERTY`. Там же заданы наборы полей операции и всех служебных полей.
Они используются при проверке схем, подготовке delta, применении и выводе main.
Строковые перечисления выводят внешнее значение и при подстановке в Markdown
на Python 3.10. Архитектурный тест запрещает копии этих строк в рабочем коде.

Проверяются синтаксис/Registry, обратная сборка и исходные позиции,
контракты SDD/Source, единый индекс, ID/ссылки, все операции delta,
профили, full/quick, подготовка/повтор/восстановление файловых операций,
CLI и установка вне репозитория.
Интеграционные Git-тесты создают временные репозитории и не используют
рабочий Git-каталог проекта. Для них нужен локальный Git; сам движок его
не вызывает. Отдельный прогон:

```sh
python3 -m skills.engine3.tests.sdd.test_git_merges
```

## Профили правил

Registry описывает структуру, enum и ref; профиль задаёт дополнительные
условия прямых переходов. CLI загружает [default.md](../profiles/default.md) по умолчанию.
Другой Markdown/JSON-файл выбирается глобальным `--profile <path>`.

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
`RuleContext`; прямые вызовы ProcessStateMachine/WorkspaceOperations принимают скомпилированный
`profile`, скомпилированный по тому же каталогу. Сборка движка загружает
стандартный профиль, если другой не задан явно. CLI загружает профиль для
каждой команды; условия перед событиями выполняются при transition.
Низкоуровневая машина состояний допускает явный пустой профиль для универсальных каталогов.

Единый контекст правил включает текущие материалы и узлы с отметками применения delta.
Части без ID принадлежат своему независимому владельцу; неизменённые ID потомков
не считаются изменениями родителя. Неизменённые знания main доступны для ссылок,
но не становятся обязательными целями coverage. Удалённые объекты и их собственные
части участвуют в том же контексте. Coverage считает прямые связи, не наследует
связь от удаляемого родителя и не считает ref-атомы вместо исходных частей.

Встроенные типы `engine.change`, `engine.stage`, `engine.route` берутся из
`core/models/common/builtins.py`; пространство engine зарезервировано.
В корне spec требуется ровно одно обязательное, безусловное свойство каждого
из engine.stage и engine.route. Процесс и AuthoringOperations находят их по типу,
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
связывает текущие материалы по объявлениям ref; Source/Previous
сохраняют протокол происхождения. Аннотация scope из Registry удалена.

`view.documents` содержит файловую проекцию живого дерева, проверенную Registry.
Узлы REMOVED исключаются из неё при проецировании. Ссылка живого объекта знаний
на REMOVED отвергается; ссылка задачи плана может описывать удаление.
Процесс, AuthoringOperations и загрузка активной фичи передают рабочее состояние
в WorkspaceBuilder через previous; новые отметки применения передаются через
changes. Повторная сборка сохраняет узлы и их отметки в одном индексе.
Глобальный `Workspace.ids` отдельно учитывает идентичность/занятые ID разных
состояний и истории; он не выбирает версию объекта текущей фичи.

## Подготовка переходов

```python
from skills.engine3 import ProcessStateMachine
from skills.engine3.core.models.process import Event, StageEvidence, TransitionRequest

# main_docs — текущие знания; completed — spec завершённых фич.
# declarations — объявления занятых ID из материалов.
evidence = StageEvidence(main=tuple(main_docs), completed=tuple(completed),
                         delta=tuple(delta_docs), declarations=tuple(declarations), plan=plan)
from skills.engine3.adapters.inputs import load_profile
profile = load_profile("skills/profiles/default.md", validator)
result = ProcessStateMachine(validator, profile).prepare(
    spec, TransitionRequest(Event.APPROVE_PLAN, confirmed=True), evidence=evidence)
if result.ok:
    prepared = result.transition  # новое дерево spec, view, batch и действие
```

Full/quick используют одну таблицу. Перед PLAN_APPROVED проверяются plan,
общая папка со spec, ссылки и покрытия в обоих маршрутах. Перед IMPLEMENTED/CLOSED нужны
все Task done и ровно одна passed Check на каждую; ручная проверка допустима.
CLOSE повторяет проверки текущего результата и профиля.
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
from skills.engine3.adapters.assembly import assemble_workspace

operations, authoring = assemble_workspace(validator, FileStorage(workspace_root), profile=profile,
                        target_main=target_files)  # {relative_path: FileImage}, T до включения фичи
result = operations.execute(
    operation_id, "login-timeout", TransitionRequest(Event.CLOSE, confirmed=True))

# Явное восстановление незавершённой записи:
# result = operations.recover()               # продолжить сохранённое направление
# result = operations.recover(rollback=True)  # восстановить прежние файлы
```

CLI сам выдаёт operation_id для новой команды. В Python API ключ передаёт
вызывающий код. Повтор ключа
проверяет только сохранённый статус и возвращает replayed; запрос и текущее
содержимое файлов не сравниваются, повторной записи нет.
Незавершённый журнал блокирует обычные записи и загрузку; сторонние правки
останавливают восстановление, их версии не затираются. Копии и квитанции
хранятся в .lightspec. Квитанция `receipts/<id>.json` содержит только status.
Описание запроса и отпечатки внешних входов в intent остаются в активном
журнале. CLI сохраняет явно переданный T после успешного delta
в локальной области фичи `.lightspec/context/targets/`. Снимок используется
дальнейшими командами фичи и очищается при close. Если свежий снимок не сохранён,
актуальный target_main передаётся в каждый проверяющий переход, включая complete и close.
Поддерживаются создание, замена и удаление
файлов. На POSIX режимы доступа сохраняются точно, блокировка — неблокирующий
flock. На Windows блокировки нет, требуется последовательное выполнение;
из прав учитывается только read-only, синхронизация каталогов пропускается.

Реализация и файловые модели находятся в [filetx](../filetx/README.md).
Engine3 вызывает библиотеку напрямую. Для восстановления без загрузки
движка и Registry можно использовать самостоятельный CLI:

```sh
python3 skills/filetx --root /project --journal-dir .lightspec recover --complete
```

prepare(...) позволяет отдельно просмотреть PreparedOperation до commit(...).
Main хранит принятые знания: только подтверждённый close записывает результат
apply(T, delta), архив и CLOSED одним набором. До закрытия результат доступен
через load(slug) без записи. Вход T — переданный target_main, локальный снимок
фичи или рабочий main до включения фичи. Переданный словарь копируется.
Режимы файлов и файлы вне Markdown берутся из T. При явном T рабочий main —
только прежние байты для filetx; конфликтные маркеры не мешают закрытию.
Повторное открытие возвращает материалы F в активные и меняет стадию,
сохраняя рабочий main; delta F при этом может оставаться конфликтной.

Без переданного target_main и локального снимка операции используют текущий
main как вход до включения F. Для пересмотра delta агент снимает выполненные
по смыслу записи через DROP и согласует оставшиеся с T.

load() загружает проверенный main, load(slug) — также отдельный
view активной фичи по её ID, вычисленный из выбранного T и delta;
результат передаётся WorkspaceQueries. Чтение и просмотр состояния не записывают main.
validate_workspace() проверяет фактически записанный main и активные/архивные
spec для разрешения Source, без применения delta и без plan/testrun. Настроенный
target_main в этом режиме не используется. CLI: `validate --workspace` без slug
и --target-main-root; профиль загружается общей конфигурацией движка. Проверки материалов и guards
перехода выполняются самим transition.

Запись полностью сериализует файл из итогового дерева, сохраняя порядок дерева,
политику BOM/окончания файла и файловые режимы. Подписи ref в свойствах и doc
в телах синхронизируются общим `core/workspace/labels.py`. Они производны
от заголовка цели и не влияют на Source или хеш собственного содержания.
Для doc используется тот же распознаватель, что проверяет навигацию: код,
экранированные примеры, изображения и внешние ссылки не переписываются.
Сохранение отдельных исходных фрагментов и минимальный diff отложены.
По умолчанию используется specs/main, specs/new/<slug>, specs/archive/<slug>,
а сырые записи находятся в delta/<logical-path>. Размещение задаёт WorkspaceLayout.

Тесты операций покрывают полный маршрут, quick без delta, повторное
открытие, apply(T, D), повторный close, конфликтные рабочие файлы, независимые
изменения T, повторы и восстановление через адаптер. Проверки самой файловой
записи находятся в `filetx/tests`.
Контракты и ограничения — в [операциях и записи](../../engine2g/21-operations-and-storage.md).


## CLI и создание материалов

```sh
python3 skills/engine3 --help
python3 -m skills.engine3 schema
```

После установки engine3, filetx, formats и profiles рядом работает `python3 <skills>/engine3`.
CLI вызывает AuthoringOperations/WorkspaceOperations, а не назначает состояния самостоятельно.
AuthoringOperations.create_feature заполняет ID и метаданные spec, create_material
создаёт plan/testrun в папке фичи, delta — записи по матрице с Source/Previous/Parent. Документы
создаются из PartInput, изменение delta — атомарный список DeltaChangeInput.
В Python это объединение четырёх dataclass: `AddDeltaInput`, `ModifyDeltaInput`,
`MoveDeltaInput`, `RemoveDeltaInput`. У каждого варианта обязательны свои поля:
например, у MODIFIED нужны identifier и data, а MOVE не принимает data.
Адаптер сохраняет прежнюю JSON-форму change/path/format/label/data/id/parent
и преобразует её в типизированные входы. `DeltaInputPreparer.prepare`
использует короткий `match` по их типам; ABC, Visitor и accept не нужны.
Операции записи проходят через прежний журнал. Схемы читаются из рабочих
formats/*.md, содержащих lightspec Registry, а не из отдельной копии таблиц.

WorkspaceOperations.execute проверяет переход и материалы, затем записывает
результат. При ошибке проверки запись не выполняется. Предпросмотр доступен через
prepare и требует подтверждения для согласуемых переходов.
Previous фиксируется по текущему Source при создании записи;
конфликт не исправляется автоматической заменой ссылки.

Запросы CLI возвращают компактные JSON-представления, search — next_offset,
context — курсор и required_characters. Курсор продолжает обход текущего
чтения и отклоняется при изменении его состава; исторический снимок не хранится.
Graph — JSON выбранного view. --dry-run показывает полные файловые изменения,
recover не зависит от доступности актуального Registry.

Обработчики разделены по `adapters/commands`: formats, authoring, process,
queries, recovery. `adapters/cli.py` собирает группы, загружает зависимости
одного запуска и обрабатывает ошибки; `adapters/output.py` формирует JSON.
Формирование JSON не изменяет OperationResult и предыдущие ответы.
Те же пять групп показаны в --help без изменения плоских имён команд.
Тесты CLI проверяют полный цикл, quick, все четыре действия delta, реестр,
query-контекст, повторы, установленный пакет, восстановление и справку.
Руководство и входные JSON-структуры — в [CLI.md](CLI.md).

Архитектурные проверки в `tests/test_architecture.py` контролируют engine3,
включая его тесты. Граф учитывает локальные импорты и TYPE_CHECKING.
Ядро не зависит от operations/adapters, operations не зависит от adapters.
Запрещены циклы и обращения к чужим приватным членам, включая getattr
и сохранение метода в переменную. Внутренние self/cls и унаследованные hooks
через super допускаются. Внешний filetx остаётся отдельной зависимостью.
