"""Поиск, собственное содержимое, связи и ограниченный контекст одного состояния."""

from __future__ import annotations

from collections import deque
import re
from typing import AbstractSet

from ..models.common import Diagnostic
from ..models.syntax import ReferenceSyntax
from ..models.workspace import (
    ContextCursor, ContextPage, Direction, ObjectContent, ObjectNode, Relation, SearchHit,
    SearchPage, Workspace,
)
from .content import object_content, own_body


class QueryError(ValueError):
    """Некорректный запрос Python API с диагностикой для будущего CLI-адаптера."""

    def __init__(self, code: str, message: str) -> None:
        self.diagnostic = Diagnostic("query." + code, message, None)
        super().__init__(str(self.diagnostic))


class WorkspaceQueries:
    """Читающие запросы к явно выбранному снимку без изменения документов.

    Например, WorkspaceQueries(workspace, "main") и отдельный экземпляр
    с ID фичи не смешивают цели и версии. Неизвестный view/ID и неверные
    лимиты вызывают QueryError. Результаты сохраняют тип/расположение объекта.
    """

    def __init__(self, workspace: Workspace, view: str) -> None:
        if view not in workspace.views:
            raise QueryError("view", f"Unknown workspace view {view}")

        self.workspace = workspace
        self.view = workspace.views[view]

    def get(self, identifier: str, *, include_removed: bool = False) -> ObjectContent:
        """Получить свою версию и список детей с ID; удалённые доступны только явно."""
        return object_content(self._object(identifier, include_removed), self.view)

    def search(
        self,
        query: str,
        *,
        formats: AbstractSet[str] | None = None,
        parts: AbstractSet[str] | None = None,
        limit: int = 20,
        offset: int = 0,
        metadata_only: bool = False,
    ) -> SearchPage:
        """Искать: точный заголовок → все слова заголовка → собственное тело.

        Поиск регистронезависимый. Пустой query перечисляет объекты;
        metadata_only ищет по заголовку, ID, пути, формату и метке части,
        не включая собственное тело. parts фильтрует метки схемы. Независимые дети не добавляют текст
        к родителю. next_offset продолжает тот же запрос с теми же фильтрами.
        """
        self._positive(limit, "limit")

        if offset < 0:
            raise QueryError("offset", "offset must be nonnegative")

        needle = query.strip().casefold()
        words = set(re.findall(r"\w+", needle))
        hits = []

        for node in self.view.live.values():
            if formats is not None and node.format not in formats:
                continue

            if parts is not None and node.schema.label not in parts:
                continue

            title = node.title.casefold()
            body = "" if metadata_only else own_body(node.part)
            folded_body = body.casefold()

            if not needle:
                rank, snippet = 3, node.title
            elif title == needle:
                rank, snippet = 0, node.title
            elif words and words <= set(re.findall(r"\w+", title)):
                rank, snippet = 1, node.title
            elif metadata_only and self._metadata_matches(node, needle, words):
                rank, snippet = 2, node.title
            elif not metadata_only and (needle in folded_body or (words and words <= set(re.findall(r"\w+", folded_body)))):
                # Позиции после casefold могут отличаться от исходных (например ß).
                # Фрагмент предназначен для чтения, не для вычисления Span.
                position = folded_body.find(needle)
                start = max(0, position - 45) if position >= 0 else 0
                rank, snippet = 2, body[start:start + 160]
            else:
                continue

            hits.append((rank, node.document.path, node.heading_path, node.identifier,
                         SearchHit(node, ReferenceSyntax(node.title, node.identifier), snippet[:160])))

        hits.sort(key=lambda hit: hit[:4])
        end = offset + limit

        return SearchPage(tuple(hit[4] for hit in hits[offset:end]), end if end < len(hits) else None)

    @staticmethod
    def _metadata_matches(node: ObjectNode, needle: str, words: set[str]) -> bool:
        metadata = " ".join((node.title, node.identifier, node.document.path,
                             node.format, node.schema.label)).casefold()
        return needle in metadata or bool(words and words <= set(re.findall(r"\w+", metadata)))

    def relations(
        self,
        identifier: str,
        *,
        direction: Direction = "outgoing",
        properties: AbstractSet[str] | None = None,
        include_removed: bool = False,
    ) -> tuple[Relation, ...]:
        """Выдать входящие/исходящие связи с фильтром имени или полного ключа.

        Например, properties={"requirements.Scenario.Contracts"} сохраняет
        только конкретный контекст; {"Source"} выбирает все свойства Source.
        """
        self._object(identifier, include_removed)

        if direction not in {"incoming", "outgoing", "both"}:
            raise QueryError("direction", "direction must be incoming, outgoing or both")

        selected: list[Relation] = []

        if direction in {"outgoing", "both"}:
            selected.extend(self.view.outgoing.get(identifier, ()))

        if direction in {"incoming", "both"}:
            selected.extend(self.view.incoming.get(identifier, ()))

        seen = set()
        result = []

        for relation in selected:
            if not include_removed and (relation.source.removed or relation.target.removed):
                continue

            if id(relation) in seen:
                continue

            seen.add(id(relation))

            if properties is None or relation.property.name.text in properties or relation.property_key in properties:
                result.append(relation)

        return tuple(result)

    def context(self, identifier: str, *, properties: AbstractSet[str] | None = None,
                direction: Direction = "outgoing", depth: int = 1,
                max_objects: int = 20, max_characters: int = 20_000,
                include_removed: bool = False) -> ContextPage:
        """Обойти выбранные связи BFS; каждый объект выдать не более одного раза.

        Корень входит в лимиты. По умолчанию один переход, 20 объектов,
        20 000 символов Markdown-содержимого. Продолжение не обрезает объекты
        и не требует повторять параметры обхода: используется continue_context.
        include_removed=True разрешает анализ связей Task с удаляемыми целями,
        помечая их в ObjectContent.removed; действующими целями они не становятся.
        """
        self._object(identifier, include_removed)

        if depth < 0:
            raise QueryError("depth", "depth must be nonnegative")

        if direction not in {"incoming", "outgoing", "both"}:
            raise QueryError("direction", "direction must be incoming, outgoing or both")

        queue = deque([(identifier, 0)])
        visited = {identifier}
        identifiers = []
        relations = []
        seen_relations = set()

        while queue:
            current, distance = queue.popleft()
            identifiers.append(current)

            if distance == depth:
                continue

            for relation in self.relations(current, direction=direction, properties=properties, include_removed=include_removed):
                if relation.target_removed and not include_removed:
                    continue

                if id(relation) not in seen_relations:
                    seen_relations.add(id(relation))
                    relations.append(relation)

                target = relation.target.identifier if relation.source.identifier == current else relation.source.identifier

                if target not in visited:
                    visited.add(target)
                    queue.append((target, distance + 1))

        return self.continue_context(ContextCursor(self.view, tuple(identifiers), tuple(relations), 0, include_removed),
                                     max_objects=max_objects, max_characters=max_characters)

    def continue_context(self, cursor: ContextCursor, *, max_objects: int = 20,
                         max_characters: int = 20_000) -> ContextPage:
        """Продолжить тот же обход в том же снимке; при необходимости увеличить бюджет."""
        self._positive(max_objects, "max_objects")
        self._positive(max_characters, "max_characters")

        if cursor.view is not self.view or not 0 <= cursor.offset <= len(cursor.identifiers):
            raise QueryError("cursor", "Cursor belongs to a different snapshot or has an invalid offset")

        contents: list[ObjectContent] = []
        used = 0
        end = cursor.offset
        required = None

        for identifier in cursor.identifiers[cursor.offset:]:
            if len(contents) == max_objects:
                break

            content = self.get(identifier, include_removed=cursor.include_removed)
            size = len(content.text)

            if used + size > max_characters:
                required = size if size > max_characters else None
                break

            contents.append(content)
            used += size
            end += 1

        new_ids = set(cursor.identifiers[cursor.offset:end])
        issued_ids = set(cursor.identifiers[:end])
        relations = tuple(relation for relation in cursor.relations
            if relation.source.identifier in issued_ids and relation.target.identifier in issued_ids
            and (relation.source.identifier in new_ids or relation.target.identifier in new_ids))
        continuation = ContextCursor(self.view, cursor.identifiers, cursor.relations, end, cursor.include_removed) if end < len(cursor.identifiers) else None

        return ContextPage(tuple(contents), relations, continuation, required)

    def _object(self, identifier: str, include_removed: bool = False) -> ObjectNode:
        node = self.view.objects.get(identifier)

        if node is None or (node.removed and not include_removed):
            raise QueryError("object", f"Object {identifier} is absent from {self.view.name}")

        return node

    @staticmethod
    def _positive(value: int, name: str) -> None:
        if value <= 0:
            raise QueryError("limit", f"{name} must be positive")
