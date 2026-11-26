# Проверки приветствия {type=testrun, id="t76kgqsde1rxj070"}
Plan: [План приветствия](ref:q7tm7xa24wp8dr6v)
## Два приветствия
Task: [Добавить greet и проверить результат](ref:h9z5fvgw5bjgq2e1)
Result: passed
Ran: "2026-11-23T05:43:07+00:00"

Выполнено отдельным процессом из корня проекта:

```sh
python3 -c "from greeting import greet; assert greet('SDD') == 'Hello, SDD!'; assert greet('World') == 'Hello, World!'"
```

Обе проверки завершились успешно, код выхода 0.
