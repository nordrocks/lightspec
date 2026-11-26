# 15. Сборка Workspace и доказательство идентичности

Workspace — объединённая модель уже проверенных документов, схем, индексов и связей. Она существует в памяти и ничего не открывает на диске. WorkspaceBuilder получает полные DocumentInput для main и явно заданных views. Raw delta передаётся отдельно как история ID; её применение относится к DeltaApplier.

## Что делает _Build

Run резервирует имя main, проверяет ID дополнительных views и собирает каждое состояние независимо. View проверяет уникальность путей, вызывает DocumentValidator, строит WorkspaceDocument и индексирует адресуемые части.

```text
DocumentInput
  → ValidationResult.bindings
  → WorkspaceDocument
  → ObjectNode(ID, part, schema, document, parent_id)
  → PendingReference разрешаются внутри этого view
  → outgoing/incoming + navigation + label_updates
```

При обходе запоминаются owners для всех частей, включая неадресуемые. Родитель объекта — ближайший содержащий объект с ID. Поэтому Scenario принадлежит Requirement, а Task получает Parent Header plan через группировку Tasks.

После сборки views run объединяет их occurrences и декларации истории в IdIndex. Любая диагностика блокирует публикацию всего Workspace; успешные частичные индексы наружу не возвращаются.

## Изоляция состояний

Цель ref ищется в objects выбранного view, а не во всех состояниях. Наличие Y в соседнем view не делает Y видимым в main. Историческая декларация REMOVED занимает ID, но не добавляет живую цель.

Для удаляемых объектов хранится отдельный removed. Одновременное присутствие одного ID в objects и removed того же view является ошибкой. Исключение Task.Implements обращается к removed только при отсутствии живой цели; тип результата всё равно проверяется.

## Исторические свидетельства

HistoryInput связывает владельца F и raw DocumentInput. History_declarations извлекает id/Change/Source/Previous без применения дерева. Проверяется форма идентичности; Parent и полный смысл операции здесь не проверяются.

Ключ повторного документа истории — `(feature, logical path)`. A и F могут иметь delta `_contracts/api.md`, но один и тот же пакет F/path нельзя подать дважды. Это необходимо для последовательных изменений одного файла.

IdentityDeclaration можно передать и явно. Например, DeltaApplier уже знает разобранные записи и может дать индексу их происхождение без повторного чтения файлов.

## Как _Identity доказывает связь

Identity_index группирует occurrences и declarations по ID. Для каждой группы `_Identity.check` сначала выявляет несколько независимых ADDED, затем строит версии по feature и цепочки Previous. Цикл, повтор версии или некорректное отсутствие Previous являются диагностикой.

Узлы с Source связываются через корень происхождения. Одинаковая пара ID/Source должна иметь одинаковую own_signature: формат, роль, собственное содержимое и размещение. Подписи ref и исходные позиции в неё не входят.

У Source=None нет доказанной истории версии. Повторно использовать один и тот же узел AST допустимо, объявлять два разных объекта одним ID по похожему тексту — нет. Для построенной самим ядром проекции DocumentInput.origins переносит явную связь с исходным узлом; собственные данные всё равно сравниваются.

Такой origin — свидетельство происхождения копии, а не эвристика «путь и заголовок совпали». Он нужен, например, для неизменённого spec при создании отдельного предполагаемого view.

## Граница проверки

IdIndex подтверждает совместимость идентичности между состояниями и сохраняет занятость. Он не выбирает окончательную актуальную версию из всего архива. Полное воспроизведение контекста, сравнение с main и конфликты параллельных ветвей выполняет HistoryChecker.

| Правило | Код | Проверка |
|---|---|---|
| Другая view не даёт видимость цели | `_Build.view` | [test_target_in_another_view_is_not_visible](../skills/engine3/tests/test_workspace.py#L143) |
| Source связывается происхождением | `_Identity.check` | [test_versions_merge_by_provenance_without_updating_parent_version](../skills/engine3/tests/test_workspace.py#L184) |
| Похожие бесSource-объекты не склеиваются | origins/own_signature | [test_unversioned_distinct_objects_are_not_merged_by_title_or_path](../skills/engine3/tests/test_workspace.py#L239) |
| Удалённые ID остаются занятыми | IdIndex | [test_removed_ids_remain_occupied_and_reference_only_ids_are_not_declarations](../skills/engine3/tests/test_workspace.py#L210) |
| Одна версия не скрывает изменение содержания | `_Identity.check` | [test_one_source_cannot_hide_a_changed_own_version_but_labels_are_derived](../skills/engine3/tests/test_workspace.py#L229) |

Источники: [builder.py](../skills/engine3/core/workspace/builder.py), [identity.py](../skills/engine3/core/workspace/identity.py), [history.py](../skills/engine3/core/workspace/history.py). Проверки: [test_workspace.py](../skills/engine3/tests/test_workspace.py), последовательная история одного пути — [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 14](14-validation-factory.md) · [16 →](16-queries.md)
