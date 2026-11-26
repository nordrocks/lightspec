# Формат contracts

Внешний интерфейс: операции, события, протоколы и модели. У документа и каждого Element независимые ID и Source.

## Registry

```lightspec
{type=contract}

element-kind: enum(operation, event, protocol, model)

# <text> {label=Header, identifiable, count=1, body=required}
Source: ref(spec) {count=1}

## <text> {label=Element, identifiable, count=1..*, body=required}
Source: ref(spec) {count=1}
Type: element-kind {count=1}
Input: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Output: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Errors: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Content: list(ref(contract.Element)) {count=0..1, when=Type:event}

### Fields {label=Fields, count=1, body=required, when=Type:model}

### Steps {label=Steps, count=1, body=required, when=Type:protocol}

### Guarantees {label=Guarantees, count=0..1, body=required, when=Type:operation|event}

### Format {label=Format, count=0..1, body=required}
```

## Содержание

Type — только символ operation, event, protocol или model. Input/Output/Errors применимы к operation, Content — к event, Guarantees — к operation/event. Для model обязателен Fields, для protocol — Steps; у всех Element обязательно собственное описание. Format необязателен при любом Type. Ссылки свойств ведут к ID; подписи ref производны. Входы, выходы, ошибки и гарантии описывай достаточно точно для клиента; таблицы данных и примеры находятся в телах разделов. Новый независимый Element получает новый ID, новая версия сохраняет прежний. Изменение Header не обновляет Source неизменённых Element.

## Пример

```markdown
# Публичный API {type=contract, id="b4n8w3q4v8s3c6h5"}
Source: [Вход пользователя](ref:v2q5z8q4v8s3c6h5)

Клиенты — веб-приложение и мобильное приложение. HTTPS, JSON.

## login {id="t6c9h2q4v8s3c6h5"}
Source: [Вход пользователя](ref:v2q5z8q4v8s3c6h5)
Type: operation
Output: [session](ref:s9d2f7q4v8s3c6h5)

Открыть пользовательскую сессию.

### Guarantees

- Повторный вызов создаёт отдельную сессию.

### Format

- POST /login

## logged-in {id="e5n7a4q4v8s3c6h5"}
Source: [Вход пользователя](ref:v2q5z8q4v8s3c6h5)
Type: event
Content: [session](ref:s9d2f7q4v8s3c6h5)

Сообщить об открытой сессии.

### Format

- Поток событий авторизации.

## login-flow {id="p8v3w6q4s7c2h5m9"}
Source: [Вход пользователя](ref:v2q5z8q4v8s3c6h5)
Type: protocol

Порядок входа и получения уведомления.

### Steps

1. Вызвать `login`.
2. Получить событие `logged-in`.

## session {id="s9d2f7q4v8s3c6h5"}
Source: [Вход пользователя](ref:v2q5z8q4v8s3c6h5)
Type: model

Открытая сессия пользователя.

### Fields

| Поле | Тип | Описание |
|---|---|---|
| token | string | Токен сессии |
```
