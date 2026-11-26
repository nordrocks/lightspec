# Минимальный формат spec

Цель и границы синтетической фичи. Base-commit пока обязателен в текущем engine3.

## Registry

```lightspec
{type=spec}


# <text> {label=Header, identifiable, count=1, body=none}
Route: engine.route {count=1}
Status: engine.stage {count=1}
Based-on: list(ref(spec)) {count=0..1}
Base-commit: text {count=1}

## Контекст {label=Context, count=1, body=required}

## Границы {label=Scope, count=1, body=required}

## Решения {label=Decisions, count=0..1, body=required}

## Открытые вопросы {label=OpenQuestions, count=0..1, body=required}
```
