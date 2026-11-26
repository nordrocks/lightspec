"""Подготовка типизированных записей delta по текущему состоянию объектов."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace

from ..core.formats import DocumentFactory, DocumentValidator
from ..core.formats.controls import delta_eligible
from ..core.models.common.builtins import (
    CHANGE_PROPERTY, ChangeKind, DELTA_SERVICE_PROPERTIES, PARENT_PROPERTY, PREVIOUS_PROPERTY,
    SOURCE_PROPERTY,
)
from ..core.models.delta import DeltaRecord
from ..core.models.formats import CreationResult, PartInput, PartSchema
from ..core.models.syntax import (
    AtomSyntax, PartSyntax, PropertySyntax, ReferenceSyntax, SymbolSyntax, ValueSyntax,
)
from ..core.models.workspace import ObjectNode, WorkspaceView
from ..core.workspace.content import own_content_hash, part_id
from .models.errors import OperationDiagnosticsError, OperationError
from .models.requests import (
    AddDeltaInput, ModifyDeltaInput, MoveDeltaInput, RemoveDeltaInput,
)


def _value(atom: AtomSyntax) -> ValueSyntax:
    return ValueSyntax([atom])


@dataclass(frozen=True)
class PreparedDeltaInput:
    """Подготовленная собственная часть объекта до добавления служебных полей."""

    # Отдельное дерево собственного содержимого без независимых потомков с ID.
    part: PartSyntax[PropertySyntax]
    # ID ближайшего адресуемого родителя; None для целого документа.
    parent: str | None
    # Новые ID, созданные фабрикой при подготовке этой записи.
    ids: tuple[str, ...] = ()
    # Содержимое и размещение MODIFIED совпали с текущим объектом.
    unchanged: bool = False


class DeltaInputPreparer:
    """Готовит записи одной delta и учитывает выданные в этом запросе ID.

    current доступен только для чтения. occupied — общее изменяемое
    множество занятых ID: успешное создание пополняет его для следующих записей.
    """

    def __init__(
        self,
        validator: DocumentValidator,
        factory: DocumentFactory,
        current: WorkspaceView,
        occupied: set[str],
        feature: str,
        title: str,
    ) -> None:
        self.validator, self.factory, self.current = validator, factory, current
        self.occupied, self.feature, self.title = occupied, feature, title

    def prepare(self, request: AddDeltaInput | ModifyDeltaInput | MoveDeltaInput | RemoveDeltaInput) -> PreparedDeltaInput:
        """Выбрать подготовку по виду запроса и вернуть отдельную часть AST."""
        match request:
            case AddDeltaInput():
                return self._added(request)
            case ModifyDeltaInput():
                return self._modified(request)
            case MoveDeltaInput() | RemoveDeltaInput():
                return self._minimal(request)
            case _:
                raise OperationError("author.input", "A typed delta input is required")

    def _existing(
        self,
        request: ModifyDeltaInput | MoveDeltaInput | RemoveDeltaInput,
    ) -> ObjectNode:
        """Найти живую цель нужного формата в исходном main."""
        node = self.current.objects.get(request.identifier)

        if node is None or node.removed or not delta_eligible(node.format, node.schema):
            raise OperationError("author.object", "The current object must be eligible for delta")

        if request.format is not None and request.format != node.format:
            raise OperationError("author.format", "An existing object retains its format")

        return node

    def _created(self, created: CreationResult, parent: str | None) -> PreparedDeltaInput:
        """Проверить результат фабрики и добавить новые ID в occupied."""
        if created.document is None or created.diagnostics:
            raise OperationDiagnosticsError(created.diagnostics)

        self.occupied.update(created.ids)

        return PreparedDeltaInput(created.document.parts[0], parent, created.ids)

    def _added(self, request: AddDeltaInput) -> PreparedDeltaInput:
        schema = self.validator.catalog.schemas.get(request.format)
        selected = next((part for part in schema.root.walk() if part.label == request.label), None) if schema else None

        if schema is None or selected is None or not delta_eligible(request.format, selected):
            raise OperationError("author.format", "A knowledge format and identifiable label are required")

        data = self._sources(request.data, selected, self.feature, self.title)
        created = (self.factory.create(request.format, data, self.occupied) if selected is schema.root
                   else self.factory.compose_object(request.format, request.label, data, self.occupied))

        return self._created(created, request.parent)

    def revise_added(self, request: ModifyDeltaInput, record: DeltaRecord,
                     records: dict[str, DeltaRecord]) -> PreparedDeltaInput:
        """Изменить собственное содержимое ADDED с прежним ID и без Previous."""
        ancestor = record
        visited = {record.identifier}
        format_name = record.format
        while format_name is None and ancestor.parent_id is not None:
            parent = ancestor.parent_id
            node = self.current.live.get(parent)
            if node is not None:
                format_name = node.format
                break
            if parent in visited or parent not in records:
                break
            visited.add(parent)
            ancestor = records[parent]
            format_name = ancestor.format

        schema = self.validator.catalog.schemas.get(format_name) if format_name else None
        parent_id = request.parent if request.parent is not None else record.parent_id
        if isinstance(request.data, PartSyntax):
            if schema is None or (request.format is not None and request.format != schema.name):
                raise OperationError("author.format", "A draft object retains its format", record.identifier)
            return PreparedDeltaInput(self._markdown_part(request.data, record.part), parent_id)

        selected = next((part for part in schema.root.walk() if part.label == request.data.label), None) if schema else None
        if (schema is None or selected is None or selected.level != record.part.level
                or not delta_eligible(schema.name, selected)
                or (request.format is not None and request.format != schema.name)):
            raise OperationError("author.format", "The draft object requires a matching knowledge format and label")

        data = self._sources(request.data, selected, self.feature, self.title)
        created = self.factory.compose_object(schema.name, selected.label, data, self.occupied,
                                              identifier=record.identifier)
        return self._created(created, parent_id)

    def _modified(self, request: ModifyDeltaInput) -> PreparedDeltaInput:
        """Собрать новую собственную версию с прежним ID.

        Сравнение содержимого, родителя и пути выявляет пустую правку.
        Независимые потомки с ID в сравнение содержимого не входят.
        """
        node = self._existing(request)
        parent = request.parent if request.parent is not None else node.parent_id
        if isinstance(request.data, PartSyntax):
            prepared = PreparedDeltaInput(self._markdown_part(request.data, node.part), parent)
        else:
            data = self._sources(request.data, node.schema, self.feature, self.title)
            created = self.factory.compose_object(node.format, node.schema.label, data,
                                                 self.occupied, identifier=node.identifier)
            prepared = self._created(created, parent)
        unchanged = (parent == node.parent_id and request.path == node.document.path
                     and own_content_hash(prepared.part) == own_content_hash(node.part))

        return replace(prepared, unchanged=unchanged)

    @staticmethod
    def _markdown_part(part: PartSyntax[PropertySyntax],
                       original: PartSyntax[PropertySyntax]) -> PartSyntax[PropertySyntax]:
        if part.level != original.level:
            raise OperationError("author.level", f"Keep heading level {original.level} for the existing object")
        return replace(deepcopy(part), annotation=original.annotation)

    def _minimal(self, request: MoveDeltaInput | RemoveDeltaInput) -> PreparedDeltaInput:
        node = self._existing(request)
        parent = request.parent if request.parent is not None else node.parent_id

        return PreparedDeltaInput(replace(node.part, properties=[], body=[], children=[]), parent)

    def _sources(self, data: PartInput, schema: PartSchema, feature: str, title: str) -> PartInput:
        """Скопировать вход и заполнить Source согласно схеме.

        Служебные поля во входных данных запрещены. Рекурсивный обход идёт
        по меткам схемы; данные вызывающей стороны остаются без изменений.
        """
        data = deepcopy(data)

        def visit(item: PartInput, declaration: PartSchema) -> None:
            if set(item.properties) & DELTA_SERVICE_PROPERTIES:
                raise OperationError("author.service_field", "Operation metadata is filled by the engine")

            if any(prop.name == SOURCE_PROPERTY for prop in declaration.properties):
                item.properties[SOURCE_PROPERTY] = _value(ReferenceSyntax(title, feature))

            children = {part.label: part for part in declaration.children}

            for child in item.children:
                if child.label in children:
                    visit(child, children[child.label])

        visit(data, schema)

        return data

    def decorate(
        self,
        change: ChangeKind,
        part: PartSyntax[PropertySyntax],
        parent: str | None,
    ) -> None:
        """Дополнить переданное дерево служебными свойствами delta на месте.

        Для каждого узла с ID вычисляются Change, Parent, Previous и Source.
        Узлы без ID передают детям ближайшего адресуемого родителя.
        Previous берётся из текущей собственной версии цели.
        """
        def visit(item: PartSyntax[PropertySyntax], parent_id: str | None) -> None:
            identifier = part_id(item)

            if identifier is not None:
                props = [PropertySyntax(SymbolSyntax(CHANGE_PROPERTY), _value(SymbolSyntax(change.value)))]

                if item.level != 1:
                    if parent_id is None:
                        raise OperationError("author.parent", "An object part requires Parent")

                    props.append(PropertySyntax(SymbolSyntax(PARENT_PROPERTY), _value(ReferenceSyntax("parent", parent_id))))
                elif parent_id is not None:
                    raise OperationError("author.parent", "A document cannot have Parent")

                if change != ChangeKind.ADDED:
                    previous = self.current.objects[identifier].source
                    assert previous is not None  # У допустимой цели delta обязателен Source.
                    props.append(PropertySyntax(SymbolSyntax(PREVIOUS_PROPERTY), _value(ReferenceSyntax("previous", previous))))

                if change != ChangeKind.REMOVED:
                    props.append(PropertySyntax(SymbolSyntax(SOURCE_PROPERTY), _value(ReferenceSyntax(self.title, self.feature))))

                item.properties = props + [prop for prop in item.properties if prop.name.text not in DELTA_SERVICE_PROPERTIES]

            for child in item.children:
                visit(child, identifier or parent_id)

        visit(part, parent)
