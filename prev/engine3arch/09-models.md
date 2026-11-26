# 09. Реализация общих моделей

Модели находятся в `core/models` и определяют язык обмена между подсистемами. В них нет чтения файлов, компилятора схем или обработчиков команд. Например, Parser создаёт `PartSyntax`, Validator добавляет `PartBinding`, а WorkspaceBuilder создаёт `ObjectNode`, ссылающийся на тот же узел и его схему.

## Исходник и диапазон

[Source и Span](../skills/engine3/core/models/source.py) неизменяемы. Source хранит name, text, bom и вычисленные line_starts/newline/final_newline. Name служит подписью диагностики и сам по себе не открывает файл. Начальный BOM отделяется от text. Координата вычисляется бинарным поиском по началам строк.

Span хранит source/start/end и задаёт полуоткрытый диапазон. Его text — срез исходника, location — начало с нумерацией строк и столбцов от единицы. Source/Span переопределяют deepcopy, возвращая тот же объект: новая версия AST сохраняет связь с первоначальным текстом.

```python
from skills.engine3 import Source
source = Source("example.md", "АБ\r\nВ")
assert source.span(0, 2).text == "АБ"
assert source.location(4) == (2, 1)
```

Индекс 4 — смещение в символах, включая оба символа CRLF. Это не UTF-8 byte offset и не визуальная ширина строки.

## Синтаксические значения

| Класс | Содержимое и роль |
|---|---|
| SymbolSyntax / StringSyntax | Декодированный text и позиция; форма symbol/string сохраняется различной |
| ReferenceSyntax | Label, target и отдельные диапазоны подписи/адреса |
| CountSyntax | Minimum/maximum; None у maximum означает `*` |
| ConditionSyntax | Имя свойства и список альтернатив enum |
| ValueSyntax | Упорядоченный список атомов без внешнего контейнера в тексте |
| AnnotationItemSyntax | Имя и значение; value=None обозначает флаг |
| AnnotationSyntax | Список элементов с повторами до семантической проверки |

Все они определены в [values.py](../skills/engine3/core/models/values.py). Список вместо словаря нужен, чтобы не потерять повторное свойство/аннотацию до диагностики. Source Span может отсутствовать у данных, созданных программно.

## Два AST с общей частью

[trees.py](../skills/engine3/core/models/trees.py) использует `PartSyntax[P]`: тип параметра выбирает строку обычного свойства или объявления. У части есть level, title, annotation, properties, body, children и span. Body содержит TextSyntax и буквальные CodeBlockSyntax. Диапазон части охватывает потомков, а body — только своё тело.

DocumentSyntax содержит корни документа или raw delta. FormatSyntax содержит шапку объявления формата, enum и корни дерева деклараций. PropertySyntax хранит ValueSyntax; PropertyDeclarationSyntax — выражение типа. QualifiedNameSyntax, NamedTypeSyntax, RefTypeSyntax и ListTypeSyntax представляют ещё не разрешённые имена/типы. EnumDeclarationSyntax хранит объявление перечисления.

CodeBlockSyntax неизменяем и хранит raw, content, info, marker, length, closed и диапазоны открытия/содержимого/закрытия. При редактировании кода заменяется целый буквальный фрагмент.

## Семантическая схема

[schemas.py](../skills/engine3/core/models/schemas.py) содержит уже разрешённые структуры. TextType, EnumType, ReferenceType и ReferenceListType задают допустимые значения, ReferenceTarget — тип цели. Cardinality описывает минимум/максимум, When — разрешённое условие.

PropertySchema объединяет имя, тип, count и when. PartSchema — дерево роли/заголовка/идентичности/свойств/детей. Schema содержит один корень и локальные enum; SchemaCatalog — набор совместно проверенных форматов. Walk обходит объявления, а не экземпляры документа.

ValidationResult содержит bindings, references и diagnostics. PartBinding связывает экземпляр PartSyntax с PartSchema; PendingReference переносит оформленную ссылку и ожидаемый тип на междокументную фазу. PartInput задаёт авторские данные фабрики. CreationResult возвращает дерево и выданные ID. CompileResult публикует весь каталог только при успехе.

## Рабочее состояние

| Класс | Значимая связь |
|---|---|
| DocumentInput | Логический path + tree + явные origins проекции |
| WorkspaceDocument | Проверенный документ, format и ValidationResult |
| ObjectNode | ID → документ, PartSyntax, PartSchema, Parent, heading_path и Source |
| Relation | Source/target ObjectNode и точный контекст owner/schema/property/value |
| NavigationLink | Авторская doc-навигация, отделённая от Relation |
| ReferenceLabelUpdate | Нужная подпись цели, без мутации дерева при чтении |
| WorkspaceView | Одно состояние с documents/objects/relations/outgoing/incoming/removed |
| IdIndex | Occurrences, declarations и занятые ID во всех состояниях/истории |
| Workspace | Каталог, именованные views, индекс ID и сырая история |

IdentityDeclaration представляет свидетельство создания/версии/удаления; HistoryInput связывает такую raw delta с владельцем F. Они не являются командами применения. WorkspaceResult сообщает успех полной сборки.

ObjectContent выдаёт свою проекцию и детей отдельно. SearchHit/SearchPage оформляют поиск. ContextCursor хранит view, порядок ID, связи и offset; ContextPage — текущие объекты, связи, продолжение и требуемый бюджет. Эти классы определены в [workspace.py](../skills/engine3/core/models/workspace.py).

## Delta, процесс и файловые данные

DeltaRecord/DeltaBatch отделяют одну операцию от пакета; ObjectVersion — собственную версию от физического дерева. BaseSnapshot содержит точный view/commit, FeatureHistory — завершённый spec и delta. DeltaCompileResult, DeltaResult и HistoryResult несут результаты соответствующих проверок.

Route/Stage/Event описывают процесс. TransitionRequest содержит событие и контекст подтверждения, StageEvidence — необходимые материалы, PreparedTransition — целевой spec/view/action до записи. ReopenContext задаёт интеграционное исключение, TransitionResult — успех подготовки.

FileImage, FileSnapshot, FileChange, FileTransaction, WriteReceipt, PreparedOperation, WorkspaceLayout, OperationResult и ChangeInput принадлежат уже `operations/models.py`. Они описывают файловый запрос и его результат, поэтому ядро их не импортирует.

Полный перечень полей и сигнатур каждой модели находится в [атласе](25-code-atlas.md). Сервисная сторона этих связей начинается со [сканирования текста](10-lexer.md).

---

[Оглавление](README.md) · [← 08](08-contracts.md) · [10 →](10-lexer.md)
