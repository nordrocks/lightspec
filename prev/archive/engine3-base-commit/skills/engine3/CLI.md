# CLI engine3

Python 3.10+, стандартная библиотека. Файловая реализация использует POSIX
flock/fsync. Установленный пакет запускается вне репозитория:

```sh
python3 <skills-dir>/engine3 --root <project-root> <command>
```

Из репозитория также работает `python3 -m skills.engine3`. `--root` по
умолчанию — текущая директория; автоматического вызова Git нет. Registry
загружаются из соседней `formats/`, либо из глобального `--formats <dir>`.
Профиль по умолчанию — соседний `profiles/sdd.md`; глобальный
`--profile <Markdown-or-JSON>` выбирает другой, например `profiles/minimal.md`.
`schema` и `validate` проверяют Registry/документ без процессных guards.
Глобальные параметры идут перед командой. `--help` есть у каждой команды.

Результат — JSON с `ok`, `data`, `diagnostics`, у операций также `status`
и `operation_id`. Код завершения: 0 — успех, 1 — ошибка. Диагностики содержат
code, message и исходные path/line/column при наличии. `get --text` возвращает
Markdown вместо JSON. Синтаксис документа — [syntax.md](../syntax.md),
правила процесса — [rules.md](../rules.md).

Файловый контракт и реализация принадлежат соседнему пакету
[filetx](../filetx/README.md). При установке engine3 рядом нужны `filetx/`
`formats/` и `profiles/`. Восстановление существующего журнала доступно отдельно:

```sh
python3 <skills>/filetx --root <project> --journal-dir .lightspec recover --complete
```

## Точная база

Для новых фич, delta и прямых переходов агент подготавливает отдельный
экспорт Git-дерева с `specs/main` и `specs/archive` и передаёт:

```text
--base-root <export-root> --base-commit <full-sha>
```

Движок читает экспорт без lock/journal и без создания файлов в нём. SHA —
40 или 64 строчных шестнадцатеричных символа. Соответствие экспорта коммиту
обеспечивает агент. Для первой фичи пустые main/archive допустимы. Base-commit
spec хранит исходный коммит, а не коммит с результатом закрытия самой фичи.

`new` требует, чтобы экспорт соответствовал проверенному актуальному
контексту. `Based-on` заполняется вершинами завершённого архива. Обычные
проверки/переходы не переписывают устаревшие Previous и Base-commit.

## Формат входного JSON

`--input <file.json>` читает файл, `--input -` — stdin. PartInput:

```json
{
  "label": "Header",
  "title": "Уточнение входа",
  "children": [
    {"label": "Context", "body": "Для входа требуется второй фактор."},
    {"label": "Scope", "body": "Изменить открытие новой сессии."}
  ]
}
```

Поля: label, необязательный title, body, properties и children. Фиксированный
заголовок берётся из схемы; свободный title задаёт автор. Обязательное
содержание передаётся сразу, пустые заготовки не создаются.

| Значение properties | Тип в документе |
|---|---|
| `"Описание результата"` | STRING/text |
| `{"symbol": "pending"}` | SYMBOL/enum |
| `{"ref": "0000000000000001", "label": "Цель"}` | ref; label можно опустить |
| `[{"ref": "0000000000000001"}, {"ref": "0000000000000002"}]` | последовательность |

Пустые списки не принимаются. Символ enum нельзя передать обычной строкой:
это будет текстовое значение и проверка типа его отвергнет. Числа, вложенные
списки и неописанные поля JSON не принимаются. ID выдаются фабрикой;
входной PartInput не задаёт id-аннотацию.

## Создание

```text
new <slug> --route full|quick --input spec.json
    --base-root <export> --base-commit <sha> --operation-id <id>

create <slug> plan|testrun --input material.json
    [--base-root <export> --base-commit <sha>] --operation-id <id>
```

`new` заполняет Route, DRAFT, Based-on, Base-commit и ID Header spec.
У plan автоматически заполняется Spec, у testrun — Plan. Эти поля не
передаются автором. При наличии delta для create нужна точная база.
Создание не перезаписывает существующий материал: при его правке сохраняй
ID и сначала сними нужное согласование через transition.

Пример plan: ID в Implements замени на реальный ID из результата delta.

```json
{
  "label": "Header",
  "title": "План входа",
  "children": [
    {"label": "TechnicalSolution", "body": "Добавить проверку в обработчик входа."},
    {"label": "Tasks", "children": [
      {"label": "Task", "title": "Проверка второго фактора",
       "properties": {
         "Status": {"symbol": "pending"},
         "Implements": {"ref": "0000000000000001"},
         "Expected": "Сессия открывается после подтверждения.",
         "Review": "Проверить успешный вход и отказ."
       },
       "body": "Изменить обработчик и проверить оба сценария."}
    ]}
  ]
}
```

Техническая Task может не иметь Implements. Её необходимость объясняется
в теле. Check в testrun задаётся children с label=Check, ссылкой Task,
Result как symbol(passed/failed), Ran как текстом даты/времени и фактическим
результатом в body. Check не получает ID. Один актуальный Check на Task.

`id --count N` выдаёт свободные в загруженных материалах ID, но не резервирует
их. Это используется для новой адресуемой части при ручном редактировании
существующего документа. Существующие ID не заменяются свежими.

## Подготовка delta

```text
delta <slug> --input changes.json --base-root <export>
      --base-commit <sha> --operation-id <id>
```

Вход — список изменений. Пакет проверяется целиком и записывается через
журнал только после успешной материализации предполагаемого результата.
Для содержательной правки delta фича находится в DRAFT.

```json
[
  {"change": "ADDED", "path": "_contracts/api.md", "format": "contract",
   "data": {"label": "Header", "title": "API", "body": "Внешний интерфейс.",
    "children": [
      {"label": "Element", "title": "login", "body": "Открывает сессию.",
       "properties": {"Type": {"symbol": "operation"}}}
    ]}}
]
```

ADDED документа может содержать его новые адресуемые части: движок выдаст
им ID и самостоятельные записи ADDED с Parent. Для ADDED части существующего
документа передаются format, label/data.label и parent (ID родителя).
Служебные поля Change/Source/Previous/Parent не передаются в data.properties.

MODIFIED требует id и полную собственную data. Независимые вложенные ID
не копируются; их неизменённые версии сохраняются. Format/роль существующего
объекта не меняются. MOVE/REMOVED требуют id и не принимают data. Parent
по умолчанию сохраняется из базы; для переноса части передай новый parent.
У Header Parent запрещён. Path — логический .md-путь результата; при
REMOVED используется исходный путь. Previous заполняется из точной базы,
Source новой версии — текущая фича.

```json
[
  {"change": "MOVE", "id": "0000000000000001", "path": "_contracts/new-api.md"},
  {"change": "REMOVED", "id": "0000000000000002", "path": "old.md"}
]
```

Соблюдай реальные ID, размещение и допустимость итоговой схемы; примеры
поясняют транспорт, а не ссылаются на объекты любого проекта. Команда
добавляет записи в delta; для правки уже подготовленной собственной версии
редактируй её содержание с сохранением ID и исходных метаданных.

## Проверка и переход

```text
schema [format]
validate <file.md> [--delta-feature <spec-id>]
check <slug> --event approve-spec|approve-plan|complete|close ...
transition <slug> <event> --operation-id <id> [--confirmed] [--dry-run] ...
```

schema возвращает скомпилированное дерево, типы, enum, count/body/when.
validate проверяет форму документа или матрицу raw delta, а не весь проект.
check проверяет готовность перехода, не сохраняет согласование и не выдаёт
набор для commit. `approval_recorded` в ответе — false.

transition использует центральную машину состояний. Для approve-spec,
approve-plan и close агент передаёт --confirmed только после подтверждения
текущих материалов человеком. complete не требует человеческого апрува.
--dry-run печатает все прежние/новые файлы и не записывает их.

Возвраты: revise-spec, revise-plan, revise-implementation; quick → full:
expand. Возвраты не требуют совместимой delta или готового testrun.
Решение о возврате из CLOSED принимает агент; ему нужен подготовленный main:

```text
transition <slug> revise-spec --operation-id <id>
  --reopen-main-root <export>
```

Экспорт содержит полное specs/main без собственного применения F.
Движок проверит его по оставшемуся архиву; Git и выбор подготовленного
состояния принадлежат агенту. Для предварительного просмотра используй
--dry-run с теми же аргументами. Детали стадий — в rules.md.

## Актуализация базы

```text
refresh <slug> --operation-id <id>
  --base-root <old-export> --base-commit <old-sha>
  --new-base-root <new-export> --new-base-commit <new-sha> [--reviewed]
```

Новая база должна соответствовать проверенному текущему main/архиву.
При независимом обновлении контекста сохраняется действующее согласование.
Если старая delta конфликтует с новой версией/размещением/каскадом, сначала
пересмотри её в DRAFT. --reviewed явно сообщает о выполненном агентом
пересмотре; без него Previous не заменяется. Все метаданные меняются вместе
после успешной проверки предполагаемого результата, а не перед проверкой.
Флаг не доказывает достаточность смыслового пересмотра за агента/человека.

## Запросы

```text
search [text] [--format TYPE] [--part LABEL] [--limit 20] [--offset 0]
get <id> [--include-removed] [--text]
relations <id> [--direction outgoing|incoming|both] [--property NAME]
context [id] [--depth 1] [--max-objects 20] [--max-characters 20000]
        [--property NAME] [--direction outgoing|incoming|both] [--cursor TOKEN]
graph
```

По умолчанию читается main. `--feature <slug>` выбирает отдельный view
фичи по её ID; для raw delta передай базу. `--view main` явно выбирает main.
search возвращает next_offset; context — cursor. При продолжении context
повтори выбор view и базу; параметры обхода берутся из cursor. Лимиты порции
можно менять. CLI заново читает текущее состояние; при изменении состава
обхода cursor отклоняется. Это средство пагинации, а не подтверждение или
сохранённый исторический снимок.

Объект, превышающий бюджет context, не обрезается: ответ содержит
required_characters и cursor с прежней позицией. Увеличь лимит для продолжения.
Удаляемые объекты требуют --include-removed для get/relations/context;
обычный поиск не возвращает их как действующие цели. graph возвращает
JSON узлов и связей выбранного состояния, без автоматического браузера.

## Журнал

```text
recover               # продолжить сохранённое направление
recover --complete    # явно завершить запись
recover --rollback    # восстановить прежние файлы
```

Recovery не зависит от читаемости текущих Registry. Новый запрос получает
новый operation-id; повтор того же запроса — прежний ключ и аргументы.
Незавершённый журнал блокирует новые чтения/записи. Сторонние версии файлов
сохраняются и требуют разбора расхождения. После rollback используй новый
ключ для новой попытки. .lightspec/ содержит операционные копии и квитанции,
не заменяет архив знаний и не предназначена для коммита.

Стандартный цикл полного SDD: new → delta → check/approve-spec → create plan
→ check/approve-plan → работа с Task/testrun → check/complete → принятие
результата → check/close. В quick spec/delta/plan готовятся вместе,
approve-spec пропускается. Код и реальные проверки выполняет агент.
