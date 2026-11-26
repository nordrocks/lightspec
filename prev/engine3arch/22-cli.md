# 22. CLI, JSON и внешние входы

CLI — внешний адаптер одного Python-процесса. Он выбирает Registry, строит сервисы, преобразует аргументы/JSON в модели и печатает компактный результат. Переходы, покрытия и матрица delta определяются вызываемыми компонентами, а не копией правил в argparse.

## Точка входа и сборка

`__main__.py` поддерживает запуск как модуля репозитория и как установленного каталога engine3 рядом с formats. В режиме каталога в sys.path добавляется родитель пакета, после чего используются относительные импорты. Тест копирует runtime вне репозитория и запускает его из другого рабочего каталога.

Arguments переопределяет error, чтобы ошибочные параметры превращались в InputError. Arguments/arguments объявляют команды, dispatch создаёт нужные зависимости, main перехватывает ожидаемые ошибки и возвращает код 0/1. Обычный --help остаётся argparse-помощью.

| Внешний шаг | Внутренний адресат |
|---|---|
| schema | load_catalog → SchemaCatalog → schema_part/value_type |
| validate | Parser → DocumentValidator или DeltaCompiler |
| new/create/delta/id/refresh | Authoring |
| check/transition | Operations и StateMachine |
| search/get/relations/context/graph | Operations.load → WorkspaceQueries |
| recover | FileStorage.recover без загрузки Registry |

Recovery вызывается до load_catalog. Повреждённый файл формата не должен мешать завершить уже подготовленные файловые изменения.

## JSON как транспорт

Read_json читает файл либо stdin. Part_input принимает только label/title/body/properties/children. Обычная строка становится StringSyntax, `{symbol: ...}` — SymbolSyntax, `{ref: ..., label: ...}` — ReferenceSyntax. Непустой список превращается в ValueSyntax, вложенные/пустые формы отклоняются. Неизвестное поле не игнорируется молча.

Change_inputs преобразует список в ChangeInput с change/path/format/label/data/id/parent. Эти классы не являются сохранённой схемой документа: после преобразования всё равно работают фабрика, компилятор delta и контекстная проверка.

| Компонент вывода | Что он переносит |
|---|---|
| diagnostic | Code/message, исходную позицию и related |
| node/content | ID, роль, документ, Parent/Source, собственный Markdown и детей |
| relation | From/to, полный ключ свойства и пометку удаления |
| operation | Status/id/data; для preview — before/after bytes как text либо Base64 |
| schema_part/value_type | Скомпилированную схему без рекурсивных объектов Source/Span |

Search использует Serializer.reference, чтобы готовая Markdown-ссылка имела корректное экранирование скобок в заголовке. Выходной JSON не сериализует весь граф dataclass через asdict: это раздувало бы ответ и повторяло деревья/исходники.

## Экспорт Git-базы

ExportedFiles реализует чтение готового дерева без создания lock/journal в экспортированном каталоге. Его методы записи/повтора/восстановления явно возвращают storage.read_only. Exported_base проверяет полный SHA, загружает main/архив через Operations.load и возвращает BaseSnapshot.

Exported_main извлекает полный main для reopen. Оно не пытается самостоятельно отменить F или выполнить Git merge. Соответствие экспорта SHA и отсутствие параллельной правки экспорта обеспечивает агент.

## Views и переносимый курсор

Без --feature выбирается main. Для slug CLI находит ID Header текущего spec и выбирает view по нему. `--view main` явно возвращает main. Исходный и предполагаемый графы не объединяются случайно в один поиск.

Context_page кодирует параметры обхода, view, корневой ID, порядок ID и offset в Base64 JSON. При продолжении параметры восстанавливаются, Workspace загружается заново, состав обхода сравнивается и создаётся свежий Python ContextCursor нужного снимка. Лимиты порции можно увеличить.

Этот токен не содержит подтверждения человека, не хранит исторический snapshot и не разрешает последующий commit. При изменении состава обхода нужен новый запрос; при неизменном составе собственное содержимое читается актуальным.

## Подтверждение и предварительный просмотр

TransitionRequest формируется из event/confirmed и явного интеграционного исключения. Передача --before-pr-acceptance без --integration-conflict ошибочна. Для close/approve-* машина состояний требует подтверждения текущих материалов. Dry-run вызывает prepare и печатает набор, не вызывая commit.

`transition` выполняет проверку и переход одним вызовом. Ошибка проверки возвращает `diagnostics` без записи. `check` показывает состояние фичи либо проверяет записанный workspace. Достоверность переданного подтверждения обеспечивает агент.

| Поведение | Код | Проверка |
|---|---|---|
| Переносимая точка входа | `__main__`, dispatch | [test_directory_entry_point_survives_copying_outside_repository](../skills/engine3/tests/test_cli.py#L192) |
| Структурированные ошибки | main/Arguments | [test_invalid_input_arguments_and_schema_report_structured_errors](../skills/engine3/tests/test_cli.py#L160) |
| Полный цикл через runtime Registry | CLI → Authoring/Operations | [test_full_cycle_creates_ids_metadata_checks_queries_and_closes](../skills/engine3/tests/test_cli.py#L89) |
| Курсор продолжает без повторов | context_page | [test_context_cursor_continues_without_duplicates](../skills/engine3/tests/test_cli.py#L137) |
| Recovery не зависит от Registry | ранняя ветка dispatch | [test_recover_does_not_depend_on_the_current_registry](../skills/engine3/tests/test_cli.py#L202) |

Исходники: [cli.py](../skills/engine3/adapters/cli.py), [inputs.py](../skills/engine3/adapters/inputs.py), [__main__.py](../skills/engine3/__main__.py). Точные флаги и JSON-примеры — в [CLI.md](../skills/engine3/CLI.md), проверки — [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 21](21-storage.md) · [23 →](23-traces.md)
