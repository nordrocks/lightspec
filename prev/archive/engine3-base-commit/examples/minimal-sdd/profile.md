# Профиль minimal

Минимальный SDD: spec, plan и testrun; без Implements и форматов знаний.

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

Все проверки применяются к материалам и изменениям текущей фичи.
Типы и допустимые литералы выводятся из Registry.
Формат и семантика — в [руководстве engine3](../../skills/engine3/README.md#профили-правил).
