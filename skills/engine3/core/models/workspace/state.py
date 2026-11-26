"""Рабочие состояния, объекты, связи и индексы без зависимостей от сервисов."""

from __future__ import annotations

import builtins
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Iterator, Mapping

from ..common.builtins import ChangeKind
from ..common.diagnostics import Diagnostic
from ..common.source import Span
from ..formats.schemas import PartSchema, SchemaCatalog
from ..formats.validation import ValidationResult
from ..syntax.trees import DocumentSyntax, PartSyntax, PropertySyntax
from ..syntax.values import ReferenceSyntax
from .inputs import DeltaInput, IdentityDeclaration


@dataclass(frozen=True)
class WorkspaceDocument:
    """Полный документ с результатом проверки по схеме и его явным форматом."""

    # Путь документа в пределах выбранного состояния.
    path: str
    # Полный AST без изменения при построении индексов.
    tree: DocumentSyntax
    # Проверенное имя формата из type корня.
    format: str
    # Привязки схем и ожидающие ссылки этого документа.
    validation: ValidationResult
    # ID -> исходный узел входного view для явной проекции; это не история версий.
    origins: Mapping[str, PartSyntax[PropertySyntax]] = field(default_factory=dict)


@dataclass
class ObjectNode:
    """Адресуемый узел, ссылающийся на исходные дерево и объявление схемы.

    Поля:
        parent_id — ближайший содержащий объект с ID.
        heading_path — все заголовки, включая группирующие части без ID.
        source — Source собственной версии, а не родителя.
        part/document — AST и его привязки.
        origin — исходный узел до применения.
        change — операция этой фичи.
        children — рабочие дочерние узлы, включая REMOVED.

    Свойство is_document отличает корень от части даже при одинаковой метке.
    Дерево и индекс ссылаются на те же экземпляры узлов.
    После сборки состояние используется только для чтения.
    """

    # Полный ID адресуемого объекта.
    identifier: str
    # Документ, содержащий эту версию объекта.
    document: WorkspaceDocument
    # Ссылка на исходную часть AST, не копия содержимого.
    part: PartSyntax[PropertySyntax]
    # Объявление, выбранное валидатором для этой части.
    schema: PartSchema
    # Ближайший содержащий объект с ID.
    parent_id: str | None
    # Цепочка всех заголовков, включая группировки без ID.
    heading_path: tuple[str, ...]
    # ID фичи из собственного Source; от родителя не наследуется.
    source: str | None
    # Исходный узел до применения; у входного объекта совпадает с part.
    origin: PartSyntax[PropertySyntax] | None = None
    # Отметка текущего применения; None для незатронутого объекта.
    change: ChangeKind | None = None
    # Рабочие дети с ID, включая сохранённые узлы REMOVED.
    children: tuple[ObjectNode, ...] = field(default=(), repr=False, compare=False)

    @property
    def removed(self) -> bool:
        return self.change == ChangeKind.REMOVED

    def walk(self) -> Iterator[ObjectNode]:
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

    # Ближайший объект с ID, владеющий ссылочным свойством.
    source: ObjectNode
    # Найденная цель в том же состоянии.
    target: ObjectNode
    # Реальная часть свойства, в том числе группировка без ID.
    owner: PartSyntax[PropertySyntax]
    # Объявление реальной части-владельца.
    schema: PartSchema
    # Исходная строка ссылочного свойства.
    property: PropertySyntax
    # Конкретная ссылка внутри скалярного или спискового значения.
    value: ReferenceSyntax

    @builtins.property
    def target_removed(self) -> bool:
        return self.target.removed

    @builtins.property
    def property_key(self) -> str:
        return f"{self.source.format}.{self.schema.label}.{self.property.name.text}"


@dataclass(frozen=True)
class NavigationLink:
    """Doc-ссылка с производной подписью; проверяется без создания ребра графа."""

    # Буквальная Markdown-подпись doc-ссылки.
    label: str
    # ID документа-цели.
    target_id: str
    # Часть, в собственном теле которой найдена ссылка.
    owner: PartSyntax[PropertySyntax]
    # Диапазон исходного текста; None у узла без исходной записи.
    span: Span | None = None


@dataclass(frozen=True)
class ReferenceLabelUpdate:
    """Обнаруженная устаревшая подпись ref; чтение не изменяет саму ссылку."""

    # Связь, у которой подпись расходится с заголовком цели.
    relation: Relation
    # Актуальный заголовок для последующей записи.
    expected: str


@dataclass(frozen=True)
class IdIndex:
    """Общий учёт занятых ID по состояниям и объявлениям операций.

    ID удалённых объектов остаются занятыми по свидетельствам создания.
    Одно лишь упоминание в ссылке ID не занимает. Наличие в этом индексе
    не означает наличие живой цели: её выбирают через WorkspaceView.live.
    """

    # ID → рабочие узлы разных состояний, включая REMOVED.
    occurrences: Mapping[str, tuple[ObjectNode, ...]]
    # ID → свидетельства занятости и независимого создания.
    declarations: Mapping[str, tuple[IdentityDeclaration, ...]]
    # Все занятые ID; одни лишь упоминания в ссылках их не занимают.
    occupied_ids: frozenset[str]


@dataclass(frozen=True)
class WorkspaceView:
    """Одно полное состояние: main либо вычисленный результат фичи.

    Документы, объекты и граф относятся только к этому состоянию.
    Дерево roots/children и индекс objects используют те же экземпляры узлов.
    Выборки live/removed вычисляются из objects, индексы связей — из relations.
    """

    # main либо полный ID фичи.
    name: str
    # Живая файловая проекция проверенного состояния.
    documents: tuple[WorkspaceDocument, ...]
    # Единый индекс рабочих узлов, включая удалённые.
    objects: Mapping[str, ObjectNode]
    # Проверенные связи ref-свойств внутри этого состояния.
    relations: tuple[Relation, ...]
    # ID источника → исходящие связи из relations.
    outgoing: Mapping[str, tuple[Relation, ...]]
    # ID цели → входящие связи из relations.
    incoming: Mapping[str, tuple[Relation, ...]]
    # Проверенные doc-ссылки; рёбра ref-графа из них не создаются.
    navigation: tuple[NavigationLink, ...]
    # Подсказки чтения о ref-свойствах; сама синхронизация ref/doc выполняется при
    # записи.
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

    # Общий проверенный каталог схем.
    catalog: SchemaCatalog
    # Явно разделённые состояния по именам.
    views: Mapping[str, WorkspaceView]
    # Общий учёт идентичности и занятости ID.
    ids: IdIndex
    # Исходные delta для объявлений; в живые документы не подмешиваются.
    deltas: tuple[DeltaInput, ...] = ()


@dataclass
class WorkspaceResult:
    """Проверенный Workspace либо workspace=None; частичные индексы не публикуются."""

    # Целый проверенный Workspace либо None при ошибках.
    workspace: Workspace | None
    # Ошибки в порядке обнаружения; пустой список при успехе.
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.workspace is not None and not self.diagnostics
