"""Загрузка документов из снимка порта, без pathlib/open и управления Git."""

from ..core.models.common import Source
from ..core.models.delta import FeatureHistory
from ..core.models.syntax import SymbolSyntax
from ..core.models.workspace import DocumentInput
from ..core.syntax import Lexer, Parser
from .paths import relative_path
from .ports import StorageError


class InvalidDocuments(Exception):
    def __init__(self, diagnostics):
        self.diagnostics = diagnostics


class SnapshotReader:
    def __init__(self, snapshot, layout):
        self.snapshot = snapshot
        self.layout = layout
        self.parser = Parser(Lexer())
        self.parsed = {}

    def document(self, physical, logical=None):
        if physical not in self.parsed:
            image = self.snapshot.files.get(physical)
            if image is None:
                raise StorageError("operation.missing_file", "Required document was not found", physical)
            self.parsed[physical] = self.parse(physical, image, physical)
        document = self.parsed[physical]
        return DocumentInput(logical, document.tree) if logical is not None else document

    def parse(self, physical, image, logical):
        try:
            text = image.content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise StorageError("operation.encoding", "Document must be UTF-8", physical) from error
        parsed = self.parser.parse_document(Source(physical, text))
        if not parsed.ok:
            raise InvalidDocuments(parsed.diagnostics)
        return DocumentInput(logical, parsed.tree)

    def subtree(self, prefix):
        return {path[len(prefix) + 1:]: image for path, image in self.snapshot.files.items()
                if path.startswith(prefix + "/")}

    def knowledge(self, files=None):
        files = self.subtree(self.layout.main) if files is None else files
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
                raise StorageError("operation.main_format", "Feature materials cannot be stored as main knowledge", physical)
            documents.append(document)
        return tuple(documents)

    def deltas(self, feature_root):
        prefix = feature_root + "/" + self.layout.delta
        return tuple(self.document(prefix + "/" + path, path)
                     for path in sorted(self.subtree(prefix)) if path.endswith(".md"))

    def completed(self, exclude=None):
        subtrees = self.subtree(self.layout.archive)
        names = sorted({path.split("/", 1)[0] for path in subtrees if "/" in path})
        result = []
        for name in names:
            if name == exclude:
                continue
            root = self.layout.archive + "/" + name
            result.append(FeatureHistory(self.document(root + "/" + self.layout.spec), self.deltas(root)))
        return tuple(result)
