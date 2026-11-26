"""Сборка состояния фичи из T, delta и материалов существующими сервисами ядра."""

from __future__ import annotations

from typing import Iterable, Mapping

from .delta import DeltaApplier
from .formats import DocumentValidator
from .models.delta import DeltaResult
from .models.workspace import DocumentInput, IdentityDeclaration, WorkspaceResult, WorkspaceView
from .workspace import WorkspaceBuilder
from .workspace.content import part_id


class FeatureWorkspaceComposer:
    """Связывает проверку полных документов с применением delta.

    builder проверяет и индексирует готовое состояние.
    applier вычисляет изменения относительно исходного T.
    Этот класс задаёт порядок их вызова и не дублирует алгоритм сборки.
    """

    def __init__(
        self,
        validator: DocumentValidator,
        *,
        builder: WorkspaceBuilder | None = None,
        applier: DeltaApplier | None = None,
    ) -> None:
        self.builder = WorkspaceBuilder(validator) if builder is None else builder
        self.applier = DeltaApplier(validator) if applier is None else applier

    def base(
        self,
        documents: Iterable[DocumentInput],
        *,
        declarations: Iterable[IdentityDeclaration] = (),
    ) -> WorkspaceResult:
        """Проверить исходные документы и занятость ID без применения delta."""
        return self.builder.build(documents, declarations=declarations)

    def compose(
        self,
        main: Iterable[DocumentInput],
        completed: Iterable[DocumentInput],
        spec: DocumentInput,
        delta: Iterable[DocumentInput],
        *,
        declarations: Iterable[IdentityDeclaration] = (),
    ) -> DeltaResult:
        """Проверить T вместе со spec и архивными метаданными, затем применить delta.

        Если исходное состояние неверно, применение не запускается.
        При успехе результат содержит отдельное состояние текущей фичи.
        """
        built = self.base([*main, *completed, spec], declarations=declarations)

        if built.workspace is None or built.diagnostics:
            return DeltaResult(None, diagnostics=built.diagnostics)

        feature = part_id(spec.tree.parts[0])
        assert feature is not None  # ID корня проверен при сборке исходного состояния.

        return self.applier.apply(built.workspace, feature, delta)

    def attach(
        self,
        view: WorkspaceView,
        materials: Iterable[DocumentInput],
        *,
        current: Mapping[str, str],
        declarations: Iterable[IdentityDeclaration] = (),
        base: Iterable[DocumentInput] | None = None,
    ) -> WorkspaceResult:
        """Добавить материалы к вычисленному view и заново проверить ссылки.

        current связывает типы материалов с ID именно текущей фичи.
        Если base задан, он остаётся отдельным main, а дополненный результат
        сохраняет имя фичи. Иначе дополненный результат становится main
        нового Workspace. Узлы REMOVED сохраняются через previous.
        """
        documents = [*(DocumentInput(doc.path, doc.tree, doc.origins) for doc in view.documents), *materials]

        if base is None:
            return self.builder.build(documents, declarations=declarations,
                                      previous={"main": view}, current=current)

        return self.builder.build(base, declarations=declarations,
            views={view.name: documents}, previous={view.name: view}, current=current)
