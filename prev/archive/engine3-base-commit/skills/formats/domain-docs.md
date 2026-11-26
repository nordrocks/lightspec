# Формат документации поддомена

Устройство поддомена: механизмы, состояния, потоки данных и обоснование решений. Header и Block имеют независимые ID; разделы без ID входят в собственную версию Block.

## Registry

```lightspec
{type=domain-docs}
# <text> {label=Header, identifiable, count=1, body=required}
Source: ref(spec) {count=1}

## <text> {label=Block, identifiable, count=1..*, body=none}
Source: ref(spec) {count=1}
Contracts: list(ref(contract.Element)) {count=0..1}

### How it works {label=HowItWorks, count=1, body=required}

### Why like this {label=WhyLikeThis, count=0..1, body=required}

### Limitations {label=Limitations, count=0..1, body=required}
```

## Содержание

Один Block описывает механизм или поток, а не отдельное требование. How it works описывает устройство, Why like this — причины, Limitations — компромиссы. Для состояний и потоков используй диаграммы, для однородных данных — таблицы. Имена участников — понятия предметной области. Навигационная ссылка на ADR в теле: `[решение](doc:ID)`.

## Пример

```markdown
# Авторизация {type=domain-docs, id="0000000000000201"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)

Механизм открытия сессии.

## Второй фактор {id="0000000000000202"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Contracts: [login](ref:t6c9h2q4v8s3c6h5)

### How it works

После проверки пароля проверяется второй фактор, затем открывается сессия.
```
