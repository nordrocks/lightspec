# 25. Атлас классов, функций и зависимостей

Атлас привязывает объясняющие главы к точным определениям текущего кода. Охват: runtime engine3 и инструмент проверки грамматики. Сигнатуры и поля извлечены из AST Python, смысловые пояснения находятся в соответствующих главах. Тестовые классы и фикстуры представлены через матрицу [главы 24](24-verification.md).

Ссылка имени ведёт к строке определения. Таблица метода показывает его фактические параметры; `self`/`cls` оставлены для точности. Входящие связи ниже отражают явные импорты модулей. Это карта статических зависимостей; порядок исполнения задают [трассы главы 23](23-traces.md).

## Карта исходных файлов

| Файл | Объясняющая глава | Классы | Функции верхнего уровня |
|---|---|---:|---:|
| [skills/engine3/__init__.py](../skills/engine3/__init__.py) | [03](03-architecture.md) | 0 | 0 |
| [skills/engine3/__main__.py](../skills/engine3/__main__.py) | [22](22-cli.md) | 0 | 0 |
| [skills/engine3/adapters/__init__.py](../skills/engine3/adapters/__init__.py) | [22](22-cli.md) | 0 | 0 |
| [skills/engine3/adapters/cli.py](../skills/engine3/adapters/cli.py) | [22](22-cli.md) | 1 | 11 |
| [skills/engine3/adapters/filesystem.py](../skills/engine3/adapters/filesystem.py) | [21](21-storage.md) | 1 | 0 |
| [skills/engine3/adapters/inputs.py](../skills/engine3/adapters/inputs.py) | [22](22-cli.md) | 2 | 6 |
| [skills/engine3/core/__init__.py](../skills/engine3/core/__init__.py) | [03](03-architecture.md) | 0 | 0 |
| [skills/engine3/core/delta/__init__.py](../skills/engine3/core/delta/__init__.py) | [17](17-delta.md) | 0 | 0 |
| [skills/engine3/core/delta/applier.py](../skills/engine3/core/delta/applier.py) | [17](17-delta.md) | 1 | 1 |
| [skills/engine3/core/delta/compiler.py](../skills/engine3/core/delta/compiler.py) | [17](17-delta.md) | 1 | 1 |
| [skills/engine3/core/delta/state.py](../skills/engine3/core/delta/state.py) | [17](17-delta.md) | 0 | 9 |
| [skills/engine3/core/formats/__init__.py](../skills/engine3/core/formats/__init__.py) | [03](03-architecture.md) | 0 | 0 |
| [skills/engine3/core/formats/annotations.py](../skills/engine3/core/formats/annotations.py) | [13](13-schema-compiler.md) | 1 | 0 |
| [skills/engine3/core/formats/compiler.py](../skills/engine3/core/formats/compiler.py) | [13](13-schema-compiler.md) | 2 | 0 |
| [skills/engine3/core/formats/factory.py](../skills/engine3/core/formats/factory.py) | [14](14-validation-factory.md) | 2 | 0 |
| [skills/engine3/core/formats/loader.py](../skills/engine3/core/formats/loader.py) | [13](13-schema-compiler.md) | 1 | 0 |
| [skills/engine3/core/formats/validator.py](../skills/engine3/core/formats/validator.py) | [14](14-validation-factory.md) | 2 | 0 |
| [skills/engine3/core/history/__init__.py](../skills/engine3/core/history/__init__.py) | [18](18-history.md) | 0 | 0 |
| [skills/engine3/core/history/checker.py](../skills/engine3/core/history/checker.py) | [18](18-history.md) | 2 | 1 |
| [skills/engine3/core/identifiers.py](../skills/engine3/core/identifiers.py) | [02](02-domain.md) | 0 | 2 |
| [skills/engine3/core/models/__init__.py](../skills/engine3/core/models/__init__.py) | [09](09-models.md) | 0 | 0 |
| [skills/engine3/core/models/delta.py](../skills/engine3/core/models/delta.py) | [09](09-models.md) | 8 | 0 |
| [skills/engine3/core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py) | [09](09-models.md) | 2 | 0 |
| [skills/engine3/core/models/process.py](../skills/engine3/core/models/process.py) | [09](09-models.md) | 8 | 0 |
| [skills/engine3/core/models/schemas.py](../skills/engine3/core/models/schemas.py) | [09](09-models.md) | 17 | 0 |
| [skills/engine3/core/models/source.py](../skills/engine3/core/models/source.py) | [09](09-models.md) | 2 | 1 |
| [skills/engine3/core/models/trees.py](../skills/engine3/core/models/trees.py) | [09](09-models.md) | 12 | 0 |
| [skills/engine3/core/models/values.py](../skills/engine3/core/models/values.py) | [09](09-models.md) | 8 | 0 |
| [skills/engine3/core/models/workspace.py](../skills/engine3/core/models/workspace.py) | [09](09-models.md) | 17 | 0 |
| [skills/engine3/core/process/__init__.py](../skills/engine3/core/process/__init__.py) | [19](19-process.md) | 0 | 0 |
| [skills/engine3/core/process/checks.py](../skills/engine3/core/process/checks.py) | [19](19-process.md) | 1 | 3 |
| [skills/engine3/core/process/machine.py](../skills/engine3/core/process/machine.py) | [19](19-process.md) | 2 | 1 |
| [skills/engine3/core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py) | [03](03-architecture.md) | 0 | 0 |
| [skills/engine3/core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py) | [10](10-lexer.md) | 7 | 0 |
| [skills/engine3/core/syntax/parser.py](../skills/engine3/core/syntax/parser.py) | [11](11-parser.md) | 3 | 0 |
| [skills/engine3/core/syntax/serializer.py](../skills/engine3/core/syntax/serializer.py) | [12](12-serialization.md) | 1 | 0 |
| [skills/engine3/core/syntax/strings.py](../skills/engine3/core/syntax/strings.py) | [12](12-serialization.md) | 1 | 2 |
| [skills/engine3/core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py) | [03](03-architecture.md) | 0 | 0 |
| [skills/engine3/core/workspace/builder.py](../skills/engine3/core/workspace/builder.py) | [15](15-workspace.md) | 2 | 0 |
| [skills/engine3/core/workspace/content.py](../skills/engine3/core/workspace/content.py) | [16](16-queries.md) | 0 | 6 |
| [skills/engine3/core/workspace/history.py](../skills/engine3/core/workspace/history.py) | [15](15-workspace.md) | 0 | 1 |
| [skills/engine3/core/workspace/identity.py](../skills/engine3/core/workspace/identity.py) | [15](15-workspace.md) | 1 | 1 |
| [skills/engine3/core/workspace/navigation.py](../skills/engine3/core/workspace/navigation.py) | [16](16-queries.md) | 0 | 4 |
| [skills/engine3/core/workspace/queries.py](../skills/engine3/core/workspace/queries.py) | [16](16-queries.md) | 2 | 0 |
| [skills/engine3/operations/__init__.py](../skills/engine3/operations/__init__.py) | [20](20-operations.md) | 0 | 0 |
| [skills/engine3/operations/authoring.py](../skills/engine3/operations/authoring.py) | [20](20-operations.md) | 1 | 1 |
| [skills/engine3/operations/loader.py](../skills/engine3/operations/loader.py) | [20](20-operations.md) | 2 | 0 |
| [skills/engine3/operations/models.py](../skills/engine3/operations/models.py) | [20](20-operations.md) | 9 | 0 |
| [skills/engine3/operations/paths.py](../skills/engine3/operations/paths.py) | [20](20-operations.md) | 0 | 1 |
| [skills/engine3/operations/ports.py](../skills/engine3/operations/ports.py) | [20](20-operations.md) | 2 | 0 |
| [skills/engine3/operations/service.py](../skills/engine3/operations/service.py) | [20](20-operations.md) | 1 | 1 |
| [skills/engine3/tests/check_grammar.py](../skills/engine3/tests/check_grammar.py) | [11](11-parser.md) | 3 | 6 |

## __init__.py

Исходник: [skills/engine3/__init__.py](../skills/engine3/__init__.py). Разбор ответственности: [глава 03](03-architecture.md).

**Внутренние зависимости:** [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/history/__init__.py](../skills/engine3/core/history/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/process/__init__.py](../skills/engine3/core/process/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## __main__.py

Исходник: [skills/engine3/__main__.py](../skills/engine3/__main__.py). Разбор ответственности: [глава 22](22-cli.md).

**Внутренние зависимости:** [adapters/cli.py](../skills/engine3/adapters/cli.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## adapters/__init__.py

Исходник: [skills/engine3/adapters/__init__.py](../skills/engine3/adapters/__init__.py). Разбор ответственности: [глава 22](22-cli.md).

**Внутренние зависимости:** [adapters/filesystem.py](../skills/engine3/adapters/filesystem.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## adapters/cli.py

Исходник: [skills/engine3/adapters/cli.py](../skills/engine3/adapters/cli.py). Разбор ответственности: [глава 22](22-cli.md).

**Внутренние зависимости:** [adapters/filesystem.py](../skills/engine3/adapters/filesystem.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py), [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py), [operations/__init__.py](../skills/engine3/operations/__init__.py), [operations/loader.py](../skills/engine3/operations/loader.py).

**Кто импортирует модуль:** [__main__.py](../skills/engine3/__main__.py).

### Класс Arguments

[Arguments](../skills/engine3/adapters/cli.py#L27) — базы: `argparse.ArgumentParser`.

Argparse-адаптер, преобразующий ошибку аргументов в InputError.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [error(self, message)](../skills/engine3/adapters/cli.py#L28) | Поднимает InputError вместо стандартной печати ошибки и завершения argparse. |

### Функция arguments

[arguments()](../skills/engine3/adapters/cli.py#L32)

Объявляет CLI и его параметры.

### Функция diagnostic

[diagnostic(item)](../skills/engine3/adapters/cli.py#L119)

Преобразует Diagnostic в JSON-представление.

### Функция node

[node(item)](../skills/engine3/adapters/cli.py#L128)

Возвращает компактные данные объекта.

### Функция content

[content(item)](../skills/engine3/adapters/cli.py#L133)

Добавляет своё содержимое и независимых детей.

### Функция relation

[relation(item)](../skills/engine3/adapters/cli.py#L137)

Возвращает контекст ребра графа.

### Функция value_type

[value_type(item)](../skills/engine3/adapters/cli.py#L141)

Описывает разрешённый тип для JSON schema.

### Функция schema_part

[schema_part(item)](../skills/engine3/adapters/cli.py#L151)

Рекурсивно представляет проверенную схему.

### Функция operation

[operation(result, preview=False)](../skills/engine3/adapters/cli.py#L160)

Представляет результат и файловый preview.

### Функция context_page

[context_page(queries, args)](../skills/engine3/adapters/cli.py#L180)

Восстанавливает параметры/позицию курсора и вызывает запрос.

### Функция dispatch

[dispatch(args, stdin)](../skills/engine3/adapters/cli.py#L225)

Собирает зависимости и маршрутизирует одну команду.

### Функция main

[main(argv=None, *, stdin=None, stdout=None)](../skills/engine3/adapters/cli.py#L304)

Внешняя точка запуска/вывода результата.


## adapters/filesystem.py

Исходник: [skills/engine3/adapters/filesystem.py](../skills/engine3/adapters/filesystem.py). Разбор ответственности: [глава 21](21-storage.md).

**Внутренние зависимости:** [operations/models.py](../skills/engine3/operations/models.py), [operations/paths.py](../skills/engine3/operations/paths.py), [operations/ports.py](../skills/engine3/operations/ports.py).

**Кто импортирует модуль:** [adapters/__init__.py](../skills/engine3/adapters/__init__.py), [adapters/cli.py](../skills/engine3/adapters/cli.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py).

### Класс FileStorage

[FileStorage](../skills/engine3/adapters/filesystem.py#L26).

Служебные файлы находятся в .lightspec, рядом с управляемым workspace.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, root: str \| Path)](../skills/engine3/adapters/filesystem.py#L34) | Инициализация экземпляра. |
| [_path(self, value)](../skills/engine3/adapters/filesystem.py#L39) | Проверяет относительный путь и отсутствие symlink в пользовательском пути. |
| [_metadata(self, name)](../skills/engine3/adapters/filesystem.py#L48) | Строит путь внутри .lightspec и отклоняет symlink в служебных каталогах. |
| [_locked(self)](../skills/engine3/adapters/filesystem.py#L60) | Захватывает неблокирующий эксклюзивный flock; освобождает дескриптор в finally. |
| [_fsync_directory(path)](../skills/engine3/adapters/filesystem.py#L80) | Синхронизирует запись каталога после изменения его состава. |
| [_mkdir(self, path)](../skills/engine3/adapters/filesystem.py#L87) | Создаёт недостающие каталоги с синхронизацией родителя. |
| [_atomic(self, path, data, mode=384)](../skills/engine3/adapters/filesystem.py#L101) | Пишет временный файл в staging, синхронизирует и заменяет назначение через os.replace. |
| [_read_image(self, value)](../skills/engine3/adapters/filesystem.py#L121) | Читает bytes и режим обычного файла; отсутствие представляет как None. |
| [_scan(self, scopes)](../skills/engine3/adapters/filesystem.py#L131) | Собирает полный набор файлов в защищаемых scopes. |
| [_identifier(identifier)](../skills/engine3/adapters/filesystem.py#L149) | Проверяет алфавит и длину ключа операции. |
| [_validate(self, transaction)](../skills/engine3/adapters/filesystem.py#L153) | Проверяет scopes, образы, уникальность путей и согласованность before со snapshot. |
| [_ensure_idle(self)](../skills/engine3/adapters/filesystem.py#L189) | Блокирует обычную работу при существующем незавершённом журнале. |
| [snapshot(self, scopes: tuple[str, ...]) -> FileSnapshot](../skills/engine3/adapters/filesystem.py#L193) | Под flock проверяет отсутствие журнала и возвращает снимок защищаемых scopes. |
| [_image_json(image)](../skills/engine3/adapters/filesystem.py#L201) | Кодирует образ файла как Base64 bytes и mode; отсутствие оставляет null. |
| [_record(self, transaction, status='pending', direction='forward')](../skills/engine3/adapters/filesystem.py#L204) | Собирает запись журнала из транзакции, статуса и направления восстановления. |
| [_save(self, path, record)](../skills/engine3/adapters/filesystem.py#L211) | Сериализует запись в JSON и сохраняет через атомарную замену. |
| [_load(self, path)](../skills/engine3/adapters/filesystem.py#L214) | Читает журнал или квитанцию, проверяет структуру и восстанавливает FileTransaction. |
| [_final(transaction, rollback=False)](../skills/engine3/adapters/filesystem.py#L242) | Вычисляет полный ожидаемый состав файлов после применения либо отката. |
| [_exact(self, transaction, files)](../skills/engine3/adapters/filesystem.py#L252) | Сравнивает фактические bytes, mode и состав scopes с ожидаемым набором. |
| [_recoverable(self, transaction)](../skills/engine3/adapters/filesystem.py#L258) | До восстановления проверяет весь набор: изменяемые файлы допустимы в before/after, остальные — только в snapshot. |
| [_write_image(self, value, image)](../skills/engine3/adapters/filesystem.py#L267) | Один шаг записи; выделен также для воспроизведения сбоев в тестах. |
| [_finish(self, record, transaction)](../skills/engine3/adapters/filesystem.py#L284) | Сохраняет квитанцию, удаляет журнал и синхронизирует его каталог. |
| [_run(self, record, transaction)](../skills/engine3/adapters/filesystem.py#L292) | Выполняет оставшиеся шаги в выбранном направлении, проверяет финал и фиксирует итоговый статус. |
| [_replay(self, identifier, intent)](../skills/engine3/adapters/filesystem.py#L309) | Сверяет ключ, intent и конечный снимок с квитанцией ранее выполненной операции. |
| [replay(self, identifier: str, intent: str) -> WriteReceipt \| None](../skills/engine3/adapters/filesystem.py#L322) | Под flock проверяет возможность безопасного повтора завершённой операции. |
| [commit(self, transaction: FileTransaction) -> WriteReceipt](../skills/engine3/adapters/filesystem.py#L327) | Проверяет транзакцию и исходный снимок, публикует журнал и выполняет запись. |
| [recover(self, *, rollback: bool \| None=None) -> WriteReceipt](../skills/engine3/adapters/filesystem.py#L344) | Под flock продолжает сохранённое направление либо выбирает допустимый откат pending-операции. |


## adapters/inputs.py

Исходник: [skills/engine3/adapters/inputs.py](../skills/engine3/adapters/inputs.py). Разбор ответственности: [глава 22](22-cli.md).

**Внутренние зависимости:** [adapters/filesystem.py](../skills/engine3/adapters/filesystem.py), [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [operations/__init__.py](../skills/engine3/operations/__init__.py), [operations/loader.py](../skills/engine3/operations/loader.py).

**Кто импортирует модуль:** [adapters/cli.py](../skills/engine3/adapters/cli.py).

### Класс InputError

[InputError](../skills/engine3/adapters/inputs.py#L19) — базы: `ValueError`.

Ошибка транспортных аргументов или входного JSON.

### Функция read_json

[read_json(path, stdin)](../skills/engine3/adapters/inputs.py#L23)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция part_input

[part_input(data)](../skills/engine3/adapters/inputs.py#L30)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция change_inputs

[change_inputs(data)](../skills/engine3/adapters/inputs.py#L60)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция load_catalog

[load_catalog(directory)](../skills/engine3/adapters/inputs.py#L79)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Класс ExportedFiles

[ExportedFiles](../skills/engine3/adapters/inputs.py#L98).

Чтение подготовленного экспорта без lock/journal и без записи в него.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, root)](../skills/engine3/adapters/inputs.py#L105) | Инициализация экземпляра. |
| [snapshot(self, scopes)](../skills/engine3/adapters/inputs.py#L108) | Читает экспорт без lock/journal и возвращает FileSnapshot. |
| [replay(self, identifier, intent)](../skills/engine3/adapters/inputs.py#L111) | Отклоняет обращение к квитанциям: экспорт доступен только для чтения. |
| [commit(self, transaction)](../skills/engine3/adapters/inputs.py#L114) | Отклоняет запись в экспорт. |
| [recover(self, *, rollback=None)](../skills/engine3/adapters/inputs.py#L117) | Отклоняет восстановление в экспорте. |

### Функция exported_base

[exported_base(validator, root, commit)](../skills/engine3/adapters/inputs.py#L121)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция exported_main

[exported_main(root)](../skills/engine3/adapters/inputs.py#L130)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.


## core/__init__.py

Исходник: [skills/engine3/core/__init__.py](../skills/engine3/core/__init__.py). Разбор ответственности: [глава 03](03-architecture.md).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/delta/__init__.py

Исходник: [skills/engine3/core/delta/__init__.py](../skills/engine3/core/delta/__init__.py). Разбор ответственности: [глава 17](17-delta.md).

**Внутренние зависимости:** [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [adapters/cli.py](../skills/engine3/adapters/cli.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/delta/applier.py

Исходник: [skills/engine3/core/delta/applier.py](../skills/engine3/core/delta/applier.py). Разбор ответственности: [глава 17](17-delta.md).

**Внутренние зависимости:** [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/delta/state.py](../skills/engine3/core/delta/state.py), [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py).

**Кто импортирует модуль:** [adapters/inputs.py](../skills/engine3/adapters/inputs.py), [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [operations/authoring.py](../skills/engine3/operations/authoring.py).

### Функция full_commit

[full_commit(value)](../skills/engine3/core/delta/applier.py#L20)

Полный шестнадцатеричный идентификатор SHA-1 либо SHA-256, не короткий SHA.

### Класс DeltaApplier

[DeltaApplier](../skills/engine3/core/delta/applier.py#L25).

Применяет операции в памяти и проверяет полный результат через Workspace.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator: DocumentValidator)](../skills/engine3/core/delta/applier.py#L33) | Инициализация экземпляра. |
| [apply(self, workspace: Workspace, feature: str, documents: Iterable[DocumentInput], *, base: BaseSnapshot) -> DeltaResult](../skills/engine3/core/delta/applier.py#L36) | Получить Workspace с новым view[feature] или конфликт без частичного результата. |


## core/delta/compiler.py

Исходник: [skills/engine3/core/delta/compiler.py](../skills/engine3/core/delta/compiler.py). Разбор ответственности: [глава 17](17-delta.md).

**Внутренние зависимости:** [core/formats/annotations.py](../skills/engine3/core/formats/annotations.py), [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/delta/state.py](../skills/engine3/core/delta/state.py), [core/history/checker.py](../skills/engine3/core/history/checker.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [SERVICE](../skills/engine3/core/delta/compiler.py#L17) | `frozenset({'Change', 'Parent', 'Previous'})` |

### Функция logical_path

[logical_path(path: str) -> bool](../skills/engine3/core/delta/compiler.py#L20)

Относительный нормальный POSIX-путь без обращения к файловой системе.

### Класс DeltaCompiler

[DeltaCompiler](../skills/engine3/core/delta/compiler.py#L28).

Разбирает роли Change/Parent/Previous/Source и сохраняет очередь записей.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [compile(self, feature: str, documents: Iterable[DocumentInput]) -> DeltaCompileResult](../skills/engine3/core/delta/compiler.py#L35) | Проверить набор целиком; пустая delta допустима для фичи без изменений main. |


## core/delta/state.py

Исходник: [skills/engine3/core/delta/state.py](../skills/engine3/core/delta/state.py). Разбор ответственности: [глава 17](17-delta.md).

**Внутренние зависимости:** [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [operations/authoring.py](../skills/engine3/operations/authoring.py).

### Функция versions

[versions(view)](../skills/engine3/core/delta/state.py#L16)

Выделить свои версии; Source потомка никогда не наследуется от родителя.

### Функция clean_part

[clean_part(part)](../skills/engine3/core/delta/state.py#L23)

Новая main-проекция; служебные поля остаются в исходном DeltaRecord.part.

### Функция set_source

[set_source(part, feature, title, origin=None)](../skills/engine3/core/delta/state.py#L30)

Заменить Source только собственной версии, не трогая потомков.

### Функция slots

[slots(parent, child)](../skills/engine3/core/delta/state.py#L46)

Найти допустимые контейнеры внутри собственной версии родителя с ID.

### Функция descendants

[descendants(units, identifier)](../skills/engine3/core/delta/state.py#L70)

Замыкание по Parent, включая корень, без зависимости от порядка соседей.

### Функция placement

[placement(unit)](../skills/engine3/core/delta/state.py#L80)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция apply_versions

[apply_versions(catalog, current, base, batch, occupied, diagnostics, *, source_title='')](../skills/engine3/core/delta/state.py#L84)

Проверить версии/размещение, применить операции к отдельному набору данных.

### Функция assemble

[assemble(units, originals=(), origins=None)](../skills/engine3/core/delta/state.py#L249)

Собрать полные деревья: старые позиции сохраняются, прибытия идут в конец группы.

### Функция _container_schema

[_container_schema(parent, container, root)](../skills/engine3/core/delta/state.py#L281)

Найти объявление уже найденного неадресуемого контейнера в собственной проекции.


## core/formats/__init__.py

Исходник: [skills/engine3/core/formats/__init__.py](../skills/engine3/core/formats/__init__.py). Разбор ответственности: [глава 03](03-architecture.md).

**Внутренние зависимости:** [core/formats/compiler.py](../skills/engine3/core/formats/compiler.py), [core/formats/factory.py](../skills/engine3/core/formats/factory.py), [core/formats/loader.py](../skills/engine3/core/formats/loader.py), [core/formats/validator.py](../skills/engine3/core/formats/validator.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py), [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [core/process/machine.py](../skills/engine3/core/process/machine.py), [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/formats/annotations.py

Исходник: [skills/engine3/core/formats/annotations.py](../skills/engine3/core/formats/annotations.py). Разбор ответственности: [глава 13](13-schema-compiler.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

**Кто импортирует модуль:** [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/formats/compiler.py](../skills/engine3/core/formats/compiler.py), [core/formats/validator.py](../skills/engine3/core/formats/validator.py).

### Класс Annotations

[Annotations](../skills/engine3/core/formats/annotations.py#L8).

Общие контекстные проверки аннотаций для компилятора и валидатора.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, diagnostics: list[Diagnostic], prefix: str)](../skills/engine3/core/formats/annotations.py#L16) | Инициализация экземпляра. |
| [error(self, code: str, message: str, span: Span \| None, related: Span \| None=None) -> None](../skills/engine3/core/formats/annotations.py#L20) | Добавить код с префиксом этапа и необязательной связанной позицией. |
| [read(self, annotation: AnnotationSyntax \| None, allowed: set[str], required: set[str], owner: Span \| None) -> dict[str, AnnotationItemSyntax]](../skills/engine3/core/formats/annotations.py#L25) | Проверить неизвестные/повторные/отсутствующие ключи и вернуть первые. |


## core/formats/compiler.py

Исходник: [skills/engine3/core/formats/compiler.py](../skills/engine3/core/formats/compiler.py). Разбор ответственности: [глава 13](13-schema-compiler.md).

**Внутренние зависимости:** [core/formats/annotations.py](../skills/engine3/core/formats/annotations.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

**Кто импортирует модуль:** [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [_BUILTINS](../skills/engine3/core/formats/compiler.py#L17) | `{'text', 'enum', 'ref', 'list'}` |
| [_PART_COUNTS](../skills/engine3/core/formats/compiler.py#L18) | `{(1, 1), (0, 1), (1, None), (0, None)}` |
| [_PROPERTY_COUNTS](../skills/engine3/core/formats/compiler.py#L19) | `{(1, 1), (0, 1)}` |

### Класс SchemaCompiler

[SchemaCompiler](../skills/engine3/core/formats/compiler.py#L22).

Преобразует набор AST деклараций в совместно проверенный каталог схем.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [compile(self, definitions: Iterable[FormatSyntax]) -> CompileResult](../skills/engine3/core/formats/compiler.py#L30) | Скомпилировать весь набор либо вернуть catalog=None с диагностикой. |

### Класс _Compilation

[_Compilation](../skills/engine3/core/formats/compiler.py#L40).

Один запуск: таблицы имён, строящиеся схемы и накопленные ошибки.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, definitions)](../skills/engine3/core/formats/compiler.py#L47) | Инициализация экземпляра. |
| [error(self, code, message, span, related=None)](../skills/engine3/core/formats/compiler.py#L55) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [run(self) -> CompileResult](../skills/engine3/core/formats/compiler.py#L58) | Выполнить фазы с отложенным разрешением межформатных ссылок. |
| [declare_enums(self, owner, definition)](../skills/engine3/core/formats/compiler.py#L97) | Зарегистрировать локальные enum, проверив повторы и встроенные имена. |
| [symbol_parameter(self, item, owner)](../skills/engine3/core/formats/compiler.py#L119) | Извлекает символьный параметр аннотации или добавляет диагностику его формы. |
| [count_parameter(self, item, owner, allowed)](../skills/engine3/core/formats/compiler.py#L127) | Проверить форму CountSyntax и разрешённые пары границ для контекста. |
| [condition_parameter(self, item, owner)](../skills/engine3/core/formats/compiler.py#L145) | Перенести форму ConditionSyntax в When; имена проверяются позднее. |
| [part(self, owner, declaration: PartSyntax, expected_level, root=False)](../skills/engine3/core/formats/compiler.py#L156) | Скомпилировать часть с её свойствами и детьми в порядке объявления. |
| [check_siblings(self, children)](../skills/engine3/core/formats/compiler.py#L213) | Исключить неоднозначность: одинаковые названия, два <text>, повтор метки. |
| [value_type(self, owner, expression)](../skills/engine3/core/formats/compiler.py#L233) | Разрешить синтаксическое выражение в семантический тип свойства. |
| [check_conditions(self, part, parent)](../skills/engine3/core/formats/compiler.py#L258) | Проверить when свойства в своей части, when части — в её родителе. |
| [check_condition(self, condition, context)](../skills/engine3/core/formats/compiler.py#L268) | Убедиться, что контролирующее свойство — enum с указанными членами. |
| [check_reference_targets(self, reference)](../skills/engine3/core/formats/compiler.py#L283) | Проверить существование и адресуемость объявленных типов целей. |


## core/formats/factory.py

Исходник: [skills/engine3/core/formats/factory.py](../skills/engine3/core/formats/factory.py). Разбор ответственности: [глава 14](14-validation-factory.md).

**Внутренние зависимости:** [core/formats/validator.py](../skills/engine3/core/formats/validator.py), [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py).

**Кто импортирует модуль:** [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py).

### Класс DocumentFactory

[DocumentFactory](../skills/engine3/core/formats/factory.py#L19).

Создаёт проверенный документ по той же схеме, что использует валидатор.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator: DocumentValidator, parser: Parser, id_provider: Callable[[AbstractSet[str]], str]=issue_id)](../skills/engine3/core/formats/factory.py#L29) | Передать каталог через validator и при необходимости свой генератор ID. |
| [create(self, format_name: str, data: PartInput, occupied_ids: AbstractSet[str]=frozenset()) -> CreationResult](../skills/engine3/core/formats/factory.py#L41) | Построить документ целиком; результат публикуется только без ошибок. |
| [compose_object(self, format_name: str, label: str, data: PartInput, occupied_ids: AbstractSet[str]=frozenset(), *, identifier: str \| None=None) -> CreationResult](../skills/engine3/core/formats/factory.py#L52) | Собрать собственную версию объекта для delta без выдуманных предков. |

### Класс _Creation

[_Creation](../skills/engine3/core/formats/factory.py#L78).

Состояние одного запроса: копия занятых ID, новые ID и ошибки сборки.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, factory, occupied)](../skills/engine3/core/formats/factory.py#L81) | Инициализация экземпляра. |
| [error(self, code, message, span=None)](../skills/engine3/core/formats/factory.py#L87) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [run(self, format_name, data)](../skills/engine3/core/formats/factory.py#L90) | Собрать AST и передать общему валидатору перед успешным возвратом. |
| [part(self, data: PartInput, schema: PartSchema, format_name=None, object_id=None)](../skills/engine3/core/formats/factory.py#L106) | Выбрать заголовок, выдать ID и собрать данные в порядке схемы. |


## core/formats/loader.py

Исходник: [skills/engine3/core/formats/loader.py](../skills/engine3/core/formats/loader.py). Разбор ответственности: [глава 13](13-schema-compiler.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py).

**Кто импортирует модуль:** [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py).

### Класс FormatLoader

[FormatLoader](../skills/engine3/core/formats/loader.py#L9).

Извлекает AST декларации из обычного Markdown-описания формата.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, parser: Parser)](../skills/engine3/core/formats/loader.py#L17) | Инициализация экземпляра. |
| [parse(self, source: Source \| DocumentSyntax) -> ParseResult[FormatSyntax]](../skills/engine3/core/formats/loader.py#L20) | Найти ровно один ## Registry и прямой lightspec-блок в его теле. |
| [_syntax_errors(diagnostics: list[Diagnostic]) -> list[Diagnostic]](../skills/engine3/core/formats/loader.py#L55) | Преобразует диагностические коды синтаксиса в пространство ошибок загрузки формата. |


## core/formats/validator.py

Исходник: [skills/engine3/core/formats/validator.py](../skills/engine3/core/formats/validator.py). Разбор ответственности: [глава 14](14-validation-factory.md).

**Внутренние зависимости:** [core/formats/annotations.py](../skills/engine3/core/formats/annotations.py), [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

**Кто импортирует модуль:** [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/formats/factory.py](../skills/engine3/core/formats/factory.py).

### Класс DocumentValidator

[DocumentValidator](../skills/engine3/core/formats/validator.py#L17).

Проверяет полный документ по SchemaCatalog без изменения его AST.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, catalog: SchemaCatalog)](../skills/engine3/core/formats/validator.py#L25) | Инициализация экземпляра. |
| [validate(self, document: DocumentSyntax) -> ValidationResult](../skills/engine3/core/formats/validator.py#L28) | Выбрать схему по type Header и проверить документ в отдельном состоянии. |

### Класс _Validation

[_Validation](../skills/engine3/core/formats/validator.py#L38).

Один обход документа: диагностика, привязки схем и увиденные ID.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, catalog, document)](../skills/engine3/core/formats/validator.py#L45) | Инициализация экземпляра. |
| [error(self, code, message, span, related=None)](../skills/engine3/core/formats/validator.py#L51) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [run(self)](../skills/engine3/core/formats/validator.py#L54) | Проверить Header и запустить обход, если схему удалось выбрать. |
| [part(self, part: PartSyntax[PropertySyntax], schema: PartSchema, header_items=None)](../skills/engine3/core/formats/validator.py#L76) | Проверить собственные данные части, затем её свойства и детей. |
| [identity(self, part, schema, items)](../skills/engine3/core/formats/validator.py#L103) | Проверить требуемый ID и его повтор среди проверяемых частей документа. |
| [properties(self, part, schema)](../skills/engine3/core/formats/validator.py#L123) | Проверить строки и вернуть значения дискриминаторов для when детей. |
| [value(self, prop: PropertySyntax, schema: PropertySchema, owner) -> bool](../skills/engine3/core/formats/validator.py#L193) | Проверить форму/содержимое значения и собрать оформленные ссылки. |
| [condition(condition: When \| None, values: dict[str, str \| None]) -> bool \| None](../skills/engine3/core/formats/validator.py#L249) | Три результата when: True применим, False запрещён, None неизвестен. |
| [children(self, part, schema, values)](../skills/engine3/core/formats/validator.py#L260) | Сопоставить детей, проверить when, порядок и count у этого родителя. |


## core/history/__init__.py

Исходник: [skills/engine3/core/history/__init__.py](../skills/engine3/core/history/__init__.py). Разбор ответственности: [глава 18](18-history.md).

**Внутренние зависимости:** [core/history/checker.py](../skills/engine3/core/history/checker.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/history/checker.py

Исходник: [skills/engine3/core/history/checker.py](../skills/engine3/core/history/checker.py). Разбор ответственности: [глава 18](18-history.md).

**Внутренние зависимости:** [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/delta/state.py](../skills/engine3/core/delta/state.py), [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/history/__init__.py](../skills/engine3/core/history/__init__.py), [operations/authoring.py](../skills/engine3/operations/authoring.py).

### Функция version_data

[version_data(unit)](../skills/engine3/core/history/checker.py#L18)

Прямое сравнение версии без порядка независимых соседей и подписей ref.

### Класс HistoryChecker

[HistoryChecker](../skills/engine3/core/history/checker.py#L23).

Проверяет архив как DAG фич и сравнивает его ожидаемые объекты с main.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator: DocumentValidator)](../skills/engine3/core/history/checker.py#L31) | Инициализация экземпляра. |
| [check(self, main: WorkspaceView, completed: Iterable[FeatureHistory]) -> HistoryResult](../skills/engine3/core/history/checker.py#L34) | Вернуть ожидаемые живые/удалённые версии и heads либо конфликт. |

### Класс _History

[_History](../skills/engine3/core/history/checker.py#L43).

Одна проверка: граф контекста, версии по фичам и набор исторических ID.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator, main, completed)](../skills/engine3/core/history/checker.py#L46) | Инициализация экземпляра. |
| [error(self, code, message, span=None, related=None)](../skills/engine3/core/history/checker.py#L57) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [run(self)](../skills/engine3/core/history/checker.py#L61) | Проверяет Based-on DAG, воспроизводит версии, объединяет heads и сверяет результат с main. |
| [merge(self, states)](../skills/engine3/core/history/checker.py#L188) | Слить контексты по достижимости версий, без last-write-wins и дат файлов. |


## core/identifiers.py

Исходник: [skills/engine3/core/identifiers.py](../skills/engine3/core/identifiers.py). Разбор ответственности: [глава 02](02-domain.md).

**Кто импортирует модуль:** [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/formats/factory.py](../skills/engine3/core/formats/factory.py), [core/formats/validator.py](../skills/engine3/core/formats/validator.py), [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py), [core/workspace/history.py](../skills/engine3/core/workspace/history.py), [core/workspace/identity.py](../skills/engine3/core/workspace/identity.py), [operations/authoring.py](../skills/engine3/operations/authoring.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [ALPHABET](../skills/engine3/core/identifiers.py#L10) | `'0123456789abcdefghjkmnpqrstvwxyz'` |
| [_ID](../skills/engine3/core/identifiers.py#L11) | `re.compile('[0123456789abcdefghjkmnpqrstvwxyz]{16}')` |

### Функция valid_id

[valid_id(value: str) -> bool](../skills/engine3/core/identifiers.py#L14)

Проверить только форму ID; существование и уникальность здесь неизвестны.

### Функция issue_id

[issue_id(occupied: AbstractSet[str]) -> str](../skills/engine3/core/identifiers.py#L19)

Выдать случайный 80-битный ID, отсутствующий в переданном множестве.


## core/models/__init__.py

Исходник: [skills/engine3/core/models/__init__.py](../skills/engine3/core/models/__init__.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/delta.py](../skills/engine3/core/models/delta.py), [core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py), [core/models/process.py](../skills/engine3/core/models/process.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/source.py](../skills/engine3/core/models/source.py), [core/models/trees.py](../skills/engine3/core/models/trees.py), [core/models/values.py](../skills/engine3/core/models/values.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [adapters/cli.py](../skills/engine3/adapters/cli.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py), [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/delta/state.py](../skills/engine3/core/delta/state.py), [core/formats/annotations.py](../skills/engine3/core/formats/annotations.py), [core/formats/compiler.py](../skills/engine3/core/formats/compiler.py), [core/formats/factory.py](../skills/engine3/core/formats/factory.py), [core/formats/loader.py](../skills/engine3/core/formats/loader.py), [core/formats/validator.py](../skills/engine3/core/formats/validator.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [core/process/machine.py](../skills/engine3/core/process/machine.py), [core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py), [core/syntax/parser.py](../skills/engine3/core/syntax/parser.py), [core/syntax/serializer.py](../skills/engine3/core/syntax/serializer.py), [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py), [core/workspace/history.py](../skills/engine3/core/workspace/history.py), [core/workspace/identity.py](../skills/engine3/core/workspace/identity.py), [core/workspace/navigation.py](../skills/engine3/core/workspace/navigation.py), [core/workspace/queries.py](../skills/engine3/core/workspace/queries.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/loader.py](../skills/engine3/operations/loader.py), [operations/models.py](../skills/engine3/operations/models.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/models/delta.py

Исходник: [skills/engine3/core/models/delta.py](../skills/engine3/core/models/delta.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/trees.py](../skills/engine3/core/models/trees.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/process.py](../skills/engine3/core/models/process.py).

### Класс DeltaRecord

[DeltaRecord](../skills/engine3/core/models/delta.py#L15).

Одна самостоятельная операция; part сохраняет все исходные служебные поля.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/core/models/delta.py#L23) | `str` | `обязательно` |
| [change](../skills/engine3/core/models/delta.py#L24) | `ChangeKind` | `обязательно` |
| [parent_id](../skills/engine3/core/models/delta.py#L25) | `str \| None` | `обязательно` |
| [previous](../skills/engine3/core/models/delta.py#L26) | `str \| None` | `обязательно` |
| [format](../skills/engine3/core/models/delta.py#L27) | `str \| None` | `обязательно` |
| [path](../skills/engine3/core/models/delta.py#L28) | `str` | `обязательно` |
| [part](../skills/engine3/core/models/delta.py#L29) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [order](../skills/engine3/core/models/delta.py#L30) | `int` | `обязательно` |

### Класс DeltaBatch

[DeltaBatch](../skills/engine3/core/models/delta.py#L34).

Проверенная форма набора операций; размещение и версии ещё не разрешены.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [feature](../skills/engine3/core/models/delta.py#L37) | `str` | `обязательно` |
| [documents](../skills/engine3/core/models/delta.py#L38) | `tuple[DocumentInput, ...]` | `обязательно` |
| [records](../skills/engine3/core/models/delta.py#L39) | `tuple[DeltaRecord, ...]` | `обязательно` |

### Класс DeltaCompileResult

[DeltaCompileResult](../skills/engine3/core/models/delta.py#L43).

Набор записей либо batch=None при нарушении матрицы служебной формы.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [batch](../skills/engine3/core/models/delta.py#L46) | `DeltaBatch \| None` | `обязательно` |
| [diagnostics](../skills/engine3/core/models/delta.py#L47) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/delta.py#L50) | Признак успешного результата. |

### Класс BaseSnapshot

[BaseSnapshot](../skills/engine3/core/models/delta.py#L55).

Точная исходная база и полный SHA, подготовленные агентом средствами Git.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [view](../skills/engine3/core/models/delta.py#L62) | `WorkspaceView` | `обязательно` |
| [commit](../skills/engine3/core/models/delta.py#L63) | `str` | `обязательно` |

### Класс ObjectVersion

[ObjectVersion](../skills/engine3/core/models/delta.py#L67).

Собственная версия без вложенных ID: данные, тип, Parent и размещение.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/core/models/delta.py#L74) | `str` | `обязательно` |
| [format](../skills/engine3/core/models/delta.py#L75) | `str` | `обязательно` |
| [schema](../skills/engine3/core/models/delta.py#L76) | `PartSchema` | `обязательно` |
| [content](../skills/engine3/core/models/delta.py#L77) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [parent_id](../skills/engine3/core/models/delta.py#L78) | `str \| None` | `обязательно` |
| [path](../skills/engine3/core/models/delta.py#L79) | `str` | `обязательно` |
| [source](../skills/engine3/core/models/delta.py#L80) | `str \| None` | `обязательно` |
| [order](../skills/engine3/core/models/delta.py#L81) | `int` | `обязательно` |
| [deleted_by](../skills/engine3/core/models/delta.py#L82) | `str \| None` | `None` |

### Класс DeltaResult

[DeltaResult](../skills/engine3/core/models/delta.py#L86).

Отдельный проверенный результат и сохранённые исходные объекты удаления.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [workspace](../skills/engine3/core/models/delta.py#L93) | `Workspace \| None` | `обязательно` |
| [batch](../skills/engine3/core/models/delta.py#L94) | `DeltaBatch \| None` | `None` |
| [removed](../skills/engine3/core/models/delta.py#L95) | `Mapping[str, ObjectNode]` | `field(default_factory=dict)` |
| [diagnostics](../skills/engine3/core/models/delta.py#L96) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/delta.py#L99) | Признак успешного результата. |

### Класс FeatureHistory

[FeatureHistory](../skills/engine3/core/models/delta.py#L104).

Spec завершённой фичи и её архивные delta; порядок фич задаёт Based-on.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [spec](../skills/engine3/core/models/delta.py#L111) | `DocumentInput` | `обязательно` |
| [deltas](../skills/engine3/core/models/delta.py#L112) | `tuple[DocumentInput, ...]` | `()` |

### Класс HistoryResult

[HistoryResult](../skills/engine3/core/models/delta.py#L116).

Ожидаемые версии, удалённые ID и последние фичи либо диагностика конфликта.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [expected](../skills/engine3/core/models/delta.py#L123) | `Mapping[str, ObjectVersion] \| None` | `обязательно` |
| [removed](../skills/engine3/core/models/delta.py#L124) | `Mapping[str, ObjectVersion]` | `field(default_factory=dict)` |
| [heads](../skills/engine3/core/models/delta.py#L125) | `tuple[str, ...]` | `()` |
| [diagnostics](../skills/engine3/core/models/delta.py#L126) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/delta.py#L129) | Признак успешного результата. |


## core/models/diagnostics.py

Исходник: [skills/engine3/core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/source.py](../skills/engine3/core/models/source.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/delta.py](../skills/engine3/core/models/delta.py), [core/models/process.py](../skills/engine3/core/models/process.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [T](../skills/engine3/core/models/diagnostics.py#L32) | `TypeVar('T')` |

### Класс Diagnostic

[Diagnostic](../skills/engine3/core/models/diagnostics.py#L12).

Одна ошибка: стабильный код, сообщение и необязательная позиция.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [code](../skills/engine3/core/models/diagnostics.py#L20) | `str` | `обязательно` |
| [message](../skills/engine3/core/models/diagnostics.py#L21) | `str` | `обязательно` |
| [span](../skills/engine3/core/models/diagnostics.py#L22) | `Span \| None` | `обязательно` |
| [related](../skills/engine3/core/models/diagnostics.py#L23) | `tuple[Span, ...]` | `()` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__str__(self) -> str](../skills/engine3/core/models/diagnostics.py#L25) | Формирует строку с кодом, сообщением и доступной позицией исходника. |

### Класс ParseResult

[ParseResult](../skills/engine3/core/models/diagnostics.py#L36) — базы: `Generic[T]`.

AST типа T при успехе; tree=None и диагностика при ошибке разбора.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [tree](../skills/engine3/core/models/diagnostics.py#L43) | `T \| None` | `обязательно` |
| [diagnostics](../skills/engine3/core/models/diagnostics.py#L44) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/diagnostics.py#L47) | Признак успешного результата. |


## core/models/process.py

Исходник: [skills/engine3/core/models/process.py](../skills/engine3/core/models/process.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/delta.py](../skills/engine3/core/models/delta.py), [core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

### Класс Route

[Route](../skills/engine3/core/models/process.py#L13) — базы: `str, Enum`.

Маршрут полного SDD или quick.

| Элемент | Значение |
|---|---|
| [FULL](../skills/engine3/core/models/process.py#L14) | `'full'` |
| [QUICK](../skills/engine3/core/models/process.py#L15) | `'quick'` |

### Класс Stage

[Stage](../skills/engine3/core/models/process.py#L18) — базы: `str, Enum`.

Состояние жизненного цикла spec.

| Элемент | Значение |
|---|---|
| [DRAFT](../skills/engine3/core/models/process.py#L19) | `'DRAFT'` |
| [SPEC_APPROVED](../skills/engine3/core/models/process.py#L20) | `'SPEC_APPROVED'` |
| [PLAN_APPROVED](../skills/engine3/core/models/process.py#L21) | `'PLAN_APPROVED'` |
| [IMPLEMENTED](../skills/engine3/core/models/process.py#L22) | `'IMPLEMENTED'` |
| [CLOSED](../skills/engine3/core/models/process.py#L23) | `'CLOSED'` |

### Класс Event

[Event](../skills/engine3/core/models/process.py#L26) — базы: `str, Enum`.

Явное событие, разрешаемое центральной таблицей.

| Элемент | Значение |
|---|---|
| [APPROVE_SPEC](../skills/engine3/core/models/process.py#L27) | `'approve-spec'` |
| [APPROVE_PLAN](../skills/engine3/core/models/process.py#L28) | `'approve-plan'` |
| [COMPLETE](../skills/engine3/core/models/process.py#L29) | `'complete'` |
| [CLOSE](../skills/engine3/core/models/process.py#L30) | `'close'` |
| [REVISE_SPEC](../skills/engine3/core/models/process.py#L31) | `'revise-spec'` |
| [REVISE_PLAN](../skills/engine3/core/models/process.py#L32) | `'revise-plan'` |
| [REVISE_IMPLEMENTATION](../skills/engine3/core/models/process.py#L33) | `'revise-implementation'` |
| [EXPAND](../skills/engine3/core/models/process.py#L34) | `'expand'` |

### Класс ReopenContext

[ReopenContext](../skills/engine3/core/models/process.py#L38).

Заявление агента об исключении для конфликта интеграции до принятия PR.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [integration_conflict](../skills/engine3/core/models/process.py#L41) | `bool` | `обязательно` |
| [pr_accepted](../skills/engine3/core/models/process.py#L42) | `bool` | `обязательно` |

### Класс TransitionRequest

[TransitionRequest](../skills/engine3/core/models/process.py#L46).

Подтверждение относится только к этому событию для текущих материалов.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [event](../skills/engine3/core/models/process.py#L49) | `Event` | `обязательно` |
| [confirmed](../skills/engine3/core/models/process.py#L50) | `bool` | `False` |
| [reopen](../skills/engine3/core/models/process.py#L51) | `ReopenContext \| None` | `None` |

### Класс StageEvidence

[StageEvidence](../skills/engine3/core/models/process.py#L55).

Документы знаний main без spec; completed содержит spec и архивные delta.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [main](../skills/engine3/core/models/process.py#L63) | `tuple[DocumentInput, ...]` | `()` |
| [completed](../skills/engine3/core/models/process.py#L64) | `tuple[FeatureHistory, ...]` | `()` |
| [delta](../skills/engine3/core/models/process.py#L65) | `tuple[DocumentInput, ...]` | `()` |
| [base](../skills/engine3/core/models/process.py#L66) | `BaseSnapshot \| None` | `None` |
| [plan](../skills/engine3/core/models/process.py#L67) | `DocumentInput \| None` | `None` |
| [testrun](../skills/engine3/core/models/process.py#L68) | `DocumentInput \| None` | `None` |

### Класс PreparedTransition

[PreparedTransition](../skills/engine3/core/models/process.py#L72).

Проверенный проект перехода, а не выполненное закрытие/архивирование.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [feature](../skills/engine3/core/models/process.py#L80) | `str` | `обязательно` |
| [request](../skills/engine3/core/models/process.py#L81) | `TransitionRequest` | `обязательно` |
| [before](../skills/engine3/core/models/process.py#L82) | `Stage` | `обязательно` |
| [after](../skills/engine3/core/models/process.py#L83) | `Stage` | `обязательно` |
| [route](../skills/engine3/core/models/process.py#L84) | `Route` | `обязательно` |
| [spec](../skills/engine3/core/models/process.py#L85) | `DocumentInput` | `обязательно` |
| [action](../skills/engine3/core/models/process.py#L86) | `str` | `обязательно` |
| [view](../skills/engine3/core/models/process.py#L87) | `WorkspaceView \| None` | `None` |
| [batch](../skills/engine3/core/models/process.py#L88) | `DeltaBatch \| None` | `None` |

### Класс TransitionResult

[TransitionResult](../skills/engine3/core/models/process.py#L92).

Структура данных подсистемы; поля определяют передаваемый контракт.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [transition](../skills/engine3/core/models/process.py#L93) | `PreparedTransition \| None` | `обязательно` |
| [diagnostics](../skills/engine3/core/models/process.py#L94) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/process.py#L97) | Признак успешного результата. |


## core/models/schemas.py

Исходник: [skills/engine3/core/models/schemas.py](../skills/engine3/core/models/schemas.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py), [core/models/source.py](../skills/engine3/core/models/source.py), [core/models/trees.py](../skills/engine3/core/models/trees.py), [core/models/values.py](../skills/engine3/core/models/values.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/delta.py](../skills/engine3/core/models/delta.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [ValueType](../skills/engine3/core/models/schemas.py#L81) | `TextType \| EnumType \| ReferenceType \| ReferenceListType` |
| [BodyRule](../skills/engine3/core/models/schemas.py#L82) | `Literal['none', 'optional', 'required']` |

### Класс Cardinality

[Cardinality](../skills/engine3/core/models/schemas.py#L15).

Проверенный count: минимальное/максимальное число строк или частей.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [minimum](../skills/engine3/core/models/schemas.py#L22) | `int` | `обязательно` |
| [maximum](../skills/engine3/core/models/schemas.py#L23) | `int \| None` | `обязательно` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [allows(self, count: int) -> bool](../skills/engine3/core/models/schemas.py#L25) | Проверяет попадание количества в допустимый диапазон. |
| [__str__(self) -> str](../skills/engine3/core/models/schemas.py#L28) | Возвращает текстовое обозначение кратности. |

### Класс TextType

[TextType](../skills/engine3/core/models/schemas.py#L35).

Семантический тип: одна StringSyntax с непустым однострочным текстом.

### Класс EnumType

[EnumType](../skills/engine3/core/models/schemas.py#L42).

Разрешённый enum с владельцем-форматом и допустимыми символами.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [owner](../skills/engine3/core/models/schemas.py#L49) | `str` | `обязательно` |
| [name](../skills/engine3/core/models/schemas.py#L50) | `str` | `обязательно` |
| [members](../skills/engine3/core/models/schemas.py#L51) | `tuple[str, ...]` | `обязательно` |
| [span](../skills/engine3/core/models/schemas.py#L52) | `Span \| None` | `None` |

### Класс ReferenceTarget

[ReferenceTarget](../skills/engine3/core/models/schemas.py#L56).

Разрешённое ограничение цели: весь format либо часть format.Label.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [format](../skills/engine3/core/models/schemas.py#L62) | `str` | `обязательно` |
| [part](../skills/engine3/core/models/schemas.py#L63) | `str \| None` | `None` |
| [span](../skills/engine3/core/models/schemas.py#L64) | `Span \| None` | `None` |

### Класс ReferenceType

[ReferenceType](../skills/engine3/core/models/schemas.py#L68).

Тип одной ссылки; targets — альтернативные допустимые типы её цели.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [targets](../skills/engine3/core/models/schemas.py#L71) | `tuple[ReferenceTarget, ...]` | `обязательно` |

### Класс ReferenceListType

[ReferenceListType](../skills/engine3/core/models/schemas.py#L75).

Тип непустой последовательности ссылок с общим ограничением целей.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [reference](../skills/engine3/core/models/schemas.py#L78) | `ReferenceType` | `обязательно` |

### Класс When

[When](../skills/engine3/core/models/schemas.py#L86).

Условие с проверенным именем enum-свойства и его альтернативами.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [property](../skills/engine3/core/models/schemas.py#L93) | `str` | `обязательно` |
| [alternatives](../skills/engine3/core/models/schemas.py#L94) | `tuple[str, ...]` | `обязательно` |
| [span](../skills/engine3/core/models/schemas.py#L95) | `Span \| None` | `None` |
| [property_span](../skills/engine3/core/models/schemas.py#L96) | `Span \| None` | `None` |

### Класс PropertySchema

[PropertySchema](../skills/engine3/core/models/schemas.py#L100).

Проверенное объявление одной строки свойства и её применимости.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/schemas.py#L103) | `str` | `обязательно` |
| [value_type](../skills/engine3/core/models/schemas.py#L104) | `ValueType` | `обязательно` |
| [count](../skills/engine3/core/models/schemas.py#L105) | `Cardinality` | `обязательно` |
| [when](../skills/engine3/core/models/schemas.py#L106) | `When \| None` | `None` |
| [span](../skills/engine3/core/models/schemas.py#L107) | `Span \| None` | `None` |

### Класс PartSchema

[PartSchema](../skills/engine3/core/models/schemas.py#L111).

Проверенное объявление части, общее для валидации и создания.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [label](../skills/engine3/core/models/schemas.py#L120) | `str` | `обязательно` |
| [title](../skills/engine3/core/models/schemas.py#L121) | `str \| None` | `обязательно` |
| [level](../skills/engine3/core/models/schemas.py#L122) | `int` | `обязательно` |
| [identifiable](../skills/engine3/core/models/schemas.py#L123) | `bool` | `обязательно` |
| [count](../skills/engine3/core/models/schemas.py#L124) | `Cardinality` | `обязательно` |
| [body](../skills/engine3/core/models/schemas.py#L125) | `BodyRule` | `обязательно` |
| [properties](../skills/engine3/core/models/schemas.py#L126) | `tuple[PropertySchema, ...]` | `()` |
| [children](../skills/engine3/core/models/schemas.py#L127) | `tuple[PartSchema, ...]` | `()` |
| [when](../skills/engine3/core/models/schemas.py#L128) | `When \| None` | `None` |
| [span](../skills/engine3/core/models/schemas.py#L129) | `Span \| None` | `None` |
| [title_span](../skills/engine3/core/models/schemas.py#L130) | `Span \| None` | `None` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [walk(self) -> Iterator[PartSchema]](../skills/engine3/core/models/schemas.py#L132) | Обойти объявления в глубину, сначала сам узел, затем его детей. |

### Класс Schema

[Schema](../skills/engine3/core/models/schemas.py#L140).

Скомпилированный формат: имя, единственный корень и локальные enum.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/schemas.py#L143) | `str` | `обязательно` |
| [root](../skills/engine3/core/models/schemas.py#L144) | `PartSchema` | `обязательно` |
| [enums](../skills/engine3/core/models/schemas.py#L145) | `dict[str, EnumType]` | `field(default_factory=dict)` |
| [span](../skills/engine3/core/models/schemas.py#L146) | `Span \| None` | `None` |

### Класс SchemaCatalog

[SchemaCatalog](../skills/engine3/core/models/schemas.py#L150).

Набор совместно скомпилированных форматов по их именам type.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [schemas](../skills/engine3/core/models/schemas.py#L157) | `dict[str, Schema]` | `обязательно` |

### Класс CompileResult

[CompileResult](../skills/engine3/core/models/schemas.py#L161).

Весь проверенный каталог при успехе либо catalog=None с ошибками.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [catalog](../skills/engine3/core/models/schemas.py#L164) | `SchemaCatalog \| None` | `обязательно` |
| [diagnostics](../skills/engine3/core/models/schemas.py#L165) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/schemas.py#L168) | Признак успешного результата. |

### Класс PartBinding

[PartBinding](../skills/engine3/core/models/schemas.py#L173).

Привязка исходной части к выбранному объявлению без изменения AST.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [part](../skills/engine3/core/models/schemas.py#L176) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [schema](../skills/engine3/core/models/schemas.py#L177) | `PartSchema` | `обязательно` |

### Класс PendingReference

[PendingReference](../skills/engine3/core/models/schemas.py#L181).

Корректно оформленная ссылка для разрешения в Workspace.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [value](../skills/engine3/core/models/schemas.py#L189) | `ReferenceSyntax` | `обязательно` |
| [expected_type](../skills/engine3/core/models/schemas.py#L190) | `ReferenceType` | `обязательно` |
| [owner](../skills/engine3/core/models/schemas.py#L191) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [property](../skills/engine3/core/models/schemas.py#L192) | `PropertySyntax` | `обязательно` |

### Класс ValidationResult

[ValidationResult](../skills/engine3/core/models/schemas.py#L196).

Диагностика и найденные привязки/ссылки одного исходного документа.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [document](../skills/engine3/core/models/schemas.py#L203) | `DocumentSyntax` | `обязательно` |
| [bindings](../skills/engine3/core/models/schemas.py#L204) | `list[PartBinding]` | `field(default_factory=list)` |
| [references](../skills/engine3/core/models/schemas.py#L205) | `list[PendingReference]` | `field(default_factory=list)` |
| [diagnostics](../skills/engine3/core/models/schemas.py#L206) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/schemas.py#L209) | Признак успешного результата. |

### Класс PartInput

[PartInput](../skills/engine3/core/models/schemas.py#L214).

Данные создания части по метке объявления, без готового ID.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [label](../skills/engine3/core/models/schemas.py#L226) | `str` | `обязательно` |
| [title](../skills/engine3/core/models/schemas.py#L227) | `str \| None` | `None` |
| [properties](../skills/engine3/core/models/schemas.py#L228) | `dict[str, ValueSyntax]` | `field(default_factory=dict)` |
| [body](../skills/engine3/core/models/schemas.py#L229) | `str` | `''` |
| [children](../skills/engine3/core/models/schemas.py#L230) | `list[PartInput]` | `field(default_factory=list)` |

### Класс CreationResult

[CreationResult](../skills/engine3/core/models/schemas.py#L234).

Готовый проверенный AST и новые ID либо document=None, ids=().

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [document](../skills/engine3/core/models/schemas.py#L240) | `DocumentSyntax \| None` | `обязательно` |
| [ids](../skills/engine3/core/models/schemas.py#L241) | `tuple[str, ...]` | `()` |
| [diagnostics](../skills/engine3/core/models/schemas.py#L242) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/schemas.py#L245) | Признак успешного результата. |


## core/models/source.py

Исходник: [skills/engine3/core/models/source.py](../skills/engine3/core/models/source.py). Разбор ответственности: [глава 09](09-models.md).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/trees.py](../skills/engine3/core/models/trees.py), [core/models/values.py](../skills/engine3/core/models/values.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

### Класс Source

[Source](../skills/engine3/core/models/source.py#L11).

Исходный текст и его оформление, без чтения файла и нормализации строк.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/source.py#L19) | `str` | `обязательно` |
| [text](../skills/engine3/core/models/source.py#L20) | `str` | `обязательно` |
| [bom](../skills/engine3/core/models/source.py#L21) | `bool` | `False` |
| [line_starts](../skills/engine3/core/models/source.py#L22) | `tuple[int, ...]` | `field(init=False, repr=False)` |
| [newline](../skills/engine3/core/models/source.py#L23) | `str` | `field(init=False)` |
| [final_newline](../skills/engine3/core/models/source.py#L24) | `bool` | `field(init=False)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__post_init__(self) -> None](../skills/engine3/core/models/source.py#L26) | Отделяет BOM, индексирует начала строк и запоминает оформление переводов строк. |
| [__deepcopy__(self, memo)](../skills/engine3/core/models/source.py#L37) | Не копировать неизменяемый исходник при построении отдельного AST результата. |
| [from_bytes(cls, name: str, data: bytes) -> Source](../skills/engine3/core/models/source.py#L42) | Декодировать UTF-8; неверная кодировка вызывает UnicodeDecodeError. |
| [location(self, offset: int) -> tuple[int, int]](../skills/engine3/core/models/source.py#L46) | Получить (строку, столбец) с единицы; offset может указывать на EOF. |
| [span(self, start: int=0, end: int \| None=None) -> Span](../skills/engine3/core/models/source.py#L53) | Создать диапазон [start, end); по умолчанию охватить весь источник. |

### Класс Span

[Span](../skills/engine3/core/models/source.py#L59).

Полуоткрытый диапазон исходника с абсолютными смещениями.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [source](../skills/engine3/core/models/source.py#L67) | `Source` | `обязательно` |
| [start](../skills/engine3/core/models/source.py#L68) | `int` | `обязательно` |
| [end](../skills/engine3/core/models/source.py#L69) | `int` | `обязательно` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__post_init__(self) -> None](../skills/engine3/core/models/source.py#L71) | Проверяет границы полуоткрытого диапазона внутри Source. |
| [__deepcopy__(self, memo)](../skills/engine3/core/models/source.py#L75) | Сохранить связь с тем же исходником при копировании изменяемых узлов дерева. |
| [text(self) -> str](../skills/engine3/core/models/source.py#L80) | Возвращает исходную подстроку диапазона. |
| [location(self) -> tuple[int, int]](../skills/engine3/core/models/source.py#L84) | Координаты начала диапазона в полном исходнике. |

### Функция source_span

[source_span(source: Source | Span) -> Span](../skills/engine3/core/models/source.py#L89)

Привести полный источник и уже выделенный фрагмент к одному входу.


## core/models/trees.py

Исходник: [skills/engine3/core/models/trees.py](../skills/engine3/core/models/trees.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/source.py](../skills/engine3/core/models/source.py), [core/models/values.py](../skills/engine3/core/models/values.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/delta.py](../skills/engine3/core/models/delta.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [TypeExpressionSyntax](../skills/engine3/core/models/trees.py#L96) | `NamedTypeSyntax \| RefTypeSyntax \| ListTypeSyntax` |
| [P](../skills/engine3/core/models/trees.py#L121) | `TypeVar('P')` |

### Класс TextSyntax

[TextSyntax](../skills/engine3/core/models/trees.py#L13).

Текст заголовка или необработанный Markdown-фрагмент тела.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [text](../skills/engine3/core/models/trees.py#L20) | `str` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L21) | `Span \| None` | `None` |

### Класс CodeBlockSyntax

[CodeBlockSyntax](../skills/engine3/core/models/trees.py#L25).

Буквальный ограждённый блок кода, не разбираемый как структура.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [raw](../skills/engine3/core/models/trees.py#L35) | `str` | `обязательно` |
| [info](../skills/engine3/core/models/trees.py#L36) | `str` | `обязательно` |
| [marker](../skills/engine3/core/models/trees.py#L37) | `str` | `обязательно` |
| [length](../skills/engine3/core/models/trees.py#L38) | `int` | `обязательно` |
| [content](../skills/engine3/core/models/trees.py#L39) | `str` | `обязательно` |
| [closed](../skills/engine3/core/models/trees.py#L40) | `bool` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L41) | `Span \| None` | `None` |
| [content_span](../skills/engine3/core/models/trees.py#L42) | `Span \| None` | `None` |
| [opening_span](../skills/engine3/core/models/trees.py#L43) | `Span \| None` | `None` |
| [closing_span](../skills/engine3/core/models/trees.py#L44) | `Span \| None` | `None` |

### Класс PropertySyntax

[PropertySyntax](../skills/engine3/core/models/trees.py#L48).

Строка свойства экземпляра: имя, последовательность значений, аннотация.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/trees.py#L51) | `SymbolSyntax` | `обязательно` |
| [value](../skills/engine3/core/models/trees.py#L52) | `ValueSyntax` | `обязательно` |
| [annotation](../skills/engine3/core/models/trees.py#L53) | `AnnotationSyntax \| None` | `None` |
| [span](../skills/engine3/core/models/trees.py#L54) | `Span \| None` | `None` |

### Класс QualifiedNameSyntax

[QualifiedNameSyntax](../skills/engine3/core/models/trees.py#L58).

Имя типа или цели из одного/двух символов: kind, plan.Task.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [parts](../skills/engine3/core/models/trees.py#L61) | `list[SymbolSyntax]` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L62) | `Span \| None` | `None` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [text(self) -> str](../skills/engine3/core/models/trees.py#L65) | Собирает полное имя из синтаксических сегментов. |

### Класс NamedTypeSyntax

[NamedTypeSyntax](../skills/engine3/core/models/trees.py#L70).

Ссылка на имя типа: text, локальный enum или format.enum.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/trees.py#L76) | `QualifiedNameSyntax` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L77) | `Span \| None` | `None` |

### Класс RefTypeSyntax

[RefTypeSyntax](../skills/engine3/core/models/trees.py#L81).

Выражение ref(spec, contract.Element) с альтернативными типами целей.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [targets](../skills/engine3/core/models/trees.py#L84) | `list[QualifiedNameSyntax]` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L85) | `Span \| None` | `None` |

### Класс ListTypeSyntax

[ListTypeSyntax](../skills/engine3/core/models/trees.py#L89).

Выражение list(ref(...)); другие вложенные типы грамматика не разрешает.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [item](../skills/engine3/core/models/trees.py#L92) | `RefTypeSyntax` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L93) | `Span \| None` | `None` |

### Класс PropertyDeclarationSyntax

[PropertyDeclarationSyntax](../skills/engine3/core/models/trees.py#L100).

Строка объявления свойства: вместо значения хранит выражение типа.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/trees.py#L103) | `SymbolSyntax` | `обязательно` |
| [type_expr](../skills/engine3/core/models/trees.py#L104) | `TypeExpressionSyntax` | `обязательно` |
| [annotation](../skills/engine3/core/models/trees.py#L105) | `AnnotationSyntax \| None` | `None` |
| [span](../skills/engine3/core/models/trees.py#L106) | `Span \| None` | `None` |

### Класс EnumDeclarationSyntax

[EnumDeclarationSyntax](../skills/engine3/core/models/trees.py#L110).

Именованный enum перед заголовками; члены по грамматике только SYMBOL.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/trees.py#L116) | `SymbolSyntax` | `обязательно` |
| [members](../skills/engine3/core/models/trees.py#L117) | `list[SymbolSyntax]` | `обязательно` |
| [span](../skills/engine3/core/models/trees.py#L118) | `Span \| None` | `None` |

### Класс PartSyntax

[PartSyntax](../skills/engine3/core/models/trees.py#L125) — базы: `Generic[P]`.

Узел физического дерева заголовков с собственными данными и детьми.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [level](../skills/engine3/core/models/trees.py#L135) | `int` | `обязательно` |
| [title](../skills/engine3/core/models/trees.py#L136) | `TextSyntax` | `обязательно` |
| [annotation](../skills/engine3/core/models/trees.py#L137) | `AnnotationSyntax \| None` | `None` |
| [properties](../skills/engine3/core/models/trees.py#L138) | `list[P]` | `field(default_factory=list)` |
| [body](../skills/engine3/core/models/trees.py#L139) | `list[TextSyntax \| CodeBlockSyntax]` | `field(default_factory=list)` |
| [children](../skills/engine3/core/models/trees.py#L140) | `list[PartSyntax[P]]` | `field(default_factory=list)` |
| [span](../skills/engine3/core/models/trees.py#L141) | `Span \| None` | `None` |

### Класс DocumentSyntax

[DocumentSyntax](../skills/engine3/core/models/trees.py#L145).

Синтаксический документ, включая delta с несколькими корнями.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [source](../skills/engine3/core/models/trees.py#L152) | `Source \| None` | `None` |
| [parts](../skills/engine3/core/models/trees.py#L153) | `list[PartSyntax[PropertySyntax]]` | `field(default_factory=list)` |
| [span](../skills/engine3/core/models/trees.py#L154) | `Span \| None` | `None` |

### Класс FormatSyntax

[FormatSyntax](../skills/engine3/core/models/trees.py#L158).

AST декларации: {type=...}, именованные enum и дерево объявлений.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [header](../skills/engine3/core/models/trees.py#L165) | `AnnotationSyntax` | `обязательно` |
| [source](../skills/engine3/core/models/trees.py#L166) | `Source \| None` | `None` |
| [enums](../skills/engine3/core/models/trees.py#L167) | `list[EnumDeclarationSyntax]` | `field(default_factory=list)` |
| [parts](../skills/engine3/core/models/trees.py#L168) | `list[PartSyntax[PropertyDeclarationSyntax]]` | `field(default_factory=list)` |
| [span](../skills/engine3/core/models/trees.py#L169) | `Span \| None` | `None` |


## core/models/values.py

Исходник: [skills/engine3/core/models/values.py](../skills/engine3/core/models/values.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/source.py](../skills/engine3/core/models/source.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/trees.py](../skills/engine3/core/models/trees.py), [core/models/workspace.py](../skills/engine3/core/models/workspace.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [AtomSyntax](../skills/engine3/core/models/values.py#L73) | `SymbolSyntax \| StringSyntax \| ReferenceSyntax` |
| [AnnotationValueSyntax](../skills/engine3/core/models/values.py#L74) | `SymbolSyntax \| StringSyntax \| CountSyntax \| ConditionSyntax` |

### Класс SymbolSyntax

[SymbolSyntax](../skills/engine3/core/models/values.py#L16).

Символ без кавычек: имя, член enum или значение вроде body=required.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [text](../skills/engine3/core/models/values.py#L19) | `str` | `обязательно` |
| [span](../skills/engine3/core/models/values.py#L20) | `Span \| None` | `None` |

### Класс StringSyntax

[StringSyntax](../skills/engine3/core/models/values.py#L24).

Декодированная строка из двойных кавычек; span хранит исходную запись.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [text](../skills/engine3/core/models/values.py#L27) | `str` | `обязательно` |
| [span](../skills/engine3/core/models/values.py#L28) | `Span \| None` | `None` |

### Класс ReferenceSyntax

[ReferenceSyntax](../skills/engine3/core/models/values.py#L32).

Разобранная ссылка [подпись](ref:ID), ещё не связанная с объектом.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [label](../skills/engine3/core/models/values.py#L39) | `str` | `обязательно` |
| [target](../skills/engine3/core/models/values.py#L40) | `str` | `обязательно` |
| [span](../skills/engine3/core/models/values.py#L41) | `Span \| None` | `None` |
| [label_span](../skills/engine3/core/models/values.py#L42) | `Span \| None` | `None` |
| [target_span](../skills/engine3/core/models/values.py#L43) | `Span \| None` | `None` |

### Класс CountSyntax

[CountSyntax](../skills/engine3/core/models/values.py#L47).

Синтаксическое число или диапазон, независимо от имени параметра.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [minimum](../skills/engine3/core/models/values.py#L54) | `int` | `обязательно` |
| [maximum](../skills/engine3/core/models/values.py#L55) | `int \| None` | `обязательно` |
| [span](../skills/engine3/core/models/values.py#L56) | `Span \| None` | `None` |
| [minimum_span](../skills/engine3/core/models/values.py#L57) | `Span \| None` | `None` |
| [maximum_span](../skills/engine3/core/models/values.py#L58) | `Span \| None` | `None` |

### Класс ConditionSyntax

[ConditionSyntax](../skills/engine3/core/models/values.py#L62).

Условие вида Type:operation|event как имя свойства и альтернативы.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [property](../skills/engine3/core/models/values.py#L68) | `SymbolSyntax` | `обязательно` |
| [alternatives](../skills/engine3/core/models/values.py#L69) | `list[SymbolSyntax]` | `обязательно` |
| [span](../skills/engine3/core/models/values.py#L70) | `Span \| None` | `None` |

### Класс ValueSyntax

[ValueSyntax](../skills/engine3/core/models/values.py#L78).

Непустая по грамматике последовательность атомов через запятую.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [items](../skills/engine3/core/models/values.py#L85) | `list[AtomSyntax]` | `обязательно` |
| [span](../skills/engine3/core/models/values.py#L86) | `Span \| None` | `None` |

### Класс AnnotationItemSyntax

[AnnotationItemSyntax](../skills/engine3/core/models/values.py#L90).

Элемент аннотации: имя со значением либо флаг при value=None.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/values.py#L97) | `SymbolSyntax` | `обязательно` |
| [value](../skills/engine3/core/models/values.py#L98) | `AnnotationValueSyntax \| None` | `None` |
| [span](../skills/engine3/core/models/values.py#L99) | `Span \| None` | `None` |

### Класс AnnotationSyntax

[AnnotationSyntax](../skills/engine3/core/models/values.py#L103).

Упорядоченные элементы {...}; повторы не теряются при разборе.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [items](../skills/engine3/core/models/values.py#L106) | `list[AnnotationItemSyntax]` | `field(default_factory=list)` |
| [span](../skills/engine3/core/models/values.py#L107) | `Span \| None` | `None` |


## core/models/workspace.py

Исходник: [skills/engine3/core/models/workspace.py](../skills/engine3/core/models/workspace.py). Разбор ответственности: [глава 09](09-models.md).

**Внутренние зависимости:** [core/models/diagnostics.py](../skills/engine3/core/models/diagnostics.py), [core/models/schemas.py](../skills/engine3/core/models/schemas.py), [core/models/source.py](../skills/engine3/core/models/source.py), [core/models/trees.py](../skills/engine3/core/models/trees.py), [core/models/values.py](../skills/engine3/core/models/values.py).

**Кто импортирует модуль:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/models/delta.py](../skills/engine3/core/models/delta.py), [core/models/process.py](../skills/engine3/core/models/process.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [Direction](../skills/engine3/core/models/workspace.py#L15) | `Literal['outgoing', 'incoming', 'both']` |
| [ChangeKind](../skills/engine3/core/models/workspace.py#L16) | `Literal['ADDED', 'MODIFIED', 'MOVE', 'REMOVED']` |

### Класс DocumentInput

[DocumentInput](../skills/engine3/core/models/workspace.py#L20).

Полное дерево и логическое расположение; path не открывается как файл.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [path](../skills/engine3/core/models/workspace.py#L30) | `str` | `обязательно` |
| [tree](../skills/engine3/core/models/workspace.py#L31) | `DocumentSyntax` | `обязательно` |
| [origins](../skills/engine3/core/models/workspace.py#L34) | `Mapping[str, PartSyntax[PropertySyntax]]` | `field(default_factory=dict)` |

### Класс IdentityDeclaration

[IdentityDeclaration](../skills/engine3/core/models/workspace.py#L38).

Свидетельство истории для индекса идентичности, а не команда применения delta.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/core/models/workspace.py#L47) | `str` | `обязательно` |
| [change](../skills/engine3/core/models/workspace.py#L48) | `ChangeKind` | `обязательно` |
| [feature](../skills/engine3/core/models/workspace.py#L49) | `str` | `обязательно` |
| [previous](../skills/engine3/core/models/workspace.py#L50) | `str \| None` | `None` |
| [path](../skills/engine3/core/models/workspace.py#L51) | `str` | `''` |
| [span](../skills/engine3/core/models/workspace.py#L52) | `Span \| None` | `None` |

### Класс HistoryInput

[HistoryInput](../skills/engine3/core/models/workspace.py#L56).

Разобранная активная/архивная delta и ID содержащей её фичи.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [feature](../skills/engine3/core/models/workspace.py#L64) | `str` | `обязательно` |
| [document](../skills/engine3/core/models/workspace.py#L65) | `DocumentInput` | `обязательно` |

### Класс WorkspaceDocument

[WorkspaceDocument](../skills/engine3/core/models/workspace.py#L69).

Полный документ с результатом проверки по схеме и его явным форматом.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [path](../skills/engine3/core/models/workspace.py#L72) | `str` | `обязательно` |
| [tree](../skills/engine3/core/models/workspace.py#L73) | `DocumentSyntax` | `обязательно` |
| [format](../skills/engine3/core/models/workspace.py#L74) | `str` | `обязательно` |
| [validation](../skills/engine3/core/models/workspace.py#L75) | `ValidationResult` | `обязательно` |
| [origins](../skills/engine3/core/models/workspace.py#L76) | `Mapping[str, PartSyntax[PropertySyntax]]` | `field(default_factory=dict)` |

### Класс ObjectNode

[ObjectNode](../skills/engine3/core/models/workspace.py#L80).

Адресуемый узел, ссылающийся на исходные дерево и объявление схемы.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/core/models/workspace.py#L89) | `str` | `обязательно` |
| [document](../skills/engine3/core/models/workspace.py#L90) | `WorkspaceDocument` | `обязательно` |
| [part](../skills/engine3/core/models/workspace.py#L91) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [schema](../skills/engine3/core/models/workspace.py#L92) | `PartSchema` | `обязательно` |
| [parent_id](../skills/engine3/core/models/workspace.py#L93) | `str \| None` | `обязательно` |
| [heading_path](../skills/engine3/core/models/workspace.py#L94) | `tuple[str, ...]` | `обязательно` |
| [source](../skills/engine3/core/models/workspace.py#L95) | `str \| None` | `обязательно` |
| [origin](../skills/engine3/core/models/workspace.py#L96) | `PartSyntax[PropertySyntax] \| None` | `None` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [is_document(self) -> bool](../skills/engine3/core/models/workspace.py#L99) | Проверяет, является ли объект корнем документа. |
| [title(self) -> str](../skills/engine3/core/models/workspace.py#L103) | Возвращает текст заголовка объекта. |
| [format(self) -> str](../skills/engine3/core/models/workspace.py#L107) | Возвращает имя скомпилированного формата объекта. |

### Класс Relation

[Relation](../skills/engine3/core/models/workspace.py#L112).

Направленная связь ссылочного свойства с точным контекстом использования.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [source](../skills/engine3/core/models/workspace.py#L120) | `ObjectNode` | `обязательно` |
| [target](../skills/engine3/core/models/workspace.py#L121) | `ObjectNode` | `обязательно` |
| [owner](../skills/engine3/core/models/workspace.py#L122) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [schema](../skills/engine3/core/models/workspace.py#L123) | `PartSchema` | `обязательно` |
| [property](../skills/engine3/core/models/workspace.py#L124) | `PropertySyntax` | `обязательно` |
| [value](../skills/engine3/core/models/workspace.py#L125) | `ReferenceSyntax` | `обязательно` |
| [target_removed](../skills/engine3/core/models/workspace.py#L126) | `bool` | `False` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [property_key(self) -> str](../skills/engine3/core/models/workspace.py#L129) | Возвращает ключ свойства, породившего связь. |

### Класс NavigationLink

[NavigationLink](../skills/engine3/core/models/workspace.py#L134).

Навигационная doc-ссылка тела: проверяется, но не создаёт ребро графа.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [label](../skills/engine3/core/models/workspace.py#L137) | `str` | `обязательно` |
| [target_id](../skills/engine3/core/models/workspace.py#L138) | `str` | `обязательно` |
| [owner](../skills/engine3/core/models/workspace.py#L139) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [span](../skills/engine3/core/models/workspace.py#L140) | `Span \| None` | `None` |

### Класс ReferenceLabelUpdate

[ReferenceLabelUpdate](../skills/engine3/core/models/workspace.py#L144).

Обнаруженная устаревшая подпись ref; чтение не изменяет саму ссылку.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [relation](../skills/engine3/core/models/workspace.py#L147) | `Relation` | `обязательно` |
| [expected](../skills/engine3/core/models/workspace.py#L148) | `str` | `обязательно` |

### Класс IdIndex

[IdIndex](../skills/engine3/core/models/workspace.py#L152).

Объявления ID и версии из всех состояний и переданной истории.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [occurrences](../skills/engine3/core/models/workspace.py#L160) | `Mapping[str, tuple[ObjectNode, ...]]` | `обязательно` |
| [declarations](../skills/engine3/core/models/workspace.py#L161) | `Mapping[str, tuple[IdentityDeclaration, ...]]` | `обязательно` |
| [occupied_ids](../skills/engine3/core/models/workspace.py#L162) | `frozenset[str]` | `обязательно` |

### Класс WorkspaceView

[WorkspaceView](../skills/engine3/core/models/workspace.py#L166).

Одно полное состояние: main либо материализованный результат фичи.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [name](../skills/engine3/core/models/workspace.py#L175) | `str` | `обязательно` |
| [documents](../skills/engine3/core/models/workspace.py#L176) | `tuple[WorkspaceDocument, ...]` | `обязательно` |
| [objects](../skills/engine3/core/models/workspace.py#L177) | `Mapping[str, ObjectNode]` | `обязательно` |
| [relations](../skills/engine3/core/models/workspace.py#L178) | `tuple[Relation, ...]` | `обязательно` |
| [outgoing](../skills/engine3/core/models/workspace.py#L179) | `Mapping[str, tuple[Relation, ...]]` | `обязательно` |
| [incoming](../skills/engine3/core/models/workspace.py#L180) | `Mapping[str, tuple[Relation, ...]]` | `обязательно` |
| [navigation](../skills/engine3/core/models/workspace.py#L181) | `tuple[NavigationLink, ...]` | `обязательно` |
| [label_updates](../skills/engine3/core/models/workspace.py#L182) | `tuple[ReferenceLabelUpdate, ...]` | `обязательно` |
| [removed](../skills/engine3/core/models/workspace.py#L183) | `Mapping[str, ObjectNode]` | `field(default_factory=dict)` |

### Класс Workspace

[Workspace](../skills/engine3/core/models/workspace.py#L187).

Схемы, явно разделённые состояния и общий индекс занятых ID в памяти.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [catalog](../skills/engine3/core/models/workspace.py#L194) | `SchemaCatalog` | `обязательно` |
| [views](../skills/engine3/core/models/workspace.py#L195) | `Mapping[str, WorkspaceView]` | `обязательно` |
| [ids](../skills/engine3/core/models/workspace.py#L196) | `IdIndex` | `обязательно` |
| [history](../skills/engine3/core/models/workspace.py#L197) | `tuple[HistoryInput, ...]` | `()` |

### Класс WorkspaceResult

[WorkspaceResult](../skills/engine3/core/models/workspace.py#L201).

Проверенный Workspace либо workspace=None; частичные индексы не публикуются.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [workspace](../skills/engine3/core/models/workspace.py#L204) | `Workspace \| None` | `обязательно` |
| [diagnostics](../skills/engine3/core/models/workspace.py#L205) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/models/workspace.py#L208) | Признак успешного результата. |

### Класс ObjectContent

[ObjectContent](../skills/engine3/core/models/workspace.py#L213).

Представление собственной версии: часть без вложенных независимых объектов.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [object](../skills/engine3/core/models/workspace.py#L222) | `ObjectNode` | `обязательно` |
| [content](../skills/engine3/core/models/workspace.py#L223) | `PartSyntax[PropertySyntax]` | `обязательно` |
| [children](../skills/engine3/core/models/workspace.py#L224) | `tuple[ObjectNode, ...]` | `обязательно` |
| [text](../skills/engine3/core/models/workspace.py#L225) | `str` | `обязательно` |
| [removed](../skills/engine3/core/models/workspace.py#L226) | `bool` | `False` |

### Класс SearchHit

[SearchHit](../skills/engine3/core/models/workspace.py#L230).

Найденный объект, готовая ссылка на него и короткий фрагмент совпадения.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [object](../skills/engine3/core/models/workspace.py#L233) | `ObjectNode` | `обязательно` |
| [reference](../skills/engine3/core/models/workspace.py#L234) | `ReferenceSyntax` | `обязательно` |
| [snippet](../skills/engine3/core/models/workspace.py#L235) | `str` | `обязательно` |

### Класс SearchPage

[SearchPage](../skills/engine3/core/models/workspace.py#L239).

Страница поиска; next_offset продолжает тот же запрос и фильтры.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [items](../skills/engine3/core/models/workspace.py#L242) | `tuple[SearchHit, ...]` | `обязательно` |
| [next_offset](../skills/engine3/core/models/workspace.py#L243) | `int \| None` | `None` |

### Класс ContextCursor

[ContextCursor](../skills/engine3/core/models/workspace.py#L247).

Продолжение выбранного обхода графа, привязанное к конкретному снимку.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [view](../skills/engine3/core/models/workspace.py#L254) | `WorkspaceView` | `обязательно` |
| [identifiers](../skills/engine3/core/models/workspace.py#L255) | `tuple[str, ...]` | `обязательно` |
| [relations](../skills/engine3/core/models/workspace.py#L256) | `tuple[Relation, ...]` | `обязательно` |
| [offset](../skills/engine3/core/models/workspace.py#L257) | `int` | `обязательно` |
| [include_removed](../skills/engine3/core/models/workspace.py#L258) | `bool` | `False` |

### Класс ContextPage

[ContextPage](../skills/engine3/core/models/workspace.py#L262).

Порция контекста с явным продолжением при ограничении объёма.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [objects](../skills/engine3/core/models/workspace.py#L269) | `tuple[ObjectContent, ...]` | `обязательно` |
| [relations](../skills/engine3/core/models/workspace.py#L270) | `tuple[Relation, ...]` | `обязательно` |
| [cursor](../skills/engine3/core/models/workspace.py#L271) | `ContextCursor \| None` | `None` |
| [required_characters](../skills/engine3/core/models/workspace.py#L272) | `int \| None` | `None` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [incomplete(self) -> bool](../skills/engine3/core/models/workspace.py#L275) | Показывает, осталась ли следующая страница контекста. |


## core/process/__init__.py

Исходник: [skills/engine3/core/process/__init__.py](../skills/engine3/core/process/__init__.py). Разбор ответственности: [глава 19](19-process.md).

**Внутренние зависимости:** [core/process/machine.py](../skills/engine3/core/process/machine.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/process/checks.py

Исходник: [skills/engine3/core/process/checks.py](../skills/engine3/core/process/checks.py). Разбор ответственности: [глава 19](19-process.md).

**Внутренние зависимости:** [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/history/__init__.py](../skills/engine3/core/history/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/process/machine.py](../skills/engine3/core/process/machine.py), [operations/authoring.py](../skills/engine3/operations/authoring.py).

### Функция atoms

[atoms(part, name)](../skills/engine3/core/process/checks.py#L16)

Извлекает атомы свойства из части.

### Функция symbol

[symbol(part, name)](../skills/engine3/core/process/checks.py#L20)

Читает единственный SymbolSyntax свойства.

### Функция targets

[targets(part, name)](../skills/engine3/core/process/checks.py#L25)

Извлекает цели ref свойства.

### Класс StageChecker

[StageChecker](../skills/engine3/core/process/checks.py#L29).

Один запуск проверки; никакие документы/метаданные базы не исправляются.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator)](../skills/engine3/core/process/checks.py#L32) | Инициализация экземпляра. |
| [error(self, code, message, span=None)](../skills/engine3/core/process/checks.py#L36) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [check(self, spec, route, level, evidence)](../skills/engine3/core/process/checks.py#L39) | level: spec, plan, results, close. База проверяется на каждом ходе вперёд. |
| [context(self, spec, completed, heads)](../skills/engine3/core/process/checks.py#L125) | Based-on покрывает все текущие вершины; SHA и Previous не обновляются. |
| [coverage(self, view, batch, tasks)](../skills/engine3/core/process/checks.py#L144) | Полное SDD: роли Requirement/Element; наследование только при удалении. |
| [results(self, view, plan_id, tasks, testrun)](../skills/engine3/core/process/checks.py#L166) | Одна запись Check на Task данного Plan; ручной результат равноправен. |


## core/process/machine.py

Исходник: [skills/engine3/core/process/machine.py](../skills/engine3/core/process/machine.py). Разбор ответственности: [глава 19](19-process.md).

**Внутренние зависимости:** [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/process/__init__.py](../skills/engine3/core/process/__init__.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [TRANSITIONS](../skills/engine3/core/process/machine.py#L49) | `_rules()` |

### Класс Rule

[Rule](../skills/engine3/core/process/machine.py#L18).

Цель, уровень проверки, подтверждение и действие перехода.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [target](../skills/engine3/core/process/machine.py#L19) | `Stage` | `обязательно` |
| [check](../skills/engine3/core/process/machine.py#L20) | `str \| None` | `None` |
| [confirmation](../skills/engine3/core/process/machine.py#L21) | `bool` | `False` |
| [action](../skills/engine3/core/process/machine.py#L22) | `str` | `'update'` |
| [route](../skills/engine3/core/process/machine.py#L23) | `Route \| None` | `None` |

### Функция _rules

[_rules()](../skills/engine3/core/process/machine.py#L26)

Строит центральную таблицу переходов.

### Класс StateMachine

[StateMachine](../skills/engine3/core/process/machine.py#L52).

Готовит новый spec и действие операции, не меняя ни одного входного AST.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator: DocumentValidator)](../skills/engine3/core/process/machine.py#L61) | Инициализация экземпляра. |
| [required_materials(self, spec: DocumentInput, request: TransitionRequest) -> frozenset[str]](../skills/engine3/core/process/machine.py#L64) | Подсказать операции, что загрузить; допустимость решает prepare. |
| [prepare(self, spec: DocumentInput, request: TransitionRequest, *, evidence: StageEvidence \| None=None) -> TransitionResult](../skills/engine3/core/process/machine.py#L86) | Проверить событие текущих материалов и вернуть проект перехода. |


## core/syntax/__init__.py

Исходник: [skills/engine3/core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py). Разбор ответственности: [глава 03](03-architecture.md).

**Внутренние зависимости:** [core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py), [core/syntax/parser.py](../skills/engine3/core/syntax/parser.py), [core/syntax/serializer.py](../skills/engine3/core/syntax/serializer.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [adapters/cli.py](../skills/engine3/adapters/cli.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py), [core/formats/factory.py](../skills/engine3/core/formats/factory.py), [core/formats/loader.py](../skills/engine3/core/formats/loader.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/loader.py](../skills/engine3/operations/loader.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/syntax/lexer.py

Исходник: [skills/engine3/core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py). Разбор ответственности: [глава 10](10-lexer.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/strings.py](../skills/engine3/core/syntax/strings.py).

**Кто импортирует модуль:** [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [core/syntax/parser.py](../skills/engine3/core/syntax/parser.py), [tests/check_grammar.py](../skills/engine3/tests/check_grammar.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [_SYMBOL](../skills/engine3/core/syntax/lexer.py#L101) | `re.compile('[A-Za-z_][A-Za-z0-9_-]*')` |
| [_PROPERTY](../skills/engine3/core/syntax/lexer.py#L102) | `re.compile('[A-Za-z_][A-Za-z0-9_-]*[ \\t]*:')` |
| [_HEADING](../skills/engine3/core/syntax/lexer.py#L103) | `re.compile('(#{1,6})( +\|$)')` |
| [_FENCE](../skills/engine3/core/syntax/lexer.py#L104) | `re.compile('(`{3,}\|~{3,})(.*)')` |
| [_NEWLINE](../skills/engine3/core/syntax/lexer.py#L105) | `re.compile('\\r\\n\|\\r\|\\n')` |
| [_PUNCTUATION](../skills/engine3/core/syntax/lexer.py#L106) | `{kind.value: kind for kind in TokenKind if len(kind.value) == 1}` |

### Класс LexMode

[LexMode](../skills/engine3/core/syntax/lexer.py#L13) — базы: `str, Enum`.

Лексический контекст: экземпляр с телом либо декларация Registry.

| Элемент | Значение |
|---|---|
| [DOCUMENT](../skills/engine3/core/syntax/lexer.py#L20) | `'document'` |
| [SCHEMA](../skills/engine3/core/syntax/lexer.py#L21) | `'schema'` |

### Класс TokenKind

[TokenKind](../skills/engine3/core/syntax/lexer.py#L24) — базы: `str, Enum`.

Терминалы грамматики и границы Markdown-структуры.

| Элемент | Значение |
|---|---|
| [HEADING_MARK](../skills/engine3/core/syntax/lexer.py#L32) | `'HEADING_MARK'` |
| [TITLE_TEXT](../skills/engine3/core/syntax/lexer.py#L33) | `'TITLE_TEXT'` |
| [ANNOTATION_OPEN](../skills/engine3/core/syntax/lexer.py#L34) | `'ANNOTATION_OPEN'` |
| [BODY_TEXT](../skills/engine3/core/syntax/lexer.py#L35) | `'BODY_TEXT'` |
| [CODE_BLOCK](../skills/engine3/core/syntax/lexer.py#L36) | `'CODE_BLOCK'` |
| [HWS](../skills/engine3/core/syntax/lexer.py#L37) | `'HWS'` |
| [BLANK_LINE](../skills/engine3/core/syntax/lexer.py#L38) | `'BLANK_LINE'` |
| [EOL](../skills/engine3/core/syntax/lexer.py#L39) | `'EOL'` |
| [EOF](../skills/engine3/core/syntax/lexer.py#L40) | `'EOF'` |
| [SYMBOL](../skills/engine3/core/syntax/lexer.py#L41) | `'SYMBOL'` |
| [STRING](../skills/engine3/core/syntax/lexer.py#L42) | `'STRING'` |
| [UINT](../skills/engine3/core/syntax/lexer.py#L43) | `'UINT'` |
| [REFERENCE_LABEL](../skills/engine3/core/syntax/lexer.py#L44) | `'REFERENCE_LABEL'` |
| [REFERENCE_TARGET](../skills/engine3/core/syntax/lexer.py#L45) | `'REFERENCE_TARGET'` |
| [LBRACE](../skills/engine3/core/syntax/lexer.py#L46) | `'{'` |
| [RBRACE](../skills/engine3/core/syntax/lexer.py#L47) | `'}'` |
| [LBRACKET](../skills/engine3/core/syntax/lexer.py#L48) | `'['` |
| [RBRACKET](../skills/engine3/core/syntax/lexer.py#L49) | `']'` |
| [LPAREN](../skills/engine3/core/syntax/lexer.py#L50) | `'('` |
| [RPAREN](../skills/engine3/core/syntax/lexer.py#L51) | `')'` |
| [EQUALS](../skills/engine3/core/syntax/lexer.py#L52) | `'='` |
| [COLON](../skills/engine3/core/syntax/lexer.py#L53) | `':'` |
| [COMMA](../skills/engine3/core/syntax/lexer.py#L54) | `','` |
| [DOT](../skills/engine3/core/syntax/lexer.py#L55) | `'.'` |
| [RANGE](../skills/engine3/core/syntax/lexer.py#L56) | `'..'` |
| [STAR](../skills/engine3/core/syntax/lexer.py#L57) | `'*'` |
| [PIPE](../skills/engine3/core/syntax/lexer.py#L58) | `'\|'` |

### Класс Token

[Token](../skills/engine3/core/syntax/lexer.py#L62).

Лексема с буквальным диапазоном и при необходимости декодированным value.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [kind](../skills/engine3/core/syntax/lexer.py#L69) | `TokenKind` | `обязательно` |
| [span](../skills/engine3/core/syntax/lexer.py#L70) | `Span` | `обязательно` |
| [value](../skills/engine3/core/syntax/lexer.py#L71) | `str \| int \| CodeBlockSyntax \| None` | `None` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [raw(self) -> str](../skills/engine3/core/syntax/lexer.py#L74) | Возвращает точный исходный текст токена из Span. |

### Класс LexResult

[LexResult](../skills/engine3/core/syntax/lexer.py#L79).

Поток с завершающим EOF и диагностикой при первой лексической ошибке.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [tokens](../skills/engine3/core/syntax/lexer.py#L86) | `list[Token]` | `обязательно` |
| [diagnostics](../skills/engine3/core/syntax/lexer.py#L87) | `list[Diagnostic]` | `field(default_factory=list)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/core/syntax/lexer.py#L90) | Признак успешного результата. |

### Класс _LexError

[_LexError](../skills/engine3/core/syntax/lexer.py#L94) — базы: `Exception`.

Внутренний выход из сканирования; наружу передаётся Diagnostic.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, diagnostic: Diagnostic)](../skills/engine3/core/syntax/lexer.py#L97) | Инициализация экземпляра. |

### Класс Lexer

[Lexer](../skills/engine3/core/syntax/lexer.py#L109).

Разбивает Source/Span на токены без доступа к схемам и файловой системе.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [scan(self, source: Source \| Span, mode: LexMode=LexMode.DOCUMENT) -> LexResult](../skills/engine3/core/syntax/lexer.py#L117) | Сканировать весь источник или фрагмент с абсолютными координатами. |

### Класс _Scanner

[_Scanner](../skills/engine3/core/syntax/lexer.py#L127).

Состояние одного прохода: диапазон, позиция тела и накопленные токены.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, extent: Span, mode: LexMode)](../skills/engine3/core/syntax/lexer.py#L130) | Инициализация экземпляра. |
| [span(self, start: int, end: int) -> Span](../skills/engine3/core/syntax/lexer.py#L138) | Создаёт диапазон в полном Source с учётом границ сканируемого фрагмента. |
| [emit(self, kind: TokenKind, start: int, end: int, value=None) -> None](../skills/engine3/core/syntax/lexer.py#L141) | Добавляет токен с видом, значением и исходным диапазоном. |
| [fail(self, code: str, message: str, start: int, end: int \| None=None) -> None](../skills/engine3/core/syntax/lexer.py#L144) | Фиксирует лексическую ошибку в указанном диапазоне. |
| [line(self, start: int) -> tuple[int, int]](../skills/engine3/core/syntax/lexer.py#L148) | Вернуть конец текста строки и начало следующей для LF/CRLF/CR. |
| [run(self) -> LexResult](../skills/engine3/core/syntax/lexer.py#L153) | Сначала различить заголовок/код/тело, затем сканировать служебные строки. |
| [heading(self, start: int, end: int, match: re.Match) -> None](../skills/engine3/core/syntax/lexer.py#L191) | Выделить уровень, заголовок и необязательную завершающую аннотацию. |
| [inline(self, start: int, end: int, standalone_open: bool=False) -> None](../skills/engine3/core/syntax/lexer.py#L219) | Сканировать значения/аннотации; standalone_open разрешает шапку схемы. |
| [reference(self, start: int, end: int) -> int](../skills/engine3/core/syntax/lexer.py#L275) | Прочитать [подпись](ref:адрес) и вернуть позицию за ссылкой. |
| [code_block(self, start: int, end: int, next_line: int, match: re.Match) -> int](../skills/engine3/core/syntax/lexer.py#L323) | Поглотить блок до ограждения того же вида и не меньшей длины. |


## core/syntax/parser.py

Исходник: [skills/engine3/core/syntax/parser.py](../skills/engine3/core/syntax/parser.py). Разбор ответственности: [глава 11](11-parser.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py).

**Кто импортирует модуль:** [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py).

### Класс _ParseError

[_ParseError](../skills/engine3/core/syntax/parser.py#L16) — базы: `Exception`.

Прерывает текущий разбор с одной позиционной диагностикой.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, diagnostic: Diagnostic)](../skills/engine3/core/syntax/parser.py#L19) | Инициализация экземпляра. |

### Класс Parser

[Parser](../skills/engine3/core/syntax/parser.py#L23).

Рекурсивный спуск по двум точкам входа LL(1) поверх переданного Lexer.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, lexer: Lexer)](../skills/engine3/core/syntax/parser.py#L32) | Инициализация экземпляра. |
| [parse_document(self, source: Source \| Span) -> ParseResult[DocumentSyntax]](../skills/engine3/core/syntax/parser.py#L35) | Построить физическое дерево документа либо delta без выдуманных предков. |
| [parse_schema(self, source: Source \| Span) -> ParseResult[FormatSyntax]](../skills/engine3/core/syntax/parser.py#L52) | Прочитать шапку {type=...}, объявления enum и дерево деклараций. |

### Класс _Reader

[_Reader](../skills/engine3/core/syntax/parser.py#L79).

Курсор одного разбора с одним токеном просмотра и методами продукций.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, tokens: list[Token], extent: Span)](../skills/engine3/core/syntax/parser.py#L86) | Инициализация экземпляра. |
| [skip_hws(self) -> None](../skills/engine3/core/syntax/parser.py#L92) | Пропускает горизонтальные пробельные токены. |
| [current(self) -> Token](../skills/engine3/core/syntax/parser.py#L97) | Возвращает текущий токен без продвижения. |
| [kind(self) -> K](../skills/engine3/core/syntax/parser.py#L102) | Возвращает вид текущего токена. |
| [fail(self, message: str, token: Token \| None=None, code='parse.expected_token') -> None](../skills/engine3/core/syntax/parser.py#L105) | Создаёт синтаксическую диагностику и прерывает текущий разбор. |
| [take(self, kind: K, spelling: str \| None=None) -> Token](../skills/engine3/core/syntax/parser.py#L109) | Потребить ожидаемый терминал, при необходимости уточнив значение SYMBOL. |
| [span(self, start: int, end: int \| None=None) -> Span](../skills/engine3/core/syntax/parser.py#L118) | Объединяет границы разбираемой конструкции в исходный диапазон. |
| [symbol(self) -> SymbolSyntax](../skills/engine3/core/syntax/parser.py#L121) | Потребляет SYMBOL и создаёт SymbolSyntax. |
| [string(self) -> StringSyntax](../skills/engine3/core/syntax/parser.py#L125) | Потребляет STRING и создаёт StringSyntax. |
| [blanks(self) -> None](../skills/engine3/core/syntax/parser.py#L129) | Пропускает пустые строки с допустимыми пробелами. |
| [annotation(self, opening: K=K.LBRACE) -> AnnotationSyntax](../skills/engine3/core/syntax/parser.py#L133) | Разобрать непустой {...}; без '=' элемент становится флагом. |
| [annotation_value(self)](../skills/engine3/core/syntax/parser.py#L150) | Выбрать форму по токену, не по имени параметра. |
| [reference(self) -> ReferenceSyntax](../skills/engine3/core/syntax/parser.py#L178) | Разбирает ссылку с меткой и идентификатором. |
| [value(self) -> ValueSyntax](../skills/engine3/core/syntax/parser.py#L189) | Прочитать хотя бы один атом, затем остальные через запятую, без []. |
| [atom(self)](../skills/engine3/core/syntax/parser.py#L198) | Выбирает разбор символа, строки или ссылки по текущему токену. |
| [optional_annotation(self) -> AnnotationSyntax \| None](../skills/engine3/core/syntax/parser.py#L207) | Разбирает присутствующую аннотацию либо возвращает None. |
| [property(self, schema: bool)](../skills/engine3/core/syntax/parser.py#L212) | Общая строка Name: ...; режим выбирает значение или выражение типа. |
| [qualified_name(self, first: SymbolSyntax \| None=None) -> QualifiedNameSyntax](../skills/engine3/core/syntax/parser.py#L223) | Прочитать name либо format.name, иногда с уже потреблённым первым именем. |
| [type_expr(self)](../skills/engine3/core/syntax/parser.py#L232) | Выбрать именованный тип, ref(...) или list(ref(...)). |
| [ref_type(self, first: SymbolSyntax) -> RefTypeSyntax](../skills/engine3/core/syntax/parser.py#L250) | Разбирает параметры типа ref после уже прочитанного имени. |
| [enum_declaration(self) -> EnumDeclarationSyntax](../skills/engine3/core/syntax/parser.py#L259) | Разобрать name: enum(a, b); строковые и пустые члены грамматически запрещены. |
| [part(self, schema: bool) -> PartSyntax](../skills/engine3/core/syntax/parser.py#L273) | Разобрать заголовок, примыкающие свойства и собственное тело без детей. |
| [parts(self, schema: bool) -> list[PartSyntax]](../skills/engine3/core/syntax/parser.py#L315) | Собрать заголовки стеком: родитель — ближайший меньший уровень. |


## core/syntax/serializer.py

Исходник: [skills/engine3/core/syntax/serializer.py](../skills/engine3/core/syntax/serializer.py). Разбор ответственности: [глава 12](12-serialization.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/strings.py](../skills/engine3/core/syntax/strings.py).

**Кто импортирует модуль:** [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py).

### Класс Serializer

[Serializer](../skills/engine3/core/syntax/serializer.py#L16).

Возвращает Markdown из AST, не проверяя соответствие схеме и не записывая файл.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [document(self, tree: DocumentSyntax) -> str](../skills/engine3/core/syntax/serializer.py#L24) | Сериализовать все физические корни, в том числе набор записей delta. |
| [reference(self, value: ReferenceSyntax) -> str](../skills/engine3/core/syntax/serializer.py#L35) | Готовая ref-ссылка с тем же экранированием, что в свойствах. |
| [schema(self, tree: FormatSyntax) -> str](../skills/engine3/core/syntax/serializer.py#L39) | Сериализовать содержимое Registry без внешнего кодового ограждения. |
| [annotation(self, annotation: AnnotationSyntax, order: tuple[str, ...]=()) -> str](../skills/engine3/core/syntax/serializer.py#L51) | Записать {...} с заданным приоритетом ключей, сохранив остальные. |
| [_annotation_value(self, value) -> str](../skills/engine3/core/syntax/serializer.py#L67) | Печатает значение параметра аннотации. |
| [_atom(self, value) -> str](../skills/engine3/core/syntax/serializer.py#L81) | Печатает символ, строку либо ссылку с необходимым экранированием. |
| [_type(self, value: TypeExpressionSyntax) -> str](../skills/engine3/core/syntax/serializer.py#L91) | Печатает синтаксическое выражение типа Registry. |
| [_heading(self, part: PartSyntax, schema: bool) -> str](../skills/engine3/core/syntax/serializer.py#L100) | Экранировать буквальные скобки, чтобы заголовок не стал аннотацией. |
| [_document_part(self, part: PartSyntax, newline: str) -> str](../skills/engine3/core/syntax/serializer.py#L109) | Записать собственные строки и тело, затем детей в сохранённом порядке. |
| [_schema_part(self, part: PartSyntax, newline: str) -> str](../skills/engine3/core/syntax/serializer.py#L129) | Записать объявления; тело в AST декларации считается ошибкой входа. |
| [_newline(source: Source \| None, extent: Span \| None) -> str](../skills/engine3/core/syntax/serializer.py#L144) | Выбрать первый стиль перевода в самом фрагменте либо всём источнике. |
| [_finish(text: str, source: Source \| None, extent: Span \| None, newline: str) -> str](../skills/engine3/core/syntax/serializer.py#L152) | Восстановить политику последнего перевода и BOM исходного диапазона. |


## core/syntax/strings.py

Исходник: [skills/engine3/core/syntax/strings.py](../skills/engine3/core/syntax/strings.py). Разбор ответственности: [глава 12](12-serialization.md).

**Кто импортирует модуль:** [core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py), [core/syntax/serializer.py](../skills/engine3/core/syntax/serializer.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [_SPECIAL](../skills/engine3/core/syntax/strings.py#L12) | `re.compile('["\\\\\\x00-\\x1f]')` |
| [_HEX4](../skills/engine3/core/syntax/strings.py#L13) | `re.compile('[0-9a-fA-F]{4}')` |
| [_NEEDS_QUOTING](../skills/engine3/core/syntax/strings.py#L14) | `re.compile('["\\\\\\x00-\\x1f\\ud800-\\udfff]')` |
| [_ESCAPES](../skills/engine3/core/syntax/strings.py#L15) | `{'"': '"', '\\': '\\', '/': '/', 'b': '\x08', 'f': '\x0c', 'n': '\n', 'r': '\r', 't': '\t'}` |
| [_QUOTED](../skills/engine3/core/syntax/strings.py#L17) | `{value: '\\' + key for key, value in _ESCAPES.items() if key != '/'}` |

### Класс StringLiteralError

[StringLiteralError](../skills/engine3/core/syntax/strings.py#L20) — базы: `ValueError`.

Ошибка литерала с абсолютным offset для преобразования в Diagnostic.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, message: str, offset: int)](../skills/engine3/core/syntax/strings.py#L27) | Инициализация экземпляра. |

### Функция read_string

[read_string(text: str, start: int=0, end: int | None=None) -> tuple[str, int]](../skills/engine3/core/syntax/strings.py#L32)

Декодировать один литерал; вернуть текст и абсолютную позицию за кавычкой.

### Функция quote_string

[quote_string(text: str) -> str](../skills/engine3/core/syntax/strings.py#L87)

Заключить декодированное значение в кавычки с каноническим экранированием.


## core/workspace/__init__.py

Исходник: [skills/engine3/core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py). Разбор ответственности: [глава 03](03-architecture.md).

**Внутренние зависимости:** [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py), [core/workspace/queries.py](../skills/engine3/core/workspace/queries.py).

**Кто импортирует модуль:** [__init__.py](../skills/engine3/__init__.py), [adapters/cli.py](../skills/engine3/adapters/cli.py), [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/service.py](../skills/engine3/operations/service.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## core/workspace/builder.py

Исходник: [skills/engine3/core/workspace/builder.py](../skills/engine3/core/workspace/builder.py). Разбор ответственности: [глава 15](15-workspace.md).

**Внутренние зависимости:** [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py), [core/workspace/history.py](../skills/engine3/core/workspace/history.py), [core/workspace/identity.py](../skills/engine3/core/workspace/identity.py), [core/workspace/navigation.py](../skills/engine3/core/workspace/navigation.py).

**Кто импортирует модуль:** [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py).

### Класс WorkspaceBuilder

[WorkspaceBuilder](../skills/engine3/core/workspace/builder.py#L21).

Проверяет документы и связывает их в явно разделённых состояниях.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator: DocumentValidator)](../skills/engine3/core/workspace/builder.py#L30) | Инициализация экземпляра. |
| [build(self, main: Iterable[DocumentInput], *, views: Mapping[str, Iterable[DocumentInput]] \| None=None, declarations: Iterable[IdentityDeclaration]=(), history: Iterable[HistoryInput]=(), removed: Mapping[str, Mapping[str, ObjectNode]] \| None=None) -> WorkspaceResult](../skills/engine3/core/workspace/builder.py#L33) | Вернуть целиком проверенный Workspace, не меняя ни одного дерева. |

### Класс _Build

[_Build](../skills/engine3/core/workspace/builder.py#L49).

Состояние одного построения: диагностика до публикации общих индексов.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator)](../skills/engine3/core/workspace/builder.py#L52) | Инициализация экземпляра. |
| [error(self, code, message, span, related=None)](../skills/engine3/core/workspace/builder.py#L56) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [run(self, main, views, declarations, history, removed)](../skills/engine3/core/workspace/builder.py#L60) | Строит изолированные views, индекс идентичности и разрешённые связи. |
| [view(self, name, entries, removed)](../skills/engine3/core/workspace/builder.py#L75) | Проверяет документы и строит объекты одного представления. |


## core/workspace/content.py

Исходник: [skills/engine3/core/workspace/content.py](../skills/engine3/core/workspace/content.py). Разбор ответственности: [глава 16](16-queries.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py).

**Кто импортирует модуль:** [core/delta/compiler.py](../skills/engine3/core/delta/compiler.py), [core/delta/state.py](../skills/engine3/core/delta/state.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [core/process/machine.py](../skills/engine3/core/process/machine.py), [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py), [core/workspace/identity.py](../skills/engine3/core/workspace/identity.py), [core/workspace/queries.py](../skills/engine3/core/workspace/queries.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/service.py](../skills/engine3/operations/service.py).

### Функция part_id

[part_id(part: PartSyntax) -> str | None](../skills/engine3/core/workspace/content.py#L14)

Получить ID уже проверенной части; без объявления ID вернуть None.

### Функция own_part

[own_part(part: PartSyntax) -> PartSyntax](../skills/engine3/core/workspace/content.py#L22)

Собрать проекцию, не спускаясь через границы вложенных объектов с ID.

### Функция object_content

[object_content(node: ObjectNode, view: WorkspaceView) -> ObjectContent](../skills/engine3/core/workspace/content.py#L32)

Вернуть собственное содержимое и ближайшие независимые дочерние объекты.

### Функция own_body

[own_body(part: PartSyntax) -> str](../skills/engine3/core/workspace/content.py#L52)

Тело вместе с неадресуемыми разделами, без тел независимых потомков.

### Функция part_data

[part_data(part: PartSyntax) -> tuple](../skills/engine3/core/workspace/content.py#L61)

Содержимое собственной версии для прямого сравнения без позиций/подписей ref.

### Функция own_signature

[own_signature(node: ObjectNode) -> tuple](../skills/engine3/core/workspace/content.py#L71)

Данные для прямого сравнения одной версии, без хеша и хранения отпечатка.


## core/workspace/history.py

Исходник: [skills/engine3/core/workspace/history.py](../skills/engine3/core/workspace/history.py). Разбор ответственности: [глава 15](15-workspace.md).

**Внутренние зависимости:** [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

**Кто импортирует модуль:** [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py).

### Функция history_declarations

[history_declarations(history, diagnostics)](../skills/engine3/core/workspace/history.py#L9)

Прочитать Change/Source/Previous и ID, достаточные для индекса идентичности.


## core/workspace/identity.py

Исходник: [skills/engine3/core/workspace/identity.py](../skills/engine3/core/workspace/identity.py). Разбор ответственности: [глава 15](15-workspace.md).

**Внутренние зависимости:** [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py).

### Функция identity_index

[identity_index(nodes, declarations, diagnostics: list[Diagnostic]) -> IdIndex](../skills/engine3/core/workspace/identity.py#L13)

Объединить появления объекта только при наличии свидетельств идентичности.

### Класс _Identity

[_Identity](../skills/engine3/core/workspace/identity.py#L41).

Проверка одной группы ID; не применяет изменения и не выбирает актуальную версию.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, identifier, nodes, records, diagnostics)](../skills/engine3/core/workspace/identity.py#L44) | Инициализация экземпляра. |
| [error(self, code, message, span, related=None)](../skills/engine3/core/workspace/identity.py#L50) | Добавляет диагностику подсистемы с исходным диапазоном и связанными позициями, когда они переданы. |
| [check(self)](../skills/engine3/core/workspace/identity.py#L54) | Проверяет независимые создания, цепочки Previous и согласованность собственных версий одного ID. |


## core/workspace/navigation.py

Исходник: [skills/engine3/core/workspace/navigation.py](../skills/engine3/core/workspace/navigation.py). Разбор ответственности: [глава 16](16-queries.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

**Кто импортирует модуль:** [core/workspace/builder.py](../skills/engine3/core/workspace/builder.py).

### Функция navigation_links

[navigation_links(part)](../skills/engine3/core/workspace/navigation.py#L10)

Найти навигационные ссылки собственного тела, сохраняя авторскую подпись.

### Функция _code_end

[_code_end(text, position)](../skills/engine3/core/workspace/navigation.py#L23)

Конец парного code span либо None; непарное открытие остаётся текстом.

### Функция _escaped

[_escaped(text, position)](../skills/engine3/core/workspace/navigation.py#L31)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция _links

[_links(fragment, owner)](../skills/engine3/core/workspace/navigation.py#L38)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.


## core/workspace/queries.py

Исходник: [skills/engine3/core/workspace/queries.py](../skills/engine3/core/workspace/queries.py). Разбор ответственности: [глава 16](16-queries.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py).

**Кто импортирует модуль:** [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py).

### Класс QueryError

[QueryError](../skills/engine3/core/workspace/queries.py#L16) — базы: `ValueError`.

Некорректный запрос Python API с диагностикой для будущего CLI-адаптера.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, code, message)](../skills/engine3/core/workspace/queries.py#L19) | Инициализация экземпляра. |

### Класс WorkspaceQueries

[WorkspaceQueries](../skills/engine3/core/workspace/queries.py#L24).

Читающие запросы к явно выбранному снимку без изменения документов.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, workspace: Workspace, view: str)](../skills/engine3/core/workspace/queries.py#L32) | Инициализация экземпляра. |
| [get(self, identifier: str, *, include_removed: bool=False) -> ObjectContent](../skills/engine3/core/workspace/queries.py#L38) | Получить свою версию и список детей с ID; удалённые доступны только явно. |
| [search(self, query: str, *, formats: AbstractSet[str] \| None=None, parts: AbstractSet[str] \| None=None, limit: int=20, offset: int=0) -> SearchPage](../skills/engine3/core/workspace/queries.py#L42) | Искать: точный заголовок → все слова заголовка → собственное тело. |
| [relations(self, identifier: str, *, direction: Direction='outgoing', properties: AbstractSet[str] \| None=None, include_removed: bool=False) -> tuple[Relation, ...]](../skills/engine3/core/workspace/queries.py#L84) | Выдать входящие/исходящие связи с фильтром имени или полного ключа. |
| [context(self, identifier: str, *, properties: AbstractSet[str] \| None=None, direction: Direction='outgoing', depth: int=1, max_objects: int=20, max_characters: int=20000, include_removed: bool=False) -> ContextPage](../skills/engine3/core/workspace/queries.py#L109) | Обойти выбранные связи BFS; каждый объект выдать не более одного раза. |
| [continue_context(self, cursor: ContextCursor, *, max_objects: int=20, max_characters: int=20000) -> ContextPage](../skills/engine3/core/workspace/queries.py#L149) | Продолжить тот же обход в том же снимке; при необходимости увеличить бюджет. |
| [_object(self, identifier, include_removed=False)](../skills/engine3/core/workspace/queries.py#L179) | Находит объект в выбранном view с учётом режима include_removed. |
| [_positive(value, name)](../skills/engine3/core/workspace/queries.py#L188) | Проверяет положительный целочисленный параметр запроса. |


## operations/__init__.py

Исходник: [skills/engine3/operations/__init__.py](../skills/engine3/operations/__init__.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/models.py](../skills/engine3/operations/models.py), [operations/ports.py](../skills/engine3/operations/ports.py), [operations/service.py](../skills/engine3/operations/service.py).

**Кто импортирует модуль:** [adapters/cli.py](../skills/engine3/adapters/cli.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py).

Файл задаёт точку сборки или переэкспорт интерфейсов; собственных классов и функций верхнего уровня нет.


## operations/authoring.py

Исходник: [skills/engine3/operations/authoring.py](../skills/engine3/operations/authoring.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/delta/applier.py](../skills/engine3/core/delta/applier.py), [core/delta/state.py](../skills/engine3/core/delta/state.py), [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/history/__init__.py](../skills/engine3/core/history/__init__.py), [core/history/checker.py](../skills/engine3/core/history/checker.py), [core/identifiers.py](../skills/engine3/core/identifiers.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/process/checks.py](../skills/engine3/core/process/checks.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py), [operations/loader.py](../skills/engine3/operations/loader.py), [operations/models.py](../skills/engine3/operations/models.py), [operations/paths.py](../skills/engine3/operations/paths.py), [operations/ports.py](../skills/engine3/operations/ports.py).

**Кто импортирует модуль:** [operations/__init__.py](../skills/engine3/operations/__init__.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [SERVICE](../skills/engine3/operations/authoring.py#L30) | `{'Change', 'Parent', 'Previous', 'Source'}` |

### Функция value

[value(atom)](../skills/engine3/operations/authoring.py#L33)

Упаковывает один атом в ValueSyntax.

### Класс Authoring

[Authoring](../skills/engine3/operations/authoring.py#L37).

Данные содержания — PartInput; поля процесса и идентичность задаёт ядро.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, operations)](../skills/engine3/operations/authoring.py#L45) | Инициализация экземпляра. |
| [_snapshot(self)](../skills/engine3/operations/authoring.py#L50) | Читает main, archive и active через StoragePort и оборачивает снимок в SnapshotReader. |
| [_context(self, reader, spec=None)](../skills/engine3/operations/authoring.py#L54) | Собирает текущий Workspace и проверяет завершённую историю относительно main. |
| [_occupied(self, reader)](../skills/engine3/operations/authoring.py#L68) | Извлекает занятые ID из main и известных материалов active/archive. |
| [_spec(self, reader, slug)](../skills/engine3/operations/authoring.py#L88) | Разрешает путь активной фичи и читает её spec. |
| [_current_base(self, reader, workspace, base)](../skills/engine3/operations/authoring.py#L92) | Сверяет версии знаний и набор завершённых фич с переданной базой. |
| [identifiers(self, count=1)](../skills/engine3/operations/authoring.py#L100) | Выдаёт заданное количество новых ID с учётом занятых и уже выданных в этом вызове. |
| [_editable(self, spec, kind)](../skills/engine3/operations/authoring.py#L111) | Проверяет, разрешено ли редактировать данный материал на текущей стадии. |
| [_apply(self, reader, spec, documents, base)](../skills/engine3/operations/authoring.py#L117) | Применяет delta к точной базе либо возвращает main, если изменений нет. |
| [_extras(self, reader, root, view, history, replacements)](../skills/engine3/operations/authoring.py#L128) | Проверяет итоговый view вместе с plan/testrun и переданными заменами. |
| [_sources(self, data, schema, feature, title)](../skills/engine3/operations/authoring.py#L140) | Копирует вход, запрещает ручные служебные поля и заполняет Source по схеме. |
| [_commit(self, identifier, intent, reader, updates, data)](../skills/engine3/operations/authoring.py#L154) | Вычисляет изменённые файлы и передаёт FileTransaction порту хранения. |
| [_intent(self, kind, slug, data, base, extra=None)](../skills/engine3/operations/authoring.py#L160) | Строит стабильное JSON-описание запроса для проверки повторов. |
| [create_feature(self, identifier, slug, data: PartInput, *, route='full', base)](../skills/engine3/operations/authoring.py#L165) | Создаёт spec в DRAFT, заполняя Route, Base-commit и Based-on из проверенного контекста. |
| [create_material(self, identifier, slug, kind, data: PartInput, *, base=None)](../skills/engine3/operations/authoring.py#L196) | Создаёт plan либо testrun в папке выбранной фичи и проверяет полный пакет. |
| [delta(self, identifier, slug, changes, *, base)](../skills/engine3/operations/authoring.py#L229) | Формирует записи изменений, выдаёт ID и служебные поля, проверяет результат применения и сохраняет delta. |
| [refresh(self, identifier, slug, *, base, new_base, reviewed=False)](../skills/engine3/operations/authoring.py#L316) | Явная актуализация после проверки нового контекста; без управления Git. |


## operations/loader.py

Исходник: [skills/engine3/operations/loader.py](../skills/engine3/operations/loader.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [operations/paths.py](../skills/engine3/operations/paths.py), [operations/ports.py](../skills/engine3/operations/ports.py).

**Кто импортирует модуль:** [adapters/cli.py](../skills/engine3/adapters/cli.py), [adapters/inputs.py](../skills/engine3/adapters/inputs.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/service.py](../skills/engine3/operations/service.py).

### Класс InvalidDocuments

[InvalidDocuments](../skills/engine3/operations/loader.py#L9) — базы: `Exception`.

Перенос списка предметных диагностик через слой загрузки.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, diagnostics)](../skills/engine3/operations/loader.py#L10) | Инициализация экземпляра. |

### Класс SnapshotReader

[SnapshotReader](../skills/engine3/operations/loader.py#L14).

Структура данных подсистемы; поля определяют передаваемый контракт.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, snapshot, layout)](../skills/engine3/operations/loader.py#L15) | Инициализация экземпляра. |
| [document(self, physical, logical=None)](../skills/engine3/operations/loader.py#L21) | Читает и кэширует AST по физическому пути, при необходимости задаёт логический путь. |
| [parse(self, physical, image, logical)](../skills/engine3/operations/loader.py#L30) | Декодирует UTF-8 и разбирает документ с диагностикой исходного файла. |
| [subtree(self, prefix)](../skills/engine3/operations/loader.py#L40) | Выделяет поддерево снимка с путями относительно его корня. |
| [knowledge(self, files=None)](../skills/engine3/operations/loader.py#L44) | Читает Markdown из main; отклоняет форматы материалов фичи. |
| [deltas(self, feature_root)](../skills/engine3/operations/loader.py#L61) | Читает delta-документы фичи с логическими путями. |
| [completed(self, exclude=None)](../skills/engine3/operations/loader.py#L66) | Собирает FeatureHistory для папок архива, кроме явно исключённой. |


## operations/models.py

Исходник: [skills/engine3/operations/models.py](../skills/engine3/operations/models.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [core/models/__init__.py](../skills/engine3/core/models/__init__.py).

**Кто импортирует модуль:** [adapters/filesystem.py](../skills/engine3/adapters/filesystem.py), [operations/__init__.py](../skills/engine3/operations/__init__.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/ports.py](../skills/engine3/operations/ports.py), [operations/service.py](../skills/engine3/operations/service.py).

### Класс FileImage

[FileImage](../skills/engine3/operations/models.py#L12).

Прежнее или новое содержимое файла и режим доступа.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [content](../skills/engine3/operations/models.py#L13) | `bytes` | `обязательно` |
| [mode](../skills/engine3/operations/models.py#L14) | `int` | `420` |

### Класс FileSnapshot

[FileSnapshot](../skills/engine3/operations/models.py#L18).

Полный набор файлов в защищаемых scopes.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [scopes](../skills/engine3/operations/models.py#L21) | `tuple[str, ...]` | `обязательно` |
| [files](../skills/engine3/operations/models.py#L22) | `Mapping[str, FileImage]` | `обязательно` |

### Класс FileChange

[FileChange](../skills/engine3/operations/models.py#L26).

Замена одного пути с различением отсутствия и пустого файла.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [path](../skills/engine3/operations/models.py#L27) | `str` | `обязательно` |
| [before](../skills/engine3/operations/models.py#L28) | `FileImage \| None` | `обязательно` |
| [after](../skills/engine3/operations/models.py#L29) | `FileImage \| None` | `обязательно` |

### Класс FileTransaction

[FileTransaction](../skills/engine3/operations/models.py#L33).

Идемпотентный запрос, снимок входов и очередь записи.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/operations/models.py#L40) | `str` | `обязательно` |
| [intent](../skills/engine3/operations/models.py#L41) | `str` | `обязательно` |
| [snapshot](../skills/engine3/operations/models.py#L42) | `FileSnapshot` | `обязательно` |
| [changes](../skills/engine3/operations/models.py#L43) | `tuple[FileChange, ...]` | `обязательно` |

### Класс WriteReceipt

[WriteReceipt](../skills/engine3/operations/models.py#L47).

Подтверждённый результат записи или восстановления.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/operations/models.py#L48) | `str` | `обязательно` |
| [status](../skills/engine3/operations/models.py#L49) | `str` | `обязательно` |
| [replayed](../skills/engine3/operations/models.py#L50) | `bool` | `False` |

### Класс PreparedOperation

[PreparedOperation](../skills/engine3/operations/models.py#L54).

Проверенный смысловой переход вместе с файловым набором.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [transaction](../skills/engine3/operations/models.py#L55) | `FileTransaction` | `обязательно` |
| [transition](../skills/engine3/operations/models.py#L56) | `PreparedTransition` | `обязательно` |

### Класс WorkspaceLayout

[WorkspaceLayout](../skills/engine3/operations/models.py#L60).

Префиксы main/active/archive и имена материалов.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [main](../skills/engine3/operations/models.py#L63) | `str` | `'specs/main'` |
| [active](../skills/engine3/operations/models.py#L64) | `str` | `'specs/new'` |
| [archive](../skills/engine3/operations/models.py#L65) | `str` | `'specs/archive'` |
| [spec](../skills/engine3/operations/models.py#L66) | `str` | `'spec.md'` |
| [plan](../skills/engine3/operations/models.py#L67) | `str` | `'plan.md'` |
| [testrun](../skills/engine3/operations/models.py#L68) | `str` | `'testrun.md'` |
| [delta](../skills/engine3/operations/models.py#L69) | `str` | `'delta'` |

### Класс OperationResult

[OperationResult](../skills/engine3/operations/models.py#L73).

Статус запроса, диагностики и компактные данные ответа.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [identifier](../skills/engine3/operations/models.py#L74) | `str` | `обязательно` |
| [status](../skills/engine3/operations/models.py#L75) | `str` | `обязательно` |
| [prepared](../skills/engine3/operations/models.py#L76) | `PreparedOperation \| None` | `None` |
| [diagnostics](../skills/engine3/operations/models.py#L77) | `list[Diagnostic]` | `field(default_factory=list)` |
| [data](../skills/engine3/operations/models.py#L78) | `dict` | `field(default_factory=dict)` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [ok(self) -> bool](../skills/engine3/operations/models.py#L81) | Признак успешного результата. |

### Класс ChangeInput

[ChangeInput](../skills/engine3/operations/models.py#L86).

Авторский запрос одной операции delta до заполнения контекста.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [change](../skills/engine3/operations/models.py#L87) | `str` | `обязательно` |
| [path](../skills/engine3/operations/models.py#L88) | `str` | `обязательно` |
| [format](../skills/engine3/operations/models.py#L89) | `str \| None` | `None` |
| [label](../skills/engine3/operations/models.py#L90) | `str` | `'Header'` |
| [data](../skills/engine3/operations/models.py#L91) | `PartInput \| None` | `None` |
| [identifier](../skills/engine3/operations/models.py#L92) | `str \| None` | `None` |
| [parent](../skills/engine3/operations/models.py#L93) | `str \| None` | `None` |


## operations/paths.py

Исходник: [skills/engine3/operations/paths.py](../skills/engine3/operations/paths.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [operations/ports.py](../skills/engine3/operations/ports.py).

**Кто импортирует модуль:** [adapters/filesystem.py](../skills/engine3/adapters/filesystem.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/loader.py](../skills/engine3/operations/loader.py), [operations/service.py](../skills/engine3/operations/service.py).

### Функция relative_path

[relative_path(value: str) -> str](../skills/engine3/operations/paths.py#L8)

Нормальный относительный путь вне служебной области движка.


## operations/ports.py

Исходник: [skills/engine3/operations/ports.py](../skills/engine3/operations/ports.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [operations/models.py](../skills/engine3/operations/models.py).

**Кто импортирует модуль:** [adapters/filesystem.py](../skills/engine3/adapters/filesystem.py), [operations/__init__.py](../skills/engine3/operations/__init__.py), [operations/authoring.py](../skills/engine3/operations/authoring.py), [operations/loader.py](../skills/engine3/operations/loader.py), [operations/paths.py](../skills/engine3/operations/paths.py), [operations/service.py](../skills/engine3/operations/service.py).

### Класс StorageError

[StorageError](../skills/engine3/operations/ports.py#L10) — базы: `Exception`.

Внешняя файловая ошибка с code и необязательным path.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, code: str, message: str, path: str \| None=None)](../skills/engine3/operations/ports.py#L11) | Инициализация экземпляра. |

### Класс StoragePort

[StoragePort](../skills/engine3/operations/ports.py#L16) — базы: `Protocol`.

Интерфейс чтения, повтора, записи и восстановления для операций.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [snapshot(self, scopes: tuple[str, ...]) -> FileSnapshot](../skills/engine3/operations/ports.py#L17) | Возвращает bytes, mode и полный состав защищаемых scopes. |
| [replay(self, identifier: str, intent: str) -> WriteReceipt \| None](../skills/engine3/operations/ports.py#L18) | Возвращает квитанцию допустимого повтора либо None для нового ключа. |
| [commit(self, transaction: FileTransaction) -> WriteReceipt](../skills/engine3/operations/ports.py#L19) | Записывает подготовленную транзакцию с проверкой её исходного снимка. |
| [recover(self, *, rollback: bool \| None=None) -> WriteReceipt](../skills/engine3/operations/ports.py#L20) | Завершает либо откатывает незавершённую запись. |


## operations/service.py

Исходник: [skills/engine3/operations/service.py](../skills/engine3/operations/service.py). Разбор ответственности: [глава 20](20-operations.md).

**Внутренние зависимости:** [core/delta/__init__.py](../skills/engine3/core/delta/__init__.py), [core/formats/__init__.py](../skills/engine3/core/formats/__init__.py), [core/history/__init__.py](../skills/engine3/core/history/__init__.py), [core/models/__init__.py](../skills/engine3/core/models/__init__.py), [core/process/__init__.py](../skills/engine3/core/process/__init__.py), [core/syntax/__init__.py](../skills/engine3/core/syntax/__init__.py), [core/workspace/__init__.py](../skills/engine3/core/workspace/__init__.py), [core/workspace/content.py](../skills/engine3/core/workspace/content.py), [operations/loader.py](../skills/engine3/operations/loader.py), [operations/models.py](../skills/engine3/operations/models.py), [operations/paths.py](../skills/engine3/operations/paths.py), [operations/ports.py](../skills/engine3/operations/ports.py).

**Кто импортирует модуль:** [operations/__init__.py](../skills/engine3/operations/__init__.py).

### Функция synchronized

[synchronized(tree, view)](../skills/engine3/operations/service.py#L28)

Копия ref-подписей по целям; тело/doc и входной AST остаются прежними.

### Класс Operations

[Operations](../skills/engine3/operations/service.py#L44).

Сервис не знает файловой реализации. Все изменения сохраняет StoragePort.

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [__init__(self, validator: DocumentValidator, storage: StoragePort, layout: WorkspaceLayout \| None=None)](../skills/engine3/operations/service.py#L52) | Инициализация экземпляра. |
| [_name(name)](../skills/engine3/operations/service.py#L70) | Проверяет допустимость имени папки фичи. |
| [_intent(self, feature, request, base, reopen_main)](../skills/engine3/operations/service.py#L76) | Кодирует переход, базу и reopen-вход в идентичность запроса. |
| [_failure(identifier, error)](../skills/engine3/operations/service.py#L88) | Преобразует ошибки хранения или документов в OperationResult с диагностикой. |
| [prepare(self, identifier: str, feature: str, request: TransitionRequest, *, base: BaseSnapshot \| None=None, reopen_main: Mapping[str, FileImage] \| None=None) -> OperationResult](../skills/engine3/operations/service.py#L92) | Сформировать весь набор без изменения управляемых файлов. |
| [_replace_main(self, desired, reader, target)](../skills/engine3/operations/service.py#L176) | Готовит замены и удаления файлов main для желаемого состояния. |
| [_render(self, reader, physical, tree, view)](../skills/engine3/operations/service.py#L183) | Выбирает проекцию либо обычную сериализацию дерева с сохранением оформления исходника. |
| [load(self, feature: str \| None=None, *, base: BaseSnapshot \| None=None) -> WorkspaceResult](../skills/engine3/operations/service.py#L193) | Загрузить main и при необходимости отдельный view активной фичи. |
| [commit(self, prepared: PreparedOperation) -> OperationResult](../skills/engine3/operations/service.py#L241) | Передаёт PreparedOperation порту хранения и формирует итог операции. |
| [check(self, feature: str, event, *, base=None) -> OperationResult](../skills/engine3/operations/service.py#L248) | Проверка готовности без фиксации согласования или выдачи commit-набора. |
| [execute(self, identifier: str, feature: str, request: TransitionRequest, *, base: BaseSnapshot \| None=None, reopen_main: Mapping[str, FileImage] \| None=None) -> OperationResult](../skills/engine3/operations/service.py#L261) | Выполняет prepare и при успехе commit одного перехода. |
| [recover(self, *, rollback: bool \| None=None) -> OperationResult](../skills/engine3/operations/service.py#L273) | Вызывает восстановление порта и переводит квитанцию/ошибку в OperationResult. |


## tests/check_grammar.py

Исходник: [skills/engine3/tests/check_grammar.py](../skills/engine3/tests/check_grammar.py). Разбор ответственности: [глава 11](11-parser.md).

**Внутренние зависимости:** [core/syntax/lexer.py](../skills/engine3/core/syntax/lexer.py).

**Типовые алиасы и существенные константы**

| Имя | Выражение |
|---|---|
| [EPSILON](../skills/engine3/tests/check_grammar.py#L19) | `'ε'` |
| [END](../skills/engine3/tests/check_grammar.py#L20) | `'$'` |
| [GRAMMAR_PATH](../skills/engine3/tests/check_grammar.py#L21) | `Path(__file__).resolve().parents[1] / 'grammar' / 'lightspec.bnf'` |
| [REPORT_PATH](../skills/engine3/tests/check_grammar.py#L22) | `GRAMMAR_PATH.with_name('ll1-report.json')` |
| [_ITEM](../skills/engine3/tests/check_grammar.py#L23) | `re.compile("'(?:\\\\.\|[^'\\\\])*'\|[A-Za-z_][A-Za-z0-9_]*\|\\\|")` |

### Класс Production

[Production](../skills/engine3/tests/check_grammar.py#L27).

Нумерованное правило lhs → rhs; пустой rhs обозначает epsilon.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [number](../skills/engine3/tests/check_grammar.py#L30) | `int` | `обязательно` |
| [lhs](../skills/engine3/tests/check_grammar.py#L31) | `str` | `обязательно` |
| [rhs](../skills/engine3/tests/check_grammar.py#L32) | `tuple[str, ...]` | `обязательно` |

### Класс Grammar

[Grammar](../skills/engine3/tests/check_grammar.py#L36).

Прочитанная BNF: стартовые символы, правила и алфавиты грамматики.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [starts](../skills/engine3/tests/check_grammar.py#L39) | `tuple[str, ...]` | `обязательно` |
| [productions](../skills/engine3/tests/check_grammar.py#L40) | `list[Production]` | `обязательно` |
| [nonterminals](../skills/engine3/tests/check_grammar.py#L41) | `set[str]` | `обязательно` |
| [terminals](../skills/engine3/tests/check_grammar.py#L42) | `set[str]` | `обязательно` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [read(cls, text: str) -> Grammar](../skills/engine3/tests/check_grammar.py#L45) | Прочитать компактную BNF и проверить определённость её символов. |
| [reachable(self, start: str) -> set[str]](../skills/engine3/tests/check_grammar.py#L103) | Найти нетерминалы выбранной точки входа до неподвижной точки. |

### Класс Analysis

[Analysis](../skills/engine3/tests/check_grammar.py#L115).

Результат анализа одной точки входа: FIRST/FOLLOW/SELECT и LL(1)-таблица.

| Поле | Тип | Значение по умолчанию |
|---|---|---|
| [start](../skills/engine3/tests/check_grammar.py#L123) | `str` | `обязательно` |
| [productions](../skills/engine3/tests/check_grammar.py#L124) | `list[Production]` | `обязательно` |
| [first](../skills/engine3/tests/check_grammar.py#L125) | `dict[str, set[str]]` | `обязательно` |
| [follow](../skills/engine3/tests/check_grammar.py#L126) | `dict[str, set[str]]` | `обязательно` |
| [select](../skills/engine3/tests/check_grammar.py#L127) | `dict[int, set[str]]` | `обязательно` |
| [table](../skills/engine3/tests/check_grammar.py#L128) | `dict[tuple[str, str], list[int]]` | `обязательно` |
| [left_recursive](../skills/engine3/tests/check_grammar.py#L129) | `set[str]` | `обязательно` |
| [nonproductive](../skills/engine3/tests/check_grammar.py#L130) | `set[str]` | `обязательно` |

| Метод / сигнатура | Контракт или пояснение |
|---|---|
| [conflicts(self) -> dict[tuple[str, str], list[int]]](../skills/engine3/tests/check_grammar.py#L133) | Возвращает ячейки LL(1)-таблицы с несколькими подходящими продукциями. |
| [ok(self) -> bool](../skills/engine3/tests/check_grammar.py#L137) | Признак успешного результата. |

### Функция sequence_first

[sequence_first(sequence: tuple[str, ...], first: dict[str, set[str]]) -> set[str]](../skills/engine3/tests/check_grammar.py#L141)

Вычислить FIRST цепочки, проходя через все nullable-символы в её начале.

### Функция analyze

[analyze(grammar: Grammar, start: str) -> Analysis](../skills/engine3/tests/check_grammar.py#L152)

Построить множества и таблицу для достижимой части выбранной грамматики.

### Функция token_terminals

[token_terminals(tokens: list[Token]) -> list[str]](../skills/engine3/tests/check_grammar.py#L233)

Refine contextual keyword spellings; retain the engine's shared SYMBOL.

### Функция accepts

[accepts(analysis: Analysis, terminals: list[str]) -> bool](../skills/engine3/tests/check_grammar.py#L240)

Независимо распознать поток LL(1)-таблицей, без вызова ручного Parser.

### Функция report

[report(grammar: Grammar) -> dict](../skills/engine3/tests/check_grammar.py#L268)

Вспомогательная функция подсистемы; место в алгоритме раскрыто в связанной главе.

### Функция main

[main() -> int](../skills/engine3/tests/check_grammar.py#L295)

Внешняя точка запуска/вывода результата.


## Сводка охвата

В карту включено 52 Python-файлов, 128 классов и 59 функций верхнего уровня. Методы перечислены у своих классов, внутренние рабочие классы начинаются с подчёркивания. Публичные API не сводятся к каждому из этих помощников: договорённости о вызове и результате описаны в главах подсистем.

---

[Оглавление](README.md) · [← 24](24-verification.md)
