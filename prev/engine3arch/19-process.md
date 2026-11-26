# 19. Машина состояний и проверки стадий

StateMachine соединяет явную таблицу переходов и проверки нужных материалов. Она не загружает файлы и не выполняет архивирование. Prepare возвращает новый spec и действие операции, только когда событие допустимо и проверки завершились успешно.

## Rule и центральная таблица

Rule содержит target, check, confirmation, action и необязательную новую route. `_rules` строит TRANSITIONS по ключу `(Route, Stage, Event)`. Словарь опубликован через MappingProxyType. Full имеет отдельный approve-spec, quick — expand до CLOSED; обратные события задаются для всех допустимых стадий своего маршрута.

| Поле Rule | Смысл |
|---|---|
| target | Целевая Stage |
| check | Уровень spec/plan/results/close либо отсутствие проверки прямого пакета |
| confirmation | Требуется ли явное подтверждение человека |
| action | update, close или reopen для слоя операций |
| route | Новая Route при expand |

Required_materials получает spec и запрос и выводит состав загрузки из той же Rule. Это подсказка операции, а не самостоятельное разрешение перехода. Окончательная диагностика и решение остаются у prepare.

## Prepare по шагам

Сначала Validator проверяет spec, затем читаются Route и Status. Отсутствующая запись TRANSITIONS даёт process.event. Для reopen требуется явное интеграционное исключение до принятия PR; такой контекст вне возврата из CLOSED также ошибочен. Для согласований confirmed должен быть именно True.

Если Rule требует check, создаётся StageChecker. Он возвращает проверенный view и DeltaBatch либо диагностику. После этого Status/Route заменяются в отдельном дереве spec, и новое дерево ещё раз проверяется по схеме. Исходный spec и метаданные базы не меняются.

PreparedTransition.spec содержит уже новое состояние, а его view — проверенный пакет до смены Status. Это осознанный контракт подготовки. Операция использует новый spec для файла, а view — для знаний/ссылок; клиент не должен считать view уже записанным архивом CLOSED.

## StageChecker: общая часть прямого перехода

Check проверяет, что переданные завершённые spec имеют CLOSED, требует точную базу, строит текущий Workspace, проверяет весь архив против main, затем проверяет Based-on и применяет delta. Context требует, чтобы выбранные завершённые зависимости покрывали актуальные heads. Неизвестные или повторные Based-on отклоняются.

Для уровня spec на этом достаточно. Для plan требуется plan правильного type в папке текущего spec. Для results/close нужен testrun из той же папки. Ненужные ранней стадии материалы не загружаются и не становятся случайной причиной блокировки.

Перед close дополнительно HistoryChecker сравнивает предполагаемый main с будущим архивом, содержащим F. Эта проверка не заменяет последующую файловую запись.

## Почему plan/testrun добавляются после delta

Их ссылки могут вести к новому X или удаляемому X. Если включить план в исходный main до применения, будущая цель ещё отсутствует. StageChecker сначала строит результат delta, затем добавляет материалы и повторно разрешает граф с контекстом removed.

Coverage в обоих маршрутах собирает изменённые Requirement/Element, включая удаляемых потомков каскада, и цели Task.Implements. Для удаляемого объекта допускается покрытие его удаляемым предком. Для обычного изменения независимого потомка такое наследование не действует. Тип Header всё равно должен быть разрешён Registry; текущий plan его не включает.

Results сопоставляет все Task именно данного plan с Check данного testrun. Чужая Task, повтор Check, Result failed, отсутствие Check и Task не done имеют отдельные диагностики. Несколько проверок одной Task описываются вместе в теле одной актуальной Check.

## Возврат и проверка перехода

Обратная Rule не запускает StageChecker и не требует совместимой delta. Validator spec, допустимость события и ReopenContext остаются обязательными. Файловую подготовку main/материалов выполняет операция.

`Operations.execute` вызывает `prepare` для проверки перехода и материалов, затем записывает результат. Ошибка проверки блокирует запись. Предпросмотр использует тот же `prepare` без `commit`; подтверждение для согласуемых событий остаётся обязательным.

| Правило | Исполнитель | Проверка |
|---|---|---|
| Нельзя пропустить/повторить стадию | TRANSITIONS | [test_illegal_skips_repeats_and_quick_stage_are_rejected](../skills/engine3/tests/test_process.py#L154) |
| Подтверждение относится к событию | StateMachine.prepare | [test_confirmation_is_required_for_each_approval_and_closing](../skills/engine3/tests/test_process.py#L147) |
| Нужны только материалы текущей стадии | required_materials/check | [test_spec_approval_ignores_unneeded_invalid_plan_and_testrun](../skills/engine3/tests/test_process.py#L160) |
| Одна passed Check для каждой done Task | StageChecker.results | [test_task_must_be_done_and_have_exactly_one_passed_check](../skills/engine3/tests/test_process.py#L201) |
| Возврат допускает конфликт | Отсутствие прямого check у Rule | [test_delta_conflict_blocks_forward_transition_but_not_return](../skills/engine3/tests/test_process.py#L252) |
| CLOSED открывается только для согласованного исключения | ReopenContext | [test_closed_can_only_reopen_for_integration_before_acceptance](../skills/engine3/tests/test_process.py#L287) |

Код: [machine.py](../skills/engine3/core/process/machine.py), [checks.py](../skills/engine3/core/process/checks.py). Проверки: [test_process.py](../skills/engine3/tests/test_process.py), CLI — [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 18](18-history.md) · [20 →](20-operations.md)
