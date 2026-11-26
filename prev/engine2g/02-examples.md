# Актуальные примеры main и delta

Сверка 19 ноября 2026 года с принятыми решениями. Примеры иллюстрируют
согласованные правила, не добавляя новых ограничений. Это документация,
а не исполняемые фикстуры ещё не реализованного движка.

## Контекст примеров

| Объект | ID |
|---|---|
| Header spec исходной фичи A «Базовая авторизация» | v2q5z8q4v8s3c6h5 |
| Header spec текущей фичи F «Уточнение авторизации» | r3d7k2m9v8s4c6h5 |
| Header contract «Авторизация» | b4n8w3q4v8s3c6h5 |
| Element login | t6c9h2q4v8s3c6h5 |
| Element session | s9d2f7q4v8s3c6h5 |
| Header существующего contract «Сессии» | k7m2p9q4v8s3c6h5 |

Spec A и F и целевой contract «Сессии» существуют в соответствующем
контексте. Идентичность фичи — ID Header документа type=spec;
Source, Previous и Based-on используют ссылки типа ref(spec).
Схема spec согласована в [02-spec-prototype.md](02-spec-prototype.md).

Четыре операции ниже — отдельные альтернативы от одной исходной базы,
не общий пакет изменений, который нужно применить последовательно.

## Исходный main

Файл specs/main/_contracts/auth.md, схема — прототип contract:

```markdown
# Авторизация {type=contract, id="b4n8w3q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)

Контракт открытия пользовательской сессии.

## login {id="t6c9h2q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Type: operation
Output: [session](ref:s9d2f7q4v8s3c6h5)

Открыть сессию после успешной проверки учётных данных.

## session {id="s9d2f7q4v8s3c6h5"}
Source: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Type: model

Открытая пользовательская сессия.

### Fields

| Поле | Тип | Описание |
|---|---|---|
| token | string | Токен сессии |
```

## ADDED

Файл F/delta/_contracts/auth.md:

```markdown
## logout {id="h4n8w3q4v8s3c6h5"}
Change: ADDED
Parent: [Авторизация](ref:b4n8w3q4v8s3c6h5)
Source: [Уточнение авторизации](ref:r3d7k2m9v8s4c6h5)
Type: operation

Завершить текущую сессию.
```

ID нового Element выдаёт движок. Previous отсутствует. Документ
определяется по Parent. Header, login и session в delta не повторяются
и сохраняются в результате.

## MODIFIED

Файл F/delta/_contracts/auth.md:

```markdown
## login {id="t6c9h2q4v8s3c6h5"}
Change: MODIFIED
Parent: [Авторизация](ref:b4n8w3q4v8s3c6h5)
Previous: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Source: [Уточнение авторизации](ref:r3d7k2m9v8s4c6h5)
Type: operation
Output: [session](ref:s9d2f7q4v8s3c6h5)

Открыть сессию после успешной проверки учётных данных и второго фактора.
```

Это полная новая собственная версия login. Его ID сохраняется;
session и Header сохраняют свои независимые Source. Если бы менялся
раздел без ID, он также входил бы в полную новую версию login.

## MOVE

Файл F/delta/_contracts/sessions.md, соответствующий текущему пути
существующего contract «Сессии»:

```markdown
## login {id="t6c9h2q4v8s3c6h5"}
Change: MOVE
Parent: [Сессии](ref:k7m2p9q4v8s3c6h5)
Previous: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
Source: [Уточнение авторизации](ref:r3d7k2m9v8s4c6h5)
```

Содержимое берётся из предыдущей версии login; ID сохраняется, Parent
и Source меняются. Output по-прежнему ссылается на session по её ID.
В исходном contract остаётся session. Перенос с изменением содержимого
записывался бы одной операцией MODIFIED с полной новой версией.

## REMOVED

Файл F/delta/_contracts/auth.md:

```markdown
## login {id="t6c9h2q4v8s3c6h5"}
Change: REMOVED
Parent: [Авторизация](ref:b4n8w3q4v8s3c6h5)
Previous: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
```

Source, обычные свойства, тело и вложенные части отсутствуют. Исходный
объект доступен для анализа изменения и связи Task с удалением,
но в предполагаемом результате не разрешается как действующая цель.

Удаление всего документа в отдельной альтернативе выглядело бы так:

```markdown
# Авторизация {type=contract, id="b4n8w3q4v8s3c6h5"}
Change: REMOVED
Previous: [Базовая авторизация](ref:v2q5z8q4v8s3c6h5)
```

У Header нет Parent. Отдельные записи удаления login и session не нужны.
Проверка исходного и актуального поддеревьев защищает от потери
параллельных изменений потомков.

## Добавление документа

Отдельная альтернатива: новый файл F/delta/_contracts/service-status.md.
Header здесь является изменяемым объектом, а не контекстной обёрткой:

```markdown
# Состояние сервиса {type=contract, id="c4n8w3q4v8s3c6h5"}
Change: ADDED
Source: [Уточнение авторизации](ref:r3d7k2m9v8s4c6h5)

Контракт проверки доступности сервиса.

## health {id="h4n8w3q4v8s3c6h5"}
Change: ADDED
Parent: [Состояние сервиса](ref:c4n8w3q4v8s3c6h5)
Source: [Уточнение авторизации](ref:r3d7k2m9v8s4c6h5)
Type: operation

Сообщить, доступен ли сервис.
```

Header содержит все обязательные собственные свойства и тело по схеме.
У документа нет Parent и Previous. Element health — отдельная запись
ADDED со своим ID и Parent. Успешный результат удовлетворяет всей схеме,
включая обязательность Element; после применения служебные Change
и Parent в main не выводятся.

## Свойства, сохраняемые при выводе

| Данные | Delta и её архивная запись | Main |
|---|---|---|
| ID объекта | Сохраняется | Сохраняется у действующего объекта |
| Change, Parent, Previous | Сохраняются, если нужны операции | Не выводятся |
| Source новой версии | Текущая F для ADDED/MODIFIED/MOVE | Сохраняется |
| Source при REMOVED | Отсутствует | Объект отсутствует |

При создании агент передаёт содержательные данные. Source, Parent,
Previous и ID по правилам операции заполняет движок из контекста.
Точная форма запроса будет определена на этапе CLI.

## Границы этих примеров

Матрица ограничений служебных полей согласована в
[02-delta-prototype.md](02-delta-prototype.md). Delta
содержит только записи изменений: неизменённые предки и контекстный Header
не нужны. ID и Parent задают принадлежность; части без ID входят в полную
версию содержащего объекта. Полный main и предполагаемый результат
проверяются по схеме; MOVE и REMOVED имеют согласованную минимальную форму.
