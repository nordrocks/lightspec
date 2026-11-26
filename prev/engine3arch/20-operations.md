# 20. Операции: загрузка, создание, закрытие и refresh

Слой operations связывает файлы и ядро, оставаясь независимым от конкретного файлового адаптера. Он объявляет StoragePort, получает снимок, разбирает документы, вызывает проверки и готовит bytes для записи. Прямого `open` или управления Git здесь нет.

Два сервиса разделяют задачи. Operations организует загрузку/переходы/закрытие/восстановление, Authoring — создание материалов, подготовку delta и явную актуализацию базы. Оба используют один валидатор, layout и StoragePort.

## SnapshotReader и загрузка

SnapshotReader принимает FileSnapshot. Document декодирует UTF-8 и кэширует DocumentInput по физическому пути; parse возвращает диагностику исходного файла. Subtree извлекает относительные пути внутри заданного префикса.

Knowledge читает .md внутри main и отвергает материалы spec/plan/testrun как знания. Deltas читает .md под `<feature>/delta`, снимая этот префикс с логического пути. Completed перечисляет архивные папки и строит FeatureHistory из spec и delta; отсутствие обязательного spec не угадывается по прочим файлам.

Operations.load без slug возвращает проверенный main с историей. Со slug он добавляет spec, применяет raw delta при наличии точной базы и собирает отдельный view F с plan/testrun. В чтении не происходит синхронизация подписей и запись документов.

## Подготовка перехода

Prepare получает снимок main, всего архива и папки текущей активной фичи. Если spec уже в архиве, он рассматривается для reopen; дублирование активного и архивного spec ошибочно. StateMachine.required_materials управляет тем, какие документы загрузить. Поэтому испорченный ненужный testrun не блокирует ранний переход или возврат.

После StateMachine.prepare строится desired-карта файлов. Update изменяет материалы текущей фичи. Close берёт документы знаний из проверенного view, сохраняет main-sidecar без .md, переносит все материалы в archive и подставляет новый spec со Status CLOSED. Reopen проверяет переданный агентом полный main по остальному архиву, возвращает материалы в активные и сохраняет прежнюю delta без требования её совместимости.

Файлы current-пакета, которые не требовалось разбирать, переносятся побайтно вместе с режимами. Назначения не перезаписываются при занятости. FileChange составляется по разнице старой и desired-карты: main идёт первым, создание материалов — перед удалением исходных копий внутри соответствующей группы. Запись не считается завершённой посреди этой очереди.

## Подписи и сериализация

Synchronized создаёт дерево с актуальными ref-labels по объектам view, включая явный контекст удаления. Doc-подписи и старый архив не меняются. `_render` сохраняет исходный FileImage, если канонические тексты совпадают; иначе сериализует новую копию и подбирает режим исходного/существующего файла.

Самого флага prepared или нового Status недостаточно для успеха. Commit передаёт FileTransaction порту. Execute сначала проверяет receipt по id/intent, затем выполняет prepare и commit. Recover делегирует направление файловому порту и не повторяет предметные проверки над частично записанным состоянием.

## Authoring: создавать с контекстом

Create_feature проверяет текущую историю и соответствие новой точной базы этому контексту. `_current_base` сравнивает версии знаний и набор завершённых spec в базе. `_occupied` собирает объявленные ID main, известных материалов активных/архивных фич и raw delta; случайные упоминания ID в тексте не резервируют идентичность.

Фабрика выдаёт новый ID spec. Authoring заполняет Route/DRAFT/Base-commit и Based-on из heads. Переданные автором поля процесса отвергаются. Create_material заполняет Spec или Plan; уже существующий материал не создаётся заново с другим ID. Новые задачи при редактировании могут получить ID через identifiers, но сама выдача на диске ничего не резервирует.

Delta принимает список ChangeInput. ADDED полного документа проходит обычное create с новыми независимыми детьми; для одной части используется compose_object. MODIFIED сохраняет ID из базы, MOVE/REMOVED используют минимальную часть. `_sources` и decorate заполняют служебные поля. Все записи добавляются в существующий пакет, затем `_apply` и `_extras` проверяют результат с материалами до единого commit.

## Refresh как отдельная операция

Refresh проверяет соответствие старого Base-commit, новую базу относительно текущего контекста и форму raw delta. Применение со старой базой вычисляется до замены метаданных. Любой конфликт, в том числе изменившийся каскад при прежнем Source родителя, требует reviewed и DRAFT.

Затем в копии существующих записей Previous заменяется на проверенный новый Source. Spec получает новые Based-on/Base-commit, Source новых версий F сохраняется. `_apply` проверяет кандидат с новой базой, `_extras` — ссылки материалов. Только после этого spec и delta записываются одним набором. Реализация и результаты проверок не оцениваются автоматически.

## Порт и результаты

StoragePort содержит snapshot/replay/commit/recover. FileTransaction хранит identifier, intent, FileSnapshot и изменения. Intent — точное сериализованное описание запроса, а не хеш материалов. OperationResult различает prepared/ready/committed/replayed/rolled-back/failed; PreparedOperation возвращается только там, где действительно готов набор записи.

| Поведение | Код | Проверка |
|---|---|---|
| Ошибка подготовки не меняет файлы | Operations.prepare | [test_preparation_failure_changes_no_managed_file](../skills/engine3/tests/test_operations.py#L127) |
| Main/архив/CLOSED записываются полным пакетом | prepare → commit | [test_close_writes_main_archives_every_material_and_sets_closed](../skills/engine3/tests/test_operations.py#L78) |
| При повторе не читаются исчезнувшие active-материалы | execute → replay | [test_same_close_request_replays_without_loading_missing_active_materials](../skills/engine3/tests/test_operations.py#L95) |
| Reopen сохраняет независимую G | Ветка reopen | [test_reopen_preserves_independent_accepted_feature_and_old_metadata](../skills/engine3/tests/test_operations.py#L275) |
| Refresh не маскирует пересечение версий/каскада | Authoring.refresh | [test_refresh_of_changed_object_requires_explicit_review_in_draft](../skills/engine3/tests/test_cli.py#L347); [test_refresh_does_not_silently_accept_new_children_of_a_removed_parent](../skills/engine3/tests/test_cli.py#L363) |

Код: [service.py](../skills/engine3/operations/service.py), [authoring.py](../skills/engine3/operations/authoring.py), [loader.py](../skills/engine3/operations/loader.py), [ports.py](../skills/engine3/operations/ports.py). Проверки: [test_operations.py](../skills/engine3/tests/test_operations.py), [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 19](19-process.md) · [21 →](21-storage.md)
