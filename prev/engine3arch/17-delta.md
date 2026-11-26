# 17. Компиляция и применение delta

Подсистема отделяет проверку формы записи от изменения состояния. DeltaCompiler проверяет матрицу и возвращает DeltaBatch. DeltaApplier связывает пакет с текущим main и точной базой, вычисляет новые собственные версии, собирает полные документы и повторно проверяет их через WorkspaceBuilder.

## DeltaCompiler и DeltaRecord

Compile получает ID F и набор DocumentInput с логическими путями назначения. Каждый адресуемый узел становится DeltaRecord: identifier, change, parent_id, previous, format, path, исходный part и order. Исходный AST сохраняет служебные поля для архива.

Компилятор проверяет нормальный относительный путь, один raw-документ на путь, одну операцию на ID, обязательные поля и типы значений. У Header нужны type/id и запрещён Parent; у части нужен Parent. Source новой версии равен F. У ADDED нет Previous, у REMOVED нет Source. Минимальные MOVE/REMOVED не могут содержать обычные свойства, собственное тело или неадресуемые разделы.

Неадресуемая часть допустима внутри собственной версии объекта, но не как самостоятельный корень операции. Неизменённый контекстный Header без Change не принимается. Тело без ID сохраняется в собственной версии, а вложенный ID порождает независимую запись.

## Перед вычислением результата

Apply находит F как известный spec в текущем main-view и проверяет BaseSnapshot.commit против Base-commit. Full_commit принимает полную 40- или 64-значную строчную шестнадцатеричную запись. Git-проверки отсутствуют.

Versions выделяет ObjectVersion каждого адресуемого узла: own_part, Source, Parent, path, schema и order. Получаются словари current и initial. Occupied берётся из IdIndex. Если тот же активный ADDED уже прочитан как единственное создание F, его собственная декларация не считается чужой коллизией.

## Алгоритм apply_versions

Сначала для каждого существующего объекта проверяются наличие в обеих базах, совпадение Previous с обеими Source, формат/роль, собственное содержимое и размещение. Same Source с разным текстом или Parent — конфликт, а не разрешение перезаписи. Для MOVE/REMOVED запрещено переименовать объект в минимальном заголовке.

У REMOVED дополнительно сравниваются словари потомков исходного и актуального состояния: состав, Source, placement и собственные данные. Проверка идёт до собственных перемещений пакета и видит исчезнувших/вынесенных чужой фичей потомков.

Затем строится копия current. ADDED/MODIFIED берут clean_part из записи, MOVE берёт актуальное собственное содержимое. Set_source задаёт F, сохраняя исходную строку Source как основу позиции. Header получает свой путь, существующая часть — Parent результата. Новые части временно помещаются в pending.

Add рекурсивно разрешает pending Parent, включая ссылку на добавляемого позднее родителя. Visiting выявляет цикл. Slots ищет единственное допустимое место в схеме, проходя также через фактически существующие неадресуемые группировки. Неоднозначное место не угадывается.

Path_of разрешает цепочки Parent, обнаруживает циклы/исчезнувших родителей и вычисляет итоговый файл. Путь записи для REMOVED сверяется с current, для остальных — с результатом. Поэтому старая delta-папка после чужого MOVE Header даёт delta.path даже при прежнем Source потомка.

После собственных переносов вычисляется каскад removed. Перенесённый наружу X больше не находится под H и сохраняется. Явное изменение, оставшееся внутри удаляемого поддерева, отвергается. Для каждого живого потомка ещё раз проверяется единственное допустимое размещение и прежняя роль.

## Порядок и сборка

У MODIFIED с прежним Parent сохраняется order. ADDED и прибытия к другому Parent получают позиции в общей очереди по order записи. Assemble группирует детей согласно рангу объявлений схемы; внутри группы новые прибытия идут в конец. MOVE без изменения размещения не используется для скрытой перестановки.

Assemble соединяет собственные версии в полные деревья, сохраняя Source исходного документа и origins неизменённых объектов. `_container_schema` связывает найденную физическую группировку с её объявлением. Это особенно важно для Tasks без ID между Header plan и Task.

```mermaid
flowchart LR
    Raw["Raw AST"] --> DC["DeltaCompiler"] --> Batch["DeltaBatch"]
    Cur["current main"] --> V["versions"]
    Base["точная база"] --> V
    Batch --> AV["apply_versions"]
    V --> AV
    AV --> Asm["assemble: полные документы"]
    Asm --> WB["WorkspaceBuilder"]
    WB --> View["новый view F + removed"]
```

## Повторная проверка и публикация

DeltaApplier передаёт исходный main и новый view Builder, даёт декларации происхождения и прежние ObjectNode удалённых целей. Неудачная схема, ссылка или индекс идентичности возвращает workspace=None. Успех публикует отдельный Workspace, а исходные деревья, Previous и Base-commit остаются прежними.

Из raw part не исчезают Change/Parent/Previous: clean_part удаляет их только из main-проекции. Removed в DeltaResult содержит прежние узлы для анализа, а не живые цели обычных ссылок.

| Гарантия | Реализация | Проверка |
|---|---|---|
| Headerless-дельта и будущий Parent | DeltaCompiler/add | [test_add_document_with_forward_parent_and_independent_child_records](../skills/engine3/tests/test_delta.py#L172) |
| Родитель и потомок имеют независимые версии | own_part/apply_versions | [test_modify_parent_keeps_children_and_modify_child_is_independent](../skills/engine3/tests/test_delta.py#L165) |
| MOVE использует актуальных потомков | current → result | [test_move_parent_uses_current_descendants_and_leaves_other_versions_unchanged](../skills/engine3/tests/test_delta.py#L183) |
| Каскад видит изменения с обеих сторон | descendants(base/current) | [test_removed_subtree_detects_both_sides_of_foreign_changes](../skills/engine3/tests/test_delta.py#L232) |
| Собственный MOVE спасает потомка | Каскад после переносов | [test_explicit_move_out_of_removed_parent_saves_descendant](../skills/engine3/tests/test_delta.py#L222) |
| Некорректный полный результат не публикуется | WorkspaceBuilder | [test_invalid_result_schema_links_path_or_placement_is_rejected](../skills/engine3/tests/test_delta.py#L244) |

Код: [compiler.py](../skills/engine3/core/delta/compiler.py), [applier.py](../skills/engine3/core/delta/applier.py), [state.py](../skills/engine3/core/delta/state.py). Проверки: [test_delta.py](../skills/engine3/tests/test_delta.py).

---

[Оглавление](README.md) · [← 16](16-queries.md) · [18 →](18-history.md)
