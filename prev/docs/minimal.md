# Профиль minimal

Профиль для минимального примера с форматами spec, plan и testrun.
Проверяет отсутствие открытых вопросов перед согласованием, завершённые
задачи и одну успешную Check на каждую Task перед complete/close.
Покрытие изменений знаний через Implements здесь не проверяется.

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
Формат и семантика — в [руководстве engine3](../engine3/README.md#профили-правил).
