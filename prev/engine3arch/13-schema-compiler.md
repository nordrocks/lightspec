# 13. Загрузка Registry и компиляция схем

На этой фазе синтаксические имена становятся разрешёнными типами и правилами. `NamedTypeSyntax("state")` ещё не говорит, существует ли state. `PropertySchema` уже содержит конкретный TextType, EnumType или тип ссылки, а PartSchema — проверенные ограничения своего дерева.

Путь состоит из двух независимых шагов: FormatLoader извлекает объявление из Markdown, SchemaCompiler совместно компилирует весь набор. Открытие файлов находится во внешнем load_catalog, а не внутри компилятора.

## FormatLoader: сохранить исходные координаты

Loader принимает Source или уже разобранный DocumentSyntax. Он находит ровно один прямой раздел `## Registry` и ровно один прямой CodeBlockSyntax с info=lightspec в его body. Вложенный блок где-то в примере не заменяет декларацию.

Затем Parser.parse_schema получает block.content_span. Вложенный разбор сохраняет Source внешнего файла. Лексические/синтаксические ошибки объявлений переписываются с префиксом schema, координаты остаются первоначальными.

Снаружи load_catalog читает .md-файлы с lightspec-fence, поддерживая обратные кавычки и тильды. Он собирает определения и передаёт их одним вызовом компилятора. Порядок имён файлов не определяет, какой формат разрешится раньше другого.

## Фазы _Compilation

| Шаг | Что появляется | Почему порядок важен |
|---|---|---|
| Объявить type и enum | Таблицы asts/enums | Межформатные имена известны до разрешения |
| Построить деревья | Schema и PartSchema | Отложенные ref-цели могут смотреть в более поздний формат |
| Проверить when | Разрешённый enum-контроллер и альтернативы | Нельзя вычислять условие по неизвестному свойству |
| Проверить ref-цели | Формат/единственная адресуемая роль | Concrete ID остаются следующей фазе |
| Опубликовать каталог | SchemaCatalog | При любой диагностике catalog=None |

Публичный SchemaCompiler лёгкий; всё состояние запуска хранится в `_Compilation`. В частности, asts/enums/schemas и diagnostics не являются глобальными кэшами.

## Что отклоняет компилятор

У схемы один корень уровня 1, Header обязан быть identifiable, count корня равен 1. Вложенные уровни увеличиваются на единицу. `<text>` поддерживается только как целый заголовок. Body допускает none/optional/required; сам AST декларации не должен содержать Markdown-тело.

Частям доступны count 1, 0..1, 1..*, 0..*, свойствам — 1 и 0..1. Два свободных заголовка, одинаковые фиксированные заголовки или одинаковые label у одного родителя неоднозначны и запрещены независимо от when. Поэтому сначала выбирается роль, затем применяется условие.

Built-in text/ref/list/enum не переопределяются. Именованный тип ищется локально у владельца либо по явной квалификации `format.name`. Строковые члены enum не проходят ещё Parser. Повтор значения enum диагностируется с исходной позицией.

## Разрешение ссылочных типов

`ref(contract.Element)` не ищет Element X. Оно проверяет, что формат contract объявлен, метка Element разрешается единственным образом во всём формате и эта часть identifiable. Метки могут совпадать в разных ветвях, но тогда квалифицированная ref-цель неоднозначна.

Например, изменение registry plan на `ref(contract.Missing)` отклоняется до открытия документов проекта. Лишь валидный ReferenceTarget передаётся в PendingReference, а concrete ID разрешает WorkspaceBuilder.

## Annotations как общий механизм

Annotations.read получает набор allowed/required от вызывающего компонента. Он сохраняет первое значение при повторе, сообщает duplicate/unknown/missing и связывает позиции. Конкретную форму count/body/when проверяет компилятор. Тот же класс обслуживает документы и delta с другими наборами разрешённых имён.

| Правило | Исполнитель | Проверка |
|---|---|---|
| Порядок загрузки не влияет на ссылки типов | `_Compilation.run` | [test_prototype_schemas_and_examples_work_together_in_any_load_order](../skills/engine3/tests/test_formats.py#L104) |
| Не публиковать ошибочный каталог | SchemaCompiler.compile | [test_definitions_are_checked_before_a_catalog_is_published](../skills/engine3/tests/test_formats.py#L140) |
| Неявного импорта enum нет | value_type | [test_qualified_enums_are_resolved_but_never_imported_implicitly](../skills/engine3/tests/test_formats.py#L185) |
| When использует ближайший объявленный контекст | check_condition | [test_conditions_use_the_declared_immediate_context](../skills/engine3/tests/test_formats.py#L196) |
| Ссылочная роль единственна и адресуема | check_reference_targets | [test_reference_labels_are_scoped_to_parent_and_must_resolve_uniquely](../skills/engine3/tests/test_formats.py#L219) |

Исходники: [loader.py](../skills/engine3/core/formats/loader.py), [compiler.py](../skills/engine3/core/formats/compiler.py), [annotations.py](../skills/engine3/core/formats/annotations.py). Проверки: [test_formats.py](../skills/engine3/tests/test_formats.py). Каталог используют [Validator и Factory](14-validation-factory.md).

---

[Оглавление](README.md) · [← 12](12-serialization.md) · [14 →](14-validation-factory.md)
