# Формат testrun

Текущие результаты проверки Task. Одна Check на каждую проверенную задачу, повторная проверка обновляет её запись.

## Registry

```lightspec
{type=testrun}

checkResult: enum(passed, failed)

# <text> {label=Header, identifiable, count=1, body=none}
Plan: ref(plan) {count=1}

## <text> {label=Check, count=0..*, body=required}
Task: ref(plan.Task) {count=1}
Result: checkResult {count=1}
Ran: text {count=1}
```

## Содержание

Plan указывает на план этой фичи; Task каждой Check принадлежит этому Plan. Ran содержит дату и время проверки. Тело описывает фактический запуск или ручное наблюдение и результат. Во время работы отчёт может быть неполным. Перед IMPLEMENTED и CLOSED все Task имеют Status done и ровно одну Check с Result passed. Команда автоматического теста не обязательна. Достоверность и актуальность результатов для текущей реализации обеспечивает агент.

## Пример

```markdown
# Проверки уточнения авторизации {type=testrun, id="w4n8w3q4v8s3c6h5"}
Plan: [План уточнения авторизации](ref:p4n8w3q4v8s3c6h5)

## Второй фактор при входе
Task: [Проверка второго фактора при входе](ref:d4n8w3q4v8s3c6h5)
Result: passed
Ran: "2026-11-19T11:30:00+01:00"

Выполнено: `pytest tests/auth/test_login.py -q`.
Проверены успешное открытие сессии и отказ при неверном втором факторе.
Оба сценария дали ожидаемый результат.
```
