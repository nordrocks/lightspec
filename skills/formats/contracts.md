# Формат контрактов

Внешний интерфейс: операции, события, протоколы и модели.

## Registry

```lightspec
{type=contract}

element-kind: enum(operation, event, protocol, model)

# <text> {label=Header, identifiable, count=1, body=required}

## <text> {label=Element, identifiable, count=1..*, body=required}
Type: element-kind {count=1}
Input: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Output: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Errors: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Content: list(ref(contract.Element)) {count=0..1, when=Type:event}

### Поля {label=Fields, count=1, body=required, when=Type:model}

### Шаги {label=Steps, count=1, body=required, when=Type:protocol}

### Гарантии {label=Guarantees, count=0..1, body=required, when=Type:operation|event}

### Формат {label=Format, count=0..1, body=required}
```

## Содержание

### Документ — `Header`

Назначение интерфейса, клиенты и общие правила использования.

#### Элемент интерфейса — `Element`

Назначение и поведение элемента.

- Свойства элемента:

  | Свойство | Содержание |
  |---|---|
  | `Type` | Вид элемента: операция, событие, протокол или модель |
  | `Input` | Ссылки на модели входных данных операции |
  | `Output` | Ссылки на модели результата операции |
  | `Errors` | Ссылки на модели ошибок операции |
  | `Content` | Ссылки на модели данных события |

- Содержание по значению `Type`:

  | `Type` | Содержание тела |
  |---|---|
  | `operation` | Входы, результаты и условия отказа |
  | `event` | Условия возникновения и данные события |
  | `protocol` | Назначение и условия применения протокола |
  | `model` | Назначение и условия использования модели |

Цели `Input`, `Output`, `Errors` и `Content` имеют `Type=model`. Это проверяется агентом. Текст элемента поясняет условия использования моделей.

##### Поля — `Fields`

Типы, обязательность и ограничения полей модели, примеры значений.

##### Шаги — `Steps`

Участники, последовательность обмена, ветвления и условия завершения протокола.

##### Гарантии — `Guarantees`

- Для операции — гарантии выполнения.
- Для события — гарантии доставки и порядка.

##### Формат — `Format`

- Маршрут.
- Транспорт.
- Сериализация.
- Пример сообщения.

## Пример

```markdown
# Публичный API {type=contract, id="b4n8w3q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)

Клиенты — веб-приложение и мобильное приложение. HTTPS, JSON.

## login {id="t6c9h2q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Type: operation
Output: [session](ref:s9d2f7q4v8s3c6h5)

Открывает пользовательскую сессию.

### Гарантии

- Повторный вызов создаёт отдельную сессию.

### Формат

- `POST /login`

## logged-in {id="e5n7a4q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Type: event
Content: [session](ref:s9d2f7q4v8s3c6h5)

Сообщает об открытии сессии.

### Формат

- Поток событий авторизации.

## login-flow {id="p8v3w6q4s7c2h5m9"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Type: protocol

Порядок входа и получения уведомления.

### Шаги

1. Клиент вызывает `login`.
2. Клиент получает событие `logged-in`.

## session {id="s9d2f7q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Type: model

Открытая сессия пользователя.

### Поля

| Поле | Тип | Описание |
|---|---|---|
| `token` | `string` | Токен сессии |
```
