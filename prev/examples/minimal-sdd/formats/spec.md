# Минимальный формат spec

Цель и границы синтетической фичи. Минимальный набор не требует базы или истории контекста.

## Registry

```lightspec
{type=spec}


# <text> {label=Header, identifiable, count=1, body=none}
Route: engine.route {count=1}
Status: engine.stage {count=1}

## Контекст {label=Context, count=1, body=required}

## Границы {label=Scope, count=1, body=required}

## Решения {label=Decisions, count=0..1, body=required}

## Открытые вопросы {label=OpenQuestions, count=0..1, body=required}
```
