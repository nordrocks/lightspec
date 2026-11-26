# Проверки приветствия {type=testrun, id="h65bbmrkwagnpdm5"}
## Два приветствия
Task: [Добавить greet и проверить результат](ref:qjk655js5re9dem5)
Result: passed
Ran: "2026-11-24T04:08:45+00:00"

Выполнено отдельным процессом из корня проекта:

```sh
python3 -c "from greeting import greet; assert greet('SDD') == 'Hello, SDD!'; assert greet('World') == 'Hello, World!'"
```

Обе проверки завершились успешно, код выхода 0.
