# 16. Ссылки, навигация, поиск и контекст

Успешный Workspace содержит разрешённые объекты и связи. WorkspaceQueries получает его и имя конкретного view. Запросы не обновляют документы и не пересчитывают индексы после внешней правки AST; для изменённого состояния нужна новая сборка.

## Relation хранит контекст, а не только пару ID

Для PendingReference Builder сначала находит цель, затем проверяет ReferenceTarget. `ref(contract)` требует документ; `ref(contract.Element)` — роль Element нужного формата. Источник ребра — ближайший адресуемый owner. Само поле owner у Relation сохраняет конкретную часть, в которой записано свойство.

Например, Scenario.Contracts создаёт ребро от Requirement к Element, но property_key остаётся `requirements.Scenario.Contracts`. Фильтр `Contracts` выбирает все такие свойства, фильтр полного ключа — только конкретный контекст схемы.

Несовпавшая подпись ref создаёт ReferenceLabelUpdate и не разрушает связь. При чтении она не исправляется. На записи Operations.synchronized строит отдельную копию актуальных подписей, сохраняя Source неизменённых объектов и старый архив.

## Навигация в Markdown

Navigation_links просматривает только TextSyntax собственного body. CodeBlockSyntax уже отделён лексером. Внутри текста `_links`, `_code_end` и `_escaped` учитывают escape, парные code spans и вложенные скобки; изображения не считаются навигацией.

Doc-ссылка должна вести к живому документу текущего view. Она не создаёт Relation, не участвует в BFS графа свойств и сохраняет авторскую подпись. Этот распознаватель покрывает согласованную inline-запись, а не весь CommonMark/HTML.

## Get и собственное содержимое

Get использует object_content: own_part отсекает независимых потомков, список children возвращает их отдельно. В Header plan при этом остаётся группировка Tasks, а сами Task перечисляются как дети с ID. Это позволяет агенту читать свою версию без повторения всего поддерева.

Include_removed=True явно добавляет доступ к сохранённому контексту удаления. ObjectContent.removed и Relation.target_removed различают живую цель и объект, анализируемый ради удаления.

## Поиск

Search ранжирует точный заголовок, совпадение всех слов заголовка, затем собственное тело. Тело независимых потомков не подмешивается к родителю. Дополнительные ключи сортировки — путь, heading_path и ID — делают выдачу устойчивой к порядку входных документов.

Фильтры formats/parts относятся к формату и label схемы. По умолчанию возвращается 20 объектов; next_offset позволяет продолжить тот же запрос. Поиск по removed не выполняется.

## BFS и бюджет выдачи

Context обходит выбранные входящие/исходящие/оба направления до depth, устраняя повторы ID. Root входит в лимиты. Затем continue_context выдаёт страницу с ограничениями max_objects и max_characters собственного Markdown.

```text
Task T --Implements--> X --Source--> F
context(T, properties={Implements}, depth=1)
→ порядок [T, X]
→ страница 1: [T], cursor.offset=1
→ страница 2: [X]
```

Новый объект не обрезается под остаток бюджета. Если он больше всего max_characters, возвращается required_characters и та же позиция. Если он помещается в полный бюджет, но не в остаток страницы, достаточно продолжить с новым бюджетом страницы.

Рёбра страницы возвращаются, когда обе цели уже выданы и хотя бы один конец относится к новой порции. Это уменьшает повтор связи между страницами. ContextCursor Python API привязан к тому же экземпляру view; другой снимок даёт query.cursor.

CLI хранит в переносимом токене параметры, порядок ID и offset, затем при следующем вызове заново загружает Workspace. Изменение состава обхода отвергает токен. Содержимое между вызовами читается актуальное: токен CLI не является сохранённым историческим снимком.

| Правило | Исполнитель | Проверка |
|---|---|---|
| Точный контекст Scenario сохраняется | Relation/property_key | [test_graph_keeps_schema_context_and_nearest_identified_owner](../skills/engine3/tests/test_workspace.py#L105) |
| Код/изображения не дают doc-навигацию | navigation_links | [test_doc_links_skip_code_escapes_and_images_and_preserve_author_labels](../skills/engine3/tests/test_workspace.py#L310) |
| Get отделяет независимых детей | object_content | [test_get_returns_own_nonidentified_parts_and_lists_independent_children](../skills/engine3/tests/test_workspace.py#L360) |
| Ранжирование и фильтры | search | [test_search_uses_exact_title_words_then_own_body_with_filters](../skills/engine3/tests/test_workspace.py#L372) |
| Бюджеты и устранение повторов | context/continue_context | [test_context_continuation_deduplicates_and_respects_both_budgets](../skills/engine3/tests/test_workspace.py#L407) |
| Слишком большой объект не обрезается CLI | context_page | [test_context_does_not_truncate_an_object_that_exceeds_budget](../skills/engine3/tests/test_cli.py#L257) |

Код: [queries.py](../skills/engine3/core/workspace/queries.py), [content.py](../skills/engine3/core/workspace/content.py), [navigation.py](../skills/engine3/core/workspace/navigation.py). Тесты: [test_workspace.py](../skills/engine3/tests/test_workspace.py), [test_cli.py](../skills/engine3/tests/test_cli.py).

---

[Оглавление](README.md) · [← 15](15-workspace.md) · [17 →](17-delta.md)
