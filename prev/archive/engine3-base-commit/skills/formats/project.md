# Формат документов проекта

Архитектура, конвенции, деплой и окружения: общие для системы знания. Конфигурация остаётся в code. Header и Block имеют независимые ID и Source.

## Registry

```lightspec
{type=project-doc}
# <text> {label=Header, identifiable, count=1, body=required}
Source: ref(spec) {count=1}

## <text> {label=Block, identifiable, count=0..*, body=required}
Source: ref(spec) {count=1}
```

## Пример

```markdown
# Архитектура {type=project-doc, id="0000000000000301"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)

Общее устройство системы.

## Время {id="0000000000000302"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)

Хранить время с часовым поясом в UTC, отображать в часовом поясе пользователя.
```
