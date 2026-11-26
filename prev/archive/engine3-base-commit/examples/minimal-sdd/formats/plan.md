# Минимальный формат plan

Техническое решение и одна или несколько задач. В минимальном наборе нет Implements.

## Registry

```lightspec
{type=plan}

taskStatus: enum(pending, in-progress, done)

# <text> {label=Header, identifiable, count=1, body=none}
Spec: ref(spec) {count=1}

## Техническое решение {label=TechnicalSolution, count=1, body=required}

## Tasks {label=Tasks, count=1, body=none}

### <text> {label=Task, identifiable, count=1..*, body=required}
Status: taskStatus {count=1}
Expected: text {count=1}
Review: text {count=1}

## Открытые вопросы {label=OpenQuestions, count=0..1, body=required}
```
