# Минимальный формат testrun

Фактические результаты: перед завершением одна passed Check на каждую done Task.

## Registry

```lightspec
{type=testrun}

checkResult: enum(passed, failed)

# <text> {label=Header, identifiable, count=1, body=none}
Plan: ref(plan) {count=1}

## <text> {label=Check, count=0..*, body=required}
Task: ref(plan.Task) {count=1}
Result: checkResult {count=1}
Ran: text {count=1}
```
