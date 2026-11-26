# 23. Сквозные трассы выполнения

Эта глава соединяет статические компоненты предыдущих глав с конкретными путями данных. A — исходная завершённая фича, F — новая, G — независимая, H/X — Header/Element контракта. Имена методов относятся к текущему коду и связаны с определениями в [атласе](25-code-atlas.md).

## Трасса 1. Из текста в разрешённую связь

Пусть в Element X записано `Input: [Model](ref:0000000000000003)`. Внутри Lexer метод `_Scanner.reference` выделяет label и target. Внутри Parser метод `_Reader.reference` создаёт ReferenceSyntax, а `_Reader.value` — ValueSyntax. Наличие Model пока не известно.

DocumentValidator выбирает схему по type Header. `_Validation.value` проверяет list(ref), форму ID и собирает PendingReference со своим owner и ожидаемым contract.Element. WorkspaceBuilder индексирует все ObjectNode данного view и только затем разрешает ссылку. Успех создаёт Relation от X к модели; отсутствие цели даёт workspace.reference_missing и не публикует Workspace.

| Граница | Представление |
|---|---|
| Текст | Подпись, ref:адрес и служебная строка |
| Lexer | Токены с абсолютными Span |
| Parser | ValueSyntax/ReferenceSyntax |
| Validator | PendingReference с ReferenceType |
| Builder | Relation с ObjectNode source/target |
| Query | Компактный JSON ребра или собственный Markdown |

Тот же `Type: "model"` остановится раньше, на doc.value_type. Синтаксис строки корректен, но enum требует SymbolSyntax. Это объясняет, почему один общий «валидатор Markdown» не заменяет цепочку фаз.

## Трасса 2. Создание фичи и выдача ID

1. CLI read_json/part_input превращают авторские Context/Scope в PartInput.
2. Exported_base читает предоставленный агентом экспорт и проверяет его main/архив, формируя BaseSnapshot.
3. Authoring.create_feature проверяет receipt ключа до новой генерации ID.
4. `_snapshot` читает текущие main/archive/active; `_context` строит Workspace и проверяет историю.
5. `_current_base` проверяет соответствие базы актуальным версиям знаний и набору завершённых spec.
6. `_occupied` собирает объявленные ID, затем DocumentFactory создаёт spec с новым ID и заполненными метаданными.
7. Serializer возвращает UTF-8-текст; `_commit` создаёт FileChange только для нового spec.
8. FileStorage проверяет исходный снимок, сохраняет журнал, записывает файл и квитанцию.

Здесь нет выдачи порядкового номера папки или запроса Git из движка. Новый случайный ID выдаётся лишь после получения контекста; внешнее резервирование не создаётся до файловой записи.

## Трасса 3. Чтение предполагаемого состояния F

```mermaid
sequenceDiagram
    participant CLI
    participant Ops as Operations
    participant Store as StoragePort
    participant Reader as SnapshotReader
    participant Core as Builder / HistoryChecker / DeltaApplier
    participant Query as WorkspaceQueries
    CLI->>Ops: load(slug, base)
    Ops->>Store: snapshot(main, archive, active F)
    Store-->>Ops: FileSnapshot
    Ops->>Reader: knowledge, completed, spec, deltas
    Reader-->>Ops: DocumentInput / FeatureHistory
    Ops->>Core: build main; check archive; apply delta
    Core-->>Ops: main + separate view F + removed
    Ops->>Core: build view F with plan/testrun
    Ops-->>CLI: WorkspaceResult
    CLI->>Query: get/search/context in F
    Query-->>CLI: data / page / cursor
```

Plan добавляется после применения: он может ссылаться на новый X или удаляемую цель. Main остаётся исходным, view F — отдельным. При ошибке result.workspace=None; индексы частично построенного состояния не становятся успешным ответом.

## Трасса 4. Согласование и переход

После подтверждения материалов агент вызывает `transition approve-plan` с `confirmed`. `Execute` проверяет квитанцию, затем `prepare` получает файловый снимок. Машина состояний проверяет допустимость события, `StageChecker` — знания, `delta`, `plan` и условия профиля. При ошибке возвращаются диагностики без записи; при успехе `commit` сохраняет новую стадию.

Предпросмотр вызывает тот же `prepare` без записи. Он не симулирует подтверждение пользователя. Достоверность переданного подтверждения обеспечивает агент.

## Трасса 5. Закрытие F

Предположим, F находится в IMPLEMENTED, Task done и каждый Check passed. Содержательная delta уже принята, реализация проверена, человек подтвердил результат.

| Шаг | Вызов / результат | Что ещё не произошло |
|---|---|---|
| 1 | CLI → TransitionRequest(CLOSE, confirmed=True) | Файлы не изменены |
| 2 | execute → replay(id, intent) | Source F ещё не является доказательством закрытия |
| 3 | prepare → FileSnapshot и необходимые AST | Длительная запись ещё не началась |
| 4 | StateMachine → Rule уровня close | Status ещё в исходном spec |
| 5 | StageChecker → история/main, контекст, точная база | Delta не применена к диску |
| 6 | DeltaApplier → полный view F | Исходные деревья сохранены |
| 7 | HistoryChecker → проверка будущего архива с F | F ещё не опубликована в archive |
| 8 | plan/testrun → покрытия и passed для всех done Task | Формальная готовность не заменяет запись |
| 9 | StateMachine → отдельный spec CLOSED | Это PreparedTransition |
| 10 | Operations → main-проекция, подписи, архив всех материалов | Это FileTransaction |
| 11 | FileStorage → lock, снимок, pending-журнал | Есть данные восстановления |
| 12 | `_run` → шаги и проверка полного финала | Промежуточный успех не сообщается |
| 13 | committed → receipt → удалить журнал | Только теперь пакет согласован на диске |
| 14 | WriteReceipt → OperationResult → JSON | Можно сообщить committed |

Последовательность файлов не является одной общей атомарной заменой. Если процесс остановится между шагами, новый обычный запрос увидит журнал. Recovery продолжит по прямым копиям, не выдавая частичный main за независимые чужие изменения.

## Трасса 6. Конфликт Previous и явный refresh

A записала X. F подготовила MODIFIED X с Previous A и собственным новым содержимым. Тем временем G опубликовала новую версию X. Текущий main имеет Source G; старый экспорт F по-прежнему содержит X/A.

При обычном apply `Previous != current.Source`, поэтому возвращается delta.previous. Ни новый fetch агента, ни совпавший путь не меняют эту проверку. При необходимости агент выполняет revise-spec, пересматривает изменение F в DRAFT и подготавливает новый экспорт.

Refresh проверяет старый commit против spec, новый — против актуального main/архива. Исходное применение со старой базой фиксирует пересечение. Reviewed разрешён лишь как явное утверждение пересмотра в DRAFT. В копиях Previous становится G, Based-on отражает новые heads, Base-commit — новый SHA. Полный результат проверяется с новой базой и материалами. При любой ошибке старые файлы остаются прежними.

При REMOVED H измениться может только набор потомков: Source родителя остаётся A. Неудачное исходное применение всё равно требует пересмотра, поэтому новый ребёнок не попадает молча в обновлённый каскад.

## Трасса 7. Прерывание и восстановление

Пусть FileChange для двух файлов уже выполнены, третий ещё прежний. Pending-журнал содержит before/after для всех трёх и исходный состав зависимостей. Обычные чтения/записи получают storage.recovery_required.

Recover сначала проверяет весь scope. Если первый/второй равны after, а третий before, можно завершить или откатить. Если пользователь изменил первый в третью версию, восстановление останавливается и сохраняет её. После разрешения расхождения повтор recover использует тот же журнал.

При остановке после durable committed, но до receipt, операция уже имеет проверенный финал. Восстановление завершит квитанцию и не превратит её в обычный rollback. При остановке посреди rollback по умолчанию продолжается сохранённое направление rollback.

## Трасса 8. Повторное открытие до принятия PR

Агент имеет локально закрытую F и принятую независимую G. Он подготавливает main без собственного применения F, содержащий G, выбирает событие пересмотра и передаёт ReopenContext. StateMachine разрешает целевую стадию, не требуя заранее исправленной delta F.

Operations исключает F из проверяемого остающегося архива и проверяет подготовленный main. Он должен соответствовать этому архиву, включая доступность целей Based-on. Затем одна файловая операция заменяет main, возвращает материалы F в active и записывает нужный Status. Прежние Previous/Based-on/Base-commit и работа F сохраняются до последующего refresh.

## Где проверяется

| Трасса | Проверка |
|---|---|
| Язык и собственное содержимое | [test_document_values_body_code_and_roundtrip](../skills/engine3/tests/test_syntax.py#L53); [test_get_returns_own_nonidentified_parts_and_lists_independent_children](../skills/engine3/tests/test_workspace.py#L360) |
| Новая версия X и отдельный view | [test_modify_without_ancestors_preserves_independent_sources_and_input](../skills/engine3/tests/test_delta.py#L141) |
| Полный CLI-проход | [test_full_cycle_creates_ids_metadata_checks_queries_and_closes](../skills/engine3/tests/test_cli.py#L89) |
| Complete/rollback файлов | [test_crashes_before_and_after_every_file_step_can_complete](../skills/engine3/tests/test_storage.py#L83); [test_rollback_restores_every_previous_file_and_mode](../skills/engine3/tests/test_storage.py#L102) |
| Reopen с сохранением G | [test_reopen_preserves_independent_accepted_feature_and_old_metadata](../skills/engine3/tests/test_operations.py#L275) |
| Refresh по новой версии и каскаду | [test_refresh_of_changed_object_requires_explicit_review_in_draft](../skills/engine3/tests/test_cli.py#L347); [test_refresh_does_not_silently_accept_new_children_of_a_removed_parent](../skills/engine3/tests/test_cli.py#L363) |

Подсистемные проверки объединены в [следующей главе](24-verification.md).

---

[Оглавление](README.md) · [← 22](22-cli.md) · [24 →](24-verification.md)
