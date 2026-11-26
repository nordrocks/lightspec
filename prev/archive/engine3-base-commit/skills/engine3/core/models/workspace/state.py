"""Рабочие состояния, объекты, связи и индексы без зависимостей от сервисов."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping
from types import MappingProxyType

from ..common.diagnostics import Diagnostic
from ..common.source import Span
from ..common.builtins import ChangeKind
from ..formats.schemas import PartSchema, SchemaCatalog
from ..formats.validation import ValidationResult
from ..syntax.trees import DocumentSyntax, PartSyntax, PropertySyntax
from ..syntax.values import ReferenceSyntax
from .inputs import HistoryInput, IdentityDeclaration


@dataclass(frozen=True)
class WorkspaceDocument:
    """Полный документ с результатом проверки по схеме и его явным форматом."""

    path: str
    tree: DocumentSyntax
    format: str
    validation: ValidationResult
    origins: Mapping[str, PartSyntax[PropertySyntax]] = field(default_factory=dict)


@dataclass
class ObjectNode:
    """Адресуемый узел, ссылающийся на исходные дерево и объявление схемы.

    parent_id — ближайший содержащий объект с ID; heading_path включает
    все заголовки, в том числе группирующие части без ID. source — Source
    собственной версии, не Source родителя. is_document отличает корень
    от части, даже если обе имеют одинаковую метку в схеме. children связывает
    рабочие узлы, включая REMOVED; индекс хранит те же экземпляры.
    part/document сохраняют AST и его привязки, change — операцию этой фичи.
    После сборки состояние используется только для чтения.
    """

    identifier: str
    document: WorkspaceDocument
    part: PartSyntax[PropertySyntax]
    schema: PartSchema
    parent_id: str | None
    heading_path: tuple[str, ...]
    source: str | None
    origin: PartSyntax[PropertySyntax] | None = None
    change: ChangeKind | None = None
    children: tuple[ObjectNode, ...] = field(default=(), repr=False, compare=False)

    @property
    def removed(self) -> bool:
        return self.change == ChangeKind.REMOVED

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    @property
    def is_document(self) -> bool:
        return self.part is self.document.tree.parts[0]

    @property
    def title(self) -> str:
        return self.part.title.text

    @property
    def format(self) -> str:
        return self.document.format


@dataclass(frozen=True)
class Relation:
    """Направленная связь ссылочного свойства с точным контекстом использования.

    Источник — ближайший объект с ID, а owner/schema обозначают реальную
    часть свойства. Например, Scenario.Contracts создаёт ребро от Requirement,
    сохраняя имя requirements.Scenario.Contracts и позицию сценария.
    """

    source: ObjectNode
    target: ObjectNode
    owner: PartSyntax[PropertySyntax]
    schema: PartSchema
    property: PropertySyntax
    value: ReferenceSyntax

    @property
    def target_removed(self) -> bool:
        return self.target.removed

    @property
    def property_key(self) -> str:
        return f"{self.source.format}.{self.schema.label}.{self.property.name.text}"


@dataclass(frozen=True)
class NavigationLink:
    """Навигационная doc-ссылка тела: проверяется, но не создаёт ребро графа."""

    label: str
    target_id: str
    owner: PartSyntax[PropertySyntax]
    span: Span | None = None


@dataclass(frozen=True)
class ReferenceLabelUpdate:
    """Обнаруженная устаревшая подпись ref; чтение не изменяет саму ссылку."""

    relation: Relation
    expected: str


@dataclass(frozen=True)
class IdIndex:
    """Объявления ID и версии из всех состояний и переданной истории.

    occupied_ids включает удалённые исторические ID, но не ID, лишь
    упомянутые в ссылках. Наличие в индексе не означает наличие действующей
    цели в выбранном состоянии: живые цели выбираются через WorkspaceView.live.
    """

    occurrences: Mapping[str, tuple[ObjectNode, ...]]
    declarations: Mapping[str, tuple[IdentityDeclaration, ...]]
    occupied_ids: frozenset[str]


@dataclass(frozen=True)
class WorkspaceView:
    """Одно полное состояние: main либо материализованный результат фичи.

    Объекты/граф не смешиваются с соседними состояниями и историей.
    Индексы входящих/исходящих рёбер производны от relations.
    objects — единый индекс всех рабочих узлов, включая REMOVED.
    roots/children образуют дерево из тех же экземпляров узлов.
    live/removed — производные выборки; documents — живая файловая проекция.
    """

    name: str
    documents: tuple[WorkspaceDocument, ...]
    objects: Mapping[str, ObjectNode]
    relations: tuple[Relation, ...]
    outgoing: Mapping[str, tuple[Relation, ...]]
    incoming: Mapping[str, tuple[Relation, ...]]
    navigation: tuple[NavigationLink, ...]
    label_updates: tuple[ReferenceLabelUpdate, ...]
    @property
    def roots(self) -> tuple[ObjectNode, ...]:
        return tuple(node for node in self.objects.values() if node.parent_id is None)

    @property
    def live(self) -> Mapping[str, ObjectNode]:
        return MappingProxyType({key: node for key, node in self.objects.items() if not node.removed})

    @property
    def removed(self) -> Mapping[str, ObjectNode]:
        return MappingProxyType({key: node for key, node in self.objects.items() if node.removed})


@dataclass(frozen=True)
class Workspace:
    """Схемы, явно разделённые состояния и общий индекс занятых ID в памяти.

    Ядро не читает диск/Git. Индексы не обновляются при внешней правке AST:
    вызывающая сторона передаёт неизменяемый снимок либо пересобирает Workspace.
    """

    catalog: SchemaCatalog
    views: Mapping[str, WorkspaceView]
    ids: IdIndex
    history: tuple[HistoryInput, ...] = ()


@dataclass
class WorkspaceResult:
    """Проверенный Workspace либо workspace=None; частичные индексы не публикуются."""

    workspace: Workspace | None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.workspace is not None and not self.diagnostics
