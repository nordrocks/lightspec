# Минимальный SDD-профиль

Очищенный проект версии 1: только spec, plan, testrun в контексте текущей фичи. Plan не содержит Implements и требует хотя бы одну Task в Registry. Загрузчик реализован; рабочий файл — examples/minimal-sdd/profile.md.

```json
{
  "version": 1,
  "guards": [
    {
      "before": [
        "approve-spec",
        "approve-plan",
        "complete",
        "close"
      ],
      "count": {
        "spec.OpenQuestions": "0"
      }
    },
    {
      "before": [
        "approve-plan",
        "complete",
        "close"
      ],
      "count": {
        "plan.OpenQuestions": "0"
      }
    },
    {
      "before": [
        "complete",
        "close"
      ],
      "equals": {
        "plan.Task.Status": "done",
        "testrun.Check.Result": "passed"
      },
      "coverage": {
        "testrun.Check.Task": "1"
      }
    }
  ]
}
```

Привязки документов, допустимые цели ссылок и обязательность материалов обеспечиваются Registry и контекстом. Встроенные стадия и маршрут находятся по типу в корне spec. Профиль содержит только дополнительные условия переходов.

[Формат профиля](profile-format.md) · [Полный SDD-профиль](sdd-profile.example.md).
