# Формат spec

Цель, границы и решения фичи. Единый type=spec для полного SDD и quick; ID Header — идентичность фичи.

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

## Содержание

Route и начальный DRAFT задаются при создании движком. Status меняется только командой transition. Based-on и Base-commit заполняются из проверенной базы; агент передаёт точный экспорт Git и полный SHA. Смена quick → full выполняется событием expand с возвратом в DRAFT. Context описывает проблему, Scope — границы; Decisions и OpenQuestions включаются при наличии содержания. Требования и контракты находятся в delta, задачи — в plan.

## Пример

```markdown
# Уточнение авторизации {type=spec, id="r3d7k2m9v8s4c6h5"}
Route: full
Status: DRAFT
Based-on: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Base-commit: "0123456789abcdef0123456789abcdef01234567"

## Контекст

Для открытия сессии требуется подтверждение вторым фактором.

## Границы

- Входит: второй фактор при открытии новой сессии.
- Граница: существующие сессии продолжают действовать.
```
