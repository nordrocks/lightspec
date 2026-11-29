"""Загрузка документов из снимка порта, без pathlib/open и управления Git."""

from __future__ import annotations

from hashlib import sha256
from types import MappingProxyType
from typing import Callable, Mapping

from ..core.identifiers import valid_id
from ..core.models.common import Diagnostic, Source
from ..core.models.common.builtins import ChangeKind
from ..core.models.syntax import DocumentSyntax, SymbolSyntax
from ..core.models.workspace import DeltaInput, DocumentInput, IdentityDeclaration, WorkspaceView
from ..core.syntax import Lexer, Parser, Serializer
from ..core.syntax.lexer import TokenKind
from ..core.workspace.content import part_id
from ..core.workspace.declarations import delta_declarations
from ..core.workspace.labels import synchronized
from .models.errors import OperationDiagnosticsError, OperationError
from .models.layout import WorkspaceLayout
from .paths import component_name, relative_path, TARGETS_ROOT
from .ports import FileImage, FileSnapshot, StoragePort


class WorkspaceFiles:
    """Открывает снимки проекта с выбранным входом для сборки знаний.

    storage читает и записывает файлы через порт транзакций.
    layout задаёт каталоги и имена материалов.
    target_main — явный вход T: файлы main до применения текущей фичи.
    Если T не задан, исходными данными служит рабочий main.
    """

    def __init__(
        self,
        storage: StoragePort,
        layout: WorkspaceLayout | None = None,
        *,
        target_main: Mapping[str, FileImage] | None = None,
        target_feature: str | None = None,
    ) -> None:
        """Сохранить зависимости и отдельную карту T, проверить размещение файлов.

        Корни main, active и archive не могут совпадать или вкладываться
        друг в друга. Имена материалов должны быть разными компонентами пути.
        Некорректное размещение отклоняется до чтения и записи проекта.
        """
        self.storage = storage
        self.layout = WorkspaceLayout() if layout is None else layout
        self.target_main = None if target_main is None else MappingProxyType(dict(target_main))
        self.target_scope = TARGETS_ROOT + "/" + component_name(target_feature) if target_feature else None
        roots = (self.layout.main, self.layout.active, self.layout.archive)

        for area in roots:
            relative_path(area)

            if roots.count(area) > 1 or any(other != area and area.startswith(other + "/") for other in roots):
                raise OperationError("operation.layout", "Workspace roots must be distinct and disjoint")

        names = (self.layout.spec, self.layout.plan, self.layout.testrun, self.layout.delta)

        if len(set(names)) != len(names):
            raise OperationError("operation.layout", "Material names must be distinct")

        for name in names:
            component_name(name)

    def open(self) -> WorkspaceSnapshotReader:
        """Снять состояние рабочих файлов и открыть чтение с подстановкой T."""
        return self._open(use_target=True)

    def open_current(self) -> WorkspaceSnapshotReader:
        """Открыть фактический рабочий main для проверки состояния на диске."""
        return self._open(use_target=False)

    def _open(self, *, use_target: bool) -> WorkspaceSnapshotReader:
        scopes: tuple[str, ...] = (self.layout.main, self.layout.archive, self.layout.active)
        if self.target_scope is not None:
            scopes += (self.target_scope,)
        snapshot = self.storage.snapshot(scopes)
        reader = WorkspaceSnapshotReader(snapshot, self.layout)
        if use_target:
            reader.target_main = self.target_main
            if reader.target_main is None and self.target_scope is not None:
                marker = self.target_scope + "/saved"
                if marker in snapshot.files:
                    reader.target_main = reader.subtree(self.target_scope + "/main")
                elif reader.subtree(self.target_scope):
                    raise OperationError("operation.target_main", "Saved target main is incomplete; supply --target-main-root")

        return reader

    def target_updates(self, reader: WorkspaceSnapshotReader, *, clear: bool = False) -> dict[str, FileImage | None]:
        """Подготовить локальный снимок T в той же транзакции, что материалы."""
        scope = self.target_scope
        if scope is None or (not clear and self.target_main is None):
            return {}
        updates: dict[str, FileImage | None] = {scope + "/" + path: None for path in reader.subtree(scope)}
        if not clear:
            assert self.target_main is not None
            updates[scope + "/saved"] = FileImage(b"1\n", 0o600)
            updates.update({scope + "/main/" + relative_path(path): image for path, image in self.target_main.items()})
        return updates

    def target_input(self) -> dict[str, dict[str, str | int]] | None:
        """Вернуть хеши и режимы файлов T для описания намерения операции.

        Содержимое T в это описание не попадает. None означает, что явного
        входа нет; пустой словарь означает явно переданный пустой main.
        """
        return None if self.target_main is None else {
            path: {"sha256": sha256(image.content).hexdigest(), "mode": image.mode}
            for path, image in sorted(self.target_main.items())}


class WorkspaceSnapshotReader:
    """Читает документы из одного снимка без повторных обращений к диску.

    snapshot содержит рабочие байты для проверки перед записью.
    target_main подменяет только входные файлы main, если передан T.
    parsed хранит уже разобранные документы по физическому пути.
    Это локальный кеш чтения, а не история объектов или индекс ID.
    """

    def __init__(
        self,
        snapshot: FileSnapshot,
        layout: WorkspaceLayout,
        target_main: Mapping[str, FileImage] | None = None,
    ) -> None:
        # Фактические рабочие байты: основа проверки внешних правок перед записью.
        self.snapshot = snapshot
        self.layout = layout
        # Отдельный вход T подменяет чтение main, но не рабочий снимок.
        self.target_main = target_main
        self.parser = Parser(Lexer())
        # Документы, явно загруженные в ходе этой операции, по физическим путям.
        self.parsed: dict[str, DocumentInput] = {}
        self._declaration_cache: tuple[IdentityDeclaration, ...] | None = None
        self._knowledge_cache: tuple[DocumentInput, ...] | None = None

    def image(self, physical: str) -> FileImage | None:
        """Вернуть байты по пути проекта, учитывая подстановку T для main.

        Если файл отсутствует в выбранном входе, вернуть None.
        """
        prefix = self.layout.main + "/"

        if self.target_main is not None and physical.startswith(prefix):
            return self.target_main.get(physical[len(prefix):])

        return self.snapshot.files.get(physical)

    def main_files(self) -> Mapping[str, FileImage]:
        """Вернуть файлы входа main с путями относительно его каталога."""
        return self.subtree(self.layout.main) if self.target_main is None else self.target_main

    def document(self, physical: str, logical: str | None = None) -> DocumentInput:
        """Разобрать файл один раз и при необходимости сменить логический путь.

        physical — путь в проекте, logical — путь в собираемом состоянии.
        Смена пути создаёт новую обёртку над тем же AST; дерево не копируется.
        """
        if physical not in self.parsed:
            image = self.image(physical)

            if image is None:
                raise OperationError("operation.missing_file", "Required document was not found", physical)

            self.parsed[physical] = self.parse(physical, image, physical)

        document = self.parsed[physical]

        return DocumentInput(logical, document.tree) if logical is not None else document

    def parse(self, physical: str, image: FileImage, logical: str) -> DocumentInput:
        """Декодировать UTF-8 и вернуть AST с заданным логическим путём.

        Ошибки кодировки и синтаксиса передаются как исключения операций.
        physical сохраняется в исходнике для точной диагностики.
        """
        try:
            text = image.content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise OperationError("operation.encoding", "Document must be UTF-8", physical) from error

        parsed = self.parser.parse_document(Source(physical, text))

        if parsed.tree is None or parsed.diagnostics:
            raise OperationDiagnosticsError(parsed.diagnostics)

        return DocumentInput(logical, parsed.tree)

    def subtree(self, prefix: str) -> dict[str, FileImage]:
        """Выбрать рабочие файлы под каталогом, убрав его префикс из путей."""
        return {path[len(prefix) + 1:]: image for path, image in self.snapshot.files.items()
                if path.startswith(prefix + "/")}

    def knowledge(self, files: Mapping[str, FileImage] | None = None) -> tuple[DocumentInput, ...]:
        """Разобрать Markdown знаний в стабильном порядке путей.

        Другие файлы пропускаются. Материалы spec/plan/testrun внутри main
        считаются ошибкой: они должны находиться в каталоге своей фичи.
        """
        current = files is None
        if current and self._knowledge_cache is not None:
            return self._knowledge_cache
        files = self.main_files() if files is None else files
        documents = []

        for path, image in sorted(files.items()):
            relative_path(path)

            if not path.endswith(".md"):
                continue

            physical = self.layout.main + "/" + path
            document = self.parse(physical, image, path)
            root = document.tree.parts[0] if document.tree.parts else None
            kind = next((item.value.text for item in root.annotation.items
                         if item.name.text == "type" and isinstance(item.value, SymbolSyntax)), None) if root and root.annotation else None

            if kind in {"spec", "plan", "testrun"}:
                raise OperationError("operation.main_format", "Feature materials cannot be stored as main knowledge", physical)

            documents.append(document)

        knowledge = tuple(documents)
        if current:
            self._knowledge_cache = knowledge
        return knowledge

    def deltas(self, feature_root: str) -> tuple[DocumentInput, ...]:
        """Прочитать Markdown текущей delta, сохранив её относительные пути."""
        prefix = feature_root + "/" + self.layout.delta

        return tuple(self.document(prefix + "/" + path, path)
                     for path in sorted(self.subtree(prefix)) if path.endswith(".md"))

    def completed(self, exclude: str | None = None) -> tuple[DocumentInput, ...]:
        return self.feature_specs(self.layout.archive, exclude)

    def feature_specs(self, area: str, exclude: str | None = None) -> tuple[DocumentInput, ...]:
        """Собрать spec всех фич области, кроме явно исключённой папки."""
        subtrees = self.subtree(area)
        names = sorted({path.split("/", 1)[0] for path in subtrees if "/" in path})
        result = []

        for name in names:
            if name == exclude:
                continue

            root = area + "/" + name
            result.append(self.document(root + "/" + self.layout.spec))

        return tuple(result)

    def declarations(self, exclude: str | None = None) -> tuple[IdentityDeclaration, ...]:
        """Собрать занятые ID из материалов и записей ADDED.

        Заголовки материалов читаются отдельно от их тел. Из delta извлекаются
        объявления идентичности; старые операции не применяются повторно.
        Поэтому исторические ссылки не обязаны разрешаться в текущем main.
        exclude задаётся полным путём папки фичи.
        """
        if exclude is None and self._declaration_cache is not None:
            return self._declaration_cache

        result = []

        for area in (self.layout.archive, self.layout.active):
            files = self.subtree(area)
            names = sorted({path.split("/", 1)[0] for path in files if "/" in path})

            for name in names:
                root = area + "/" + name

                if root == exclude:
                    continue

                spec = self.document(root + "/" + self.layout.spec)
                feature = part_id(spec.tree.parts[0])

                if feature is None or not valid_id(feature):
                    raise OperationError("operation.feature_id", "Feature requires a valid ID", spec.path)

                for file in (self.layout.spec, self.layout.plan, self.layout.testrun):
                    path = root + "/" + file

                    if path not in self.snapshot.files:
                        continue

                    try:
                        source = Source(path, self.snapshot.files[path].content.decode("utf-8"))
                    except UnicodeDecodeError as error:
                        raise OperationError("operation.encoding", "Material must be UTF-8", path) from error

                    scanned = Lexer().scan(source)

                    if not scanned.ok:
                        raise OperationDiagnosticsError(scanned.diagnostics)

                    heading_start = None
                    for token in scanned.tokens:
                        if token.kind == TokenKind.HEADING_MARK:
                            heading_start = token.span.start
                        if token.kind != TokenKind.EOL or heading_start is None:
                            continue
                        header = self.parser.parse_document(source.span(heading_start, token.span.end))
                        heading_start = None

                        if header.tree is None or header.diagnostics:
                            raise OperationDiagnosticsError(header.diagnostics)

                        identifier = part_id(header.tree.parts[0])
                        has_id = any(item.name.text == "id" for item in (header.tree.parts[0].annotation.items if header.tree.parts[0].annotation else ()))

                        if has_id and identifier is None:
                            raise OperationError("operation.object_id", "Material ID must be a quoted string", path)

                        if identifier is not None:
                            if not valid_id(identifier):
                                raise OperationError("operation.object_id", "Material requires valid IDs", path)

                            result.append(IdentityDeclaration(identifier, ChangeKind.ADDED, feature,
                                path=path, span=header.tree.parts[0].span))

                diagnostics: list[Diagnostic] = []
                result.extend(delta_declarations(tuple(DeltaInput(feature, doc) for doc in self.deltas(root)), diagnostics))

                if diagnostics:
                    raise OperationDiagnosticsError(diagnostics)

        declarations = tuple(result)
        if exclude is None:
            self._declaration_cache = declarations
        return declarations


DocumentRender = Callable[[WorkspaceSnapshotReader, str, DocumentSyntax, WorkspaceView | None], FileImage]


def render_document(reader: WorkspaceSnapshotReader, physical: str, tree: DocumentSyntax,
                    view: WorkspaceView | None) -> FileImage:
    """Синхронизировать подписи ссылок и сериализовать отдельную проекцию AST.

    Режим доступа берётся у файла назначения, затем у исходного файла.
    Если обоих нет, используется стандартный режим нового FileImage.
    """
    rendered = Serializer().document(synchronized(tree, view))
    before = reader.image(physical)
    source = reader.image(tree.source.name) if tree.source is not None else None

    return FileImage(rendered.encode("utf-8"), (before or source or FileImage(b"")).mode)
