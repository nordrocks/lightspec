# 08. Контракты фаз, результаты и диагностика

Каждая фаза добавляет определённое знание о данных. Это знание важно называть точно. `ParseResult.ok` означает, что получен AST, но не что документ соответствует формату. `ValidationResult.ok` подтверждает локальную схему, но не существование целей ref. `PreparedTransition` подтверждает подготовку процесса, но не запись файлов.

## Лестница результатов

| Исполнитель | Вход | Выход при успехе | Следующий потребитель |
|---|---|---|---|
| Lexer | Source/Span и режим | LexResult.tokens с EOF | Parser |
| Parser | Текст документа/схемы | DocumentSyntax/FormatSyntax | Валидатор/компилятор |
| SchemaCompiler | Все определения форматов | SchemaCatalog | Валидатор, фабрика, schema CLI |
| DocumentValidator | Полный DocumentSyntax | Bindings и PendingReference | WorkspaceBuilder |
| WorkspaceBuilder | Полные документы, история ID | Workspace с разделёнными views | Запросы, delta, процесс |
| DeltaCompiler | Raw delta и ID F | DeltaBatch | DeltaApplier/HistoryChecker |
| DeltaApplier | Workspace, Batch-вход, BaseSnapshot | Новый Workspace и removed | StageChecker/операции |
| HistoryChecker | Main и завершённые пакеты | Expected/removed/heads | Проверки процесса и authoring |
| StateMachine | Spec, событие, evidence | PreparedTransition | Operations |
| Operations.prepare | Снимок файлов и запрос | PreparedOperation/FileTransaction | StoragePort.commit |
| FileStorage.commit | Ожидаемый снимок и FileChange | WriteReceipt | Ответ операции/CLI |

Некоторые результаты намеренно содержат диагностические промежуточные данные. Lexer оставляет накопленные токены при ошибке, Validator — уже найденные bindings/references. Пользователь обязан смотреть ok; частичные списки не являются корректным проектным состоянием. У Parser при ошибке tree=None, у компилятора catalog=None, у Builder workspace=None.

## Диагностика и исключения

Diagnostic содержит code, message, основной Span и related-позиции. У ошибки повторного имени основной диапазон указывает на повтор, related — на исходное объявление. Span ссылается на Source, поэтому ошибка вложенного Registry не теряет координаты внешнего файла.

| Префикс/тип | Где возникает |
|---|---|
| lex.*, parse.* | Символьная и структурная форма |
| schema.*, doc.*, create.* | Декларация, документ, запрос создания |
| workspace.*, query.* | Индексы, связи и запросы |
| delta.*, history.*, process.* | Применение, происхождение и стадия |
| author.*, operation.*, storage.* | Организация файловых запросов и запись |
| cli.input | Аргументы, JSON или внешнее чтение |

`_LexError` и `_ParseError` прерывают один внутренний проход и превращаются в Diagnostic. `StringLiteralError` несёт абсолютный offset. `QueryError` содержит Diagnostic запроса. На внешней границе StorageError переносит code/path, InvalidDocuments — список предметных диагностик, InputError — ошибку транспортного входа. CLI преобразует их в JSON и код 1.

Например, `Type: "operation"` даёт `doc.value_type`, отсутствующий ID цели — `workspace.reference_missing`, устаревший Previous — `delta.previous`, сторонняя файловая правка — `storage.external_change`. Исправлять их нужно на разных уровнях, сохраняя конкретную причину.

## Три режима when

Валидатор различает истинное условие, ложное и неизвестное. Неверный enum-контроллер даёт None, поэтому зависимые ошибки подавляются. None здесь не записываемое значение документа, а внутреннее состояние проверки. Оно не превращается в строку `None` или пустой обязательный раздел.

## Владение и снимки

Source/Span неизменяемы и при deepcopy сохраняют связь с тем же исходником. AST и некоторые списки результатов изменяемы. Builder публикует производные индексы как снимок; изменение дерева после сборки требует новой сборки.

FileSnapshot хранит bytes и режим каждого существующего файла в scopes. Отсутствие файла представлено отсутствием ключа, а у FileChange — before/after=None. Пустой файл имеет FileImage(b"") и остаётся существующим. Это различие влияет на создание, удаление, проверку повтора и восстановление.

Полный справочник полей и методов расположен в [главе 25](25-code-atlas.md). Применение этих контрактов по шагам показано в [трассах](23-traces.md).

---

[Оглавление](README.md) · [← 07](07-workflows.md) · [09 →](09-models.md)
