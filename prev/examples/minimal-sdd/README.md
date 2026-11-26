# Минимальный синтетический SDD

Рабочий пример полного маршрута engine3 только с тремя форматами:
`spec`, `plan`, `testrun`. В фиче одна задача: создать функцию Python
`greet(name)`. Она меняет код, поэтому новые документы знаний и delta
не нужны. Требования, контракты, ADR и документация не загружаются.

Это минимальный пример процесса, а не пример применения delta к знаниям.
При изменении знаний к материалам добавляется delta и соответствующие
форматы этих знаний.

Скрипт также вызывает `validate --workspace` до и после цикла. Реальные
Git-пересечения знаний проверяются отдельно командой
`python3 -m skills.engine3.tests.test_git_merges` из корня репозитория.

## Файлы

```text
minimal-sdd/
  formats/
    spec.md                         цель, границы, стадия
    plan.md                         решение и задачи; без Implements
    testrun.md                      результаты проверок задач
  project/
    greeting.py                     выполненная синтетическая задача
    cycle.json                      результат реального прогона
    specs/archive/greeting/
      spec.md                       CLOSED
      plan.md                       одна Task со Status: done
      testrun.md                    одна Check с Result: passed
  profile.md                        вопросы, done/passed и одна Check на Task
  run.py                            воспроизводит цикл в новом временном проекте
  README.md
```

Три файла в `formats` — определения схем. Три файла в архиве — документы
одной фичи, созданные движком по этим схемам. Каталог `project` содержит
готовый результат уже выполненного прогона. Рабочие файлы фичи до закрытия
находились в `specs/new/greeting`; команда close перенесла их в archive.
`specs/main` отсутствует: фича не меняет знания.

`run.py` и `cycle.json` нужны для воспроизводимости примера. Собственно
минимальные материалы SDD — spec, plan и testrun с хотя бы одной задачей
и успешной проверкой на неё.

## Что проверено

```text
new → DRAFT
check / approve-spec → SPEC_APPROVED
create plan → check / approve-plan → PLAN_APPROVED
создание greeting.py → запуск двух assert → Task done → create testrun
check / complete → IMPLEMENTED
check / close → CLOSED и архивирование
```

Все операции выполняются через настоящий CLI engine3. Документы создаёт
Authoring, стадии меняет StateMachine, запись выполняется через filetx.
Runner играет роль агента; подтверждения относятся к синтетическому сценарию.
Status задачи обновляется после выполнения кода и проверки; содержимое
согласованных spec и plan при этом не меняется.

Перед созданием testrun выполнена отрицательная проверка: `check --event
complete` возвращает ошибку отсутствующего отчёта. После создания отчёта
проверки complete и close проходят. После закрытия все три документа
проверены командой validate, архив загружен командой graph.

Проверка кода запускается отдельным процессом из корня проекта:

```sh
python3 -c "from greeting import greet; assert greet('SDD') == 'Hello, SDD!'; assert greet('World') == 'Hello, World!'"
```

Результат и время запуска записаны в [testrun](project/specs/archive/greeting/testrun.md)
и [cycle.json](project/cycle.json). Их можно сопоставить с
[задачей](project/specs/archive/greeting/plan.md) и [целью фичи](project/specs/archive/greeting/spec.md).

## Повторить

Из корня lightspec:

```sh
python3 examples/minimal-sdd/run.py
```

Нужны Python 3.10+ и POSIX (macOS/Linux). Зависимостей Python нет.
Runner создаёт новый временный проект, проходит цикл и удаляет временную
папку после завершения. Сохранённый пример в `project/` не изменяется.
Новый запуск выдаёт новые ID и время проверки.

Чтобы сохранить результат отдельно, укажите ещё не существующую папку:

```sh
python3 examples/minimal-sdd/run.py --output /tmp/my-minimal-sdd
```

Существующая выходная папка не перезаписывается. В результат копируются
код, документы и отчёт о цикле; служебные `.lightspec` и кэш Python
остаются во временном проекте.

Посмотреть ровно три загруженные схемы:

```sh
python3 skills/engine3 --formats examples/minimal-sdd/formats schema
```

Проверить сохранённый результат обычной загрузкой Workspace:

```sh
python3 skills/engine3 --root examples/minimal-sdd/project --formats examples/minimal-sdd/formats --profile examples/minimal-sdd/profile.md graph
```

## Граница движка и профиля

Движок знает синтаксис, Registry, ID/ссылки, delta, стадии full/quick и запись.
Status и Route находятся по engine.stage/engine.route. Имена Requirement,
Element, Task, Check и прикладные значения done/passed не зашиты в проверки.

Runner явно загружает profile.md. В нём отсутствие открытых вопросов,
завершённые задачи, успешные результаты и одна Check на каждую Task.
Registry гарантирует непустой Tasks; текущие материалы связывает контекст операции.
Минимальная копия plan не содержит Implements; профиль не меняет схему.
Общий SDD-профиль добавляет coverage по обычным ссылкам Implements, включая удаляемые цели рабочего дерева.

Пример работает с текущим main без исходного Git-коммита и экспорта базы.
Старая реализация сохранена в archive/engine3-base-commit.
