# Формат plan

Техническое решение и задачи фичи. Техническая Task может не иметь Implements, но её необходимость объясняется в теле.

## Registry

```lightspec
{type=plan}

taskStatus: enum(pending, in-progress, done)

# <text> {label=Header, identifiable, count=1, body=none}
Spec: ref(spec) {count=1}

## Техническое решение {label=TechnicalSolution, count=1, body=required}

## Tasks {label=Tasks, count=1, body=none}

### <text> {label=Task, identifiable, count=1..*, body=required}
Status: taskStatus {count=1}
Implements: list(ref(requirements.Requirement, contract.Element)) {count=0..1}
Expected: text {count=1}
Review: text {count=1}

## Открытые вопросы {label=OpenQuestions, count=0..1, body=required}
```

## Содержание

Spec указывает на Header spec своей фичи. Tasks — группировка без ID, Task — адресуемый объект. Expected задаёт результат, Review — способ проверки: автоматический или ручной. В теле Task опиши действия, файлы и обоснование технической задачи без Implements. Перед реализацией полного SDD каждое изменённое Requirement и Element покрывается Task.Implements; ссылка может вести к удаляемому объекту. Пока Implements ограничен Requirement/Element, при удалении Header перечисляй удаляемые элементы. Изменение Status задачи само по себе не снимает согласование; содержательные правки требуют перехода revise-plan. Результат каждой Task фиксируется в testrun.

## Пример

```markdown
# План уточнения авторизации {type=plan, id="p4n8w3q4v8s3c6h5"}
Spec: [Уточнение авторизации](ref:r3d7k2m9v8s4c6h5)

## Техническое решение

Перед открытием сессии проверять второй фактор в существующем обработчике входа.

## Tasks

### Проверка второго фактора при входе {id="d4n8w3q4v8s3c6h5"}
Status: pending
Implements: [login](ref:t6c9h2q4v8s3c6h5)
Expected: "Сессия открывается только после успешной проверки второго фактора."
Review: "Проверить успешный вход и отказ при неверном втором факторе."

- Добавить проверку второго фактора в обработчик login.
- Дополнить тесты входа обоими сценариями.
- Затрагиваемые файлы: src/auth/login.py, tests/auth/test_login.py.
```
