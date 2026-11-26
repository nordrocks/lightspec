# 14. Проверка документов и фабрика объектов

DocumentValidator и DocumentFactory используют один SchemaCatalog. Первый сопоставляет существующее дерево со схемой, вторая строит дерево из содержательных PartInput. Благодаря этому допустимость результата создания не расходится с обычной проверкой документа.

## Обход _Validation

Validate создаёт `_Validation`, выбирает схему по type Header и спускается в дерево. Для каждой сопоставленной части сохраняется PartBinding. Проверяются уровень/заголовок, разрешённые аннотации, ID, собственное тело, свойства и дети.

Identity проверяет обязательность и форму id и локальные повторы во всём документе. Глобальную занятость и происхождение версий проверяет Workspace, а не этот локальный словарь.

Собственное required-body проверяется без тел дочерних частей. Непустой Fields не заменяет описание model Element. Body=none допускает только незначимый пробельный остаток, а не авторскую прозу.

## Свойства и when

Properties сначала группирует строки, сообщает неизвестные/повторные имена и проверяет enum-контроллеры. Затем вычисляет применимость, обязательность, типы и порядок. Это даёт три результата when: True, False и None.

При Type=model поле Input запрещено, Fields обязателен. При невалидном Type зависимые проверки пропускаются: причина уже находится в контроллере. Такое подавление не превращает неверный документ в корректный.

Value различает один StringSyntax для text, один SymbolSyntax для enum, одну ReferenceSyntax для ref и непустую последовательность ссылок для list(ref). Text должен быть непустым и однострочным. Ссылка проверяется на форму ID, однострочную подпись и повтор цели; оформленная ссылка становится PendingReference.

## Дети сопоставляются до проверки применимости

Fixed/free выбирают объявление по заголовку. Уже исчерпанный count, запрещающий when или нарушение порядка не переназначают узел другой роли. Второе Notes остаётся вторым Notes и даёт ошибку количества.

Ранг дочернего объявления должен возрастать или сохраняться: A,A,B допустимо при нужных count, A,B,A нарушает порядок. Количество проверяется для каждого конкретного родителя. Обязательный Scenario нужен каждому Requirement, а не один на весь документ.

## Создание по PartInput

DocumentFactory получает Validator, Parser и заменяемый id_provider. `_Creation` ведёт локальные occupied/ids/diagnostics. Create выбирает Schema.root, создаёт части в порядке объявлений, выдаёт ID адресуемым узлам и затем вызывает тот же Validator.

PartInput задаёт label, свободный title, properties, body и children. Фиксированный заголовок берётся из PartSchema. Необязательные дети появляются только при явных данных. Пропущенный обязательный раздел не заменяется пустой заглушкой: создание возвращает document=None и ids=().

Тело разбирается через тот же Parser под служебным заголовком. Заголовок вне ограждённого кода в data.body мог бы незаметно добавить часть, поэтому такая инъекция отклоняется. Части должны приходить через children.

## Собственная версия для delta

Compose_object выбирает адресуемую роль по format/label. Для MODIFIED ему передаётся прежний identifier, для нового объекта ID выдаётся фабрикой. Вложенные адресуемые children запрещены: их изменения оформляются отдельными записями.

Эта функция собирает собственную версию, поэтому она не проверяет полноту всего физического документа в изоляции. DeltaApplier вставляет результат в контекст, сохраняет независимых потомков и проверяет полное дерево. CreationResult здесь описывает успешную композицию; окончательное решение о применимости принимает вызывающая операция до записи.

Например, MODIFIED Header контракта с новым собственным описанием не должен копировать неизменённый обязательный Element. Полная проверка Header без контекста ошибочно сочла бы отсутствие Element удалением. Разделение compose/apply устраняет эту путаницу.

| Гарантия | Исполнитель | Проверка |
|---|---|---|
| Неверный контроллер не даёт каскад зависимых ошибок | `_Validation.properties` | [test_invalid_discriminators_do_not_cause_dependent_errors](../skills/engine3/tests/test_formats.py#L257) |
| Фиксированный заголовок не меняет роль из-за count/when | children | [test_fixed_heading_wins_even_if_forbidden_or_count_is_exhausted](../skills/engine3/tests/test_formats.py#L267) |
| Ссылки проверяются по форме до существования | value | [test_reference_shape_is_checked_but_existence_is_deferred](../skills/engine3/tests/test_formats.py#L297) |
| Ошибочное создание не публикует дерево и ID | `_Creation.run` | [test_missing_and_forbidden_data_do_not_produce_a_document_or_ids](../skills/engine3/tests/test_formats.py#L350) |
| Body не вводит части в обход children | `_Creation.part` | [test_body_is_parsed_with_same_lexer_and_cannot_inject_parts](../skills/engine3/tests/test_formats.py#L369) |
| Собственная версия Header сохраняет Element | compose_object → DeltaApplier | [test_modified_header_does_not_require_or_rewrite_independent_element](../skills/engine3/tests/test_cli.py#L245) |

Код: [validator.py](../skills/engine3/core/formats/validator.py), [factory.py](../skills/engine3/core/formats/factory.py). Проверки: [test_formats.py](../skills/engine3/tests/test_formats.py), [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 13](13-schema-compiler.md) · [15 →](15-workspace.md)
