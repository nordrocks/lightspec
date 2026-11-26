"""Создание проверенных документов по схемам без записи файлов."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from typing import AbstractSet, Callable

from ..identifiers import issue_id, valid_id
from ..models.common import Diagnostic, Source, Span
from ..models.formats import CreationResult, PartInput, PartSchema
from ..models.syntax import (
    AnnotationItemSyntax, AnnotationSyntax, DocumentSyntax, PartSyntax, PropertySyntax,
    StringSyntax, SymbolSyntax, TextSyntax,
)
from ..syntax import Parser
from .validator import DocumentValidator


class DocumentFactory:
    """Создаёт проверенный документ по той же схеме, что использует валидатор.

    На входе содержательные PartInput, на выходе AST с ID или диагностика.
    Никакие файлы не создаются; Source/Parent/Previous из контекста операции
    здесь не выводятся — вызывающая сторона передаёт нужные значения.
    parser используется для тела, чтобы Markdown имел те же границы,
    что и при обычном чтении документа.
    """

    def __init__(self, validator: DocumentValidator, parser: Parser,
                 id_provider: Callable[[AbstractSet[str]], str] = issue_id) -> None:
        """Передать каталог через validator и при необходимости свой генератор ID.

        id_provider получает неизменяемое множество занятых значений
        и должен вернуть свежий ID. Стандартный issue_id повторяет генерацию
        при коллизии; замена удобна для детерминированных проверок.
        """
        self.validator = validator
        self.parser = parser
        self.id_provider = id_provider

    def create(self, format_name: str, data: PartInput,
               occupied_ids: AbstractSet[str] = frozenset()) -> CreationResult:
        """Построить документ целиком; результат публикуется только без ошибок.

        occupied_ids — известные проекту ID, множество вызывающего кода
        не изменяется. Внутренние коллизии текущего создания учитываются
        автоматически. Обязательные данные должны быть в data; пустых
        заготовок для них фабрика не подставляет.
        """
        return _Creation(self, set(occupied_ids)).run(format_name, data)

    def compose_object(
        self,
        format_name: str,
        label: str,
        data: PartInput,
        occupied_ids: AbstractSet[str] = frozenset(),
        *,
        identifier: str | None = None,
    ) -> CreationResult:
        """Собрать собственную версию объекта для delta без выдуманных предков.

        Полноту контекстной схемы проверит DeltaApplier после вставки.
        Вложенные адресуемые объекты не принимаются: это отдельные записи.
        identifier сохраняет существующую идентичность при MODIFIED.
        """
        schema = self.validator.catalog.schemas.get(format_name)
        selected = next((part for part in schema.root.walk() if part.label == label), None) if schema else None

        if schema is None or selected is None or not selected.identifiable:
            return CreationResult(None, diagnostics=[Diagnostic("create.object", "An identifiable schema part is required", None)])

        creation = _Creation(self, set(occupied_ids))

        def check(value: PartInput, declaration: PartSchema) -> None:
            children = {child.label: child for child in declaration.children}

            for child in value.children:
                nested = children.get(child.label)

                if nested is not None:
                    if nested.identifiable:
                        creation.error("independent_child", "Nested objects with ID require separate delta records")

                    check(child, nested)

        check(data, selected)
        root = creation.part(data, selected, format_name if selected is schema.root else None, identifier)

        return CreationResult(None, diagnostics=creation.diagnostics) if creation.diagnostics else CreationResult(DocumentSyntax(parts=[root]), tuple(creation.ids))


class _Creation:
    """Состояние одного запроса: копия занятых ID, новые ID и ошибки сборки."""

    def __init__(self, factory: DocumentFactory, occupied: set[str]) -> None:
        self.factory = factory
        # Локальная копия занятых ID; исходное множество вызывающего кода не меняется.
        self.occupied = occupied
        # Только ID, выданные этим запросом, в порядке создания.
        self.ids: list[str] = []
        self.diagnostics: list[Diagnostic] = []

    def error(self, code: str, message: str, span: Span | None = None) -> None:
        self.diagnostics.append(Diagnostic("create." + code, message, span))

    def run(self, format_name: str, data: PartInput) -> CreationResult:
        """Собрать AST и передать общему валидатору перед успешным возвратом."""
        schema = self.factory.validator.catalog.schemas.get(format_name)

        if schema is None:
            self.error("unknown_format", f"Unknown format {format_name}")

            return CreationResult(None, diagnostics=self.diagnostics)

        root = self.part(data, schema.root, format_name)
        document = DocumentSyntax(parts=[root])

        if not self.diagnostics:
            self.diagnostics.extend(self.factory.validator.validate(document).diagnostics)

        if self.diagnostics:
            # ID локальны этому запросу, внешнего резервирования нет:
            # при отказе вызывающая сторона не получает частично готовый набор.
            return CreationResult(None, diagnostics=self.diagnostics)

        return CreationResult(document, tuple(self.ids))

    def part(
        self,
        data: PartInput,
        schema: PartSchema,
        format_name: str | None = None,
        object_id: str | None = None,
    ) -> PartSyntax[PropertySyntax]:
        """Выбрать заголовок, выдать ID и собрать данные в порядке схемы.

        format_name передаётся только корню для type. Дети выбираются
        по label, а не по заголовку; неподходящие данные затем отвергаются
        проверками запроса или общим DocumentValidator.
        """
        if data.label != schema.label:
            self.error("part_label", f"Expected part label {schema.label}, got {data.label}", schema.span)

        title = schema.title if schema.title is not None else data.title

        if title is None or not title.strip() or any(char in title for char in "\r\n"):
            self.error("title", f"{schema.label} requires a nonempty one-line title", schema.title_span)
            title = ""

        # Лексер считает пробелы по краям заголовка оформлением. Применяем
        # то же правило к данным из памяти до сопоставления дочерних частей.
        title = title.lstrip(" ").rstrip(" \t")

        if schema.title is not None and data.title is not None and data.title != schema.title:
            self.error("fixed_title", f"{schema.label} has the fixed title {schema.title}", schema.title_span)

        items = []

        if format_name is not None:
            items.append(AnnotationItemSyntax(SymbolSyntax("type"), SymbolSyntax(format_name)))

        if schema.identifiable:
            identifier = object_id if object_id is not None else self.factory.id_provider(frozenset(self.occupied))

            if not valid_id(identifier) or (object_id is None and identifier in self.occupied):
                self.error("id_provider", "The ID provider must return a fresh 16-character Base32 ID", schema.span)
            else:
                if object_id is None:
                    self.ids.append(identifier)

                self.occupied.add(identifier)
                items.append(AnnotationItemSyntax(SymbolSyntax("id"), StringSyntax(identifier)))

        result: PartSyntax[PropertySyntax] = PartSyntax(schema.level, TextSyntax(title), AnnotationSyntax(items) if items else None)
        ranks = {prop.name: index for index, prop in enumerate(schema.properties)}

        # Порядок свойств во входном словаре не задаёт порядок строк документа.
        for name in sorted(data.properties, key=lambda name: ranks.get(name, len(ranks))):
            # Отдельная копия: изменение запроса после create не меняет документ.
            result.properties.append(PropertySyntax(SymbolSyntax(name), deepcopy(data.properties[name])))

        if data.body:
            # Служебный заголовок и пустая строка включают обычный режим тела.
            # Заголовки вне ограждений кода должны стать данными children,
            # а не незаметно изменить структуру через строку data.body.
            parsed = self.factory.parser.parse_document(Source(f"<create:{data.label}.body>", "# Body\n\n" + data.body))

            if parsed.tree is None or parsed.diagnostics:
                self.diagnostics.extend(Diagnostic("create." + item.code, item.message, item.span, item.related)
                                        for item in parsed.diagnostics)
            elif len(parsed.tree.parts) != 1 or parsed.tree.parts[0].children:
                self.error("body_heading", f"{schema.label} body cannot introduce structural headings", schema.span)
            else:
                result.body = parsed.tree.parts[0].body

        children = defaultdict(list)
        declared = {child.label for child in schema.children}

        for child in data.children:
            if child.label not in declared:
                self.error("unknown_part", f"Unknown child label {child.label} in {schema.label}", schema.span)

            children[child.label].append(child)

        fixed = {child.title for child in schema.children if child.title is not None}

        for child_schema in schema.children:
            for child in children[child_schema.label]:
                child_title = child.title.lstrip(" ").rstrip(" \t") if child.title is not None else None

                if child_schema.title is None and child_title in fixed:
                    self.error("reserved_title", f"Title {child.title} belongs to a fixed child declaration", child_schema.span)

                result.children.append(self.part(child, child_schema))

        return result
