# Стандартный профиль

Профиль пресета `default` для обоих маршрутов lightspec. Проверяет отсутствие
открытых вопросов перед согласованием, завершённые задачи и успешные
результаты перед complete/close. В обоих маршрутах требует
покрытия требований и контрактов через `Task.Implements` начиная с approve-plan.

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
    },
    {
      "before": [
        "approve-plan",
        "complete",
        "close"
      ],
      "coverage": {
        "plan.Task.Implements": "1..*"
      }
    }
  ]
}
```

Проверки применяются к материалам и изменениям текущей фичи.
Процесс и содержательные критерии описаны в `skills/rules.md`, раздел «Общие требования к содержанию и оформлению».
