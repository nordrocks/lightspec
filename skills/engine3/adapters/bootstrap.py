"""Чтение пресета и сборка единого справочного пакета; workspace не открывается."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from ..core.formats import DocumentValidator, SchemaCompiler
from ..core.formats.controls import MATERIALS
from ..core.formats.descriptions import DescriptionLoader
from ..core.formats.extensions import extend_formats, extension_targets, format_name
from ..core.formats.presentation import present_format
from ..core.models.common import Diagnostic, Source
from ..core.models.formats.descriptions import FormatDescription
from ..core.models.profiles import Profile
from ..core.models.syntax import ExtensionSyntax, FormatSyntax
from ..core.syntax import Lexer, Parser, Serializer
from ..operations.models.errors import OperationDiagnosticsError
from .configuration import MATERIAL_FORMATS, ProjectConfiguration
from .inputs import CliInputError, load_profile


@dataclass(frozen=True)
class BootstrapPackage:
    validator: DocumentValidator
    profile: Profile
    definitions: tuple[FormatSyntax, ...]
    descriptions: dict[str, str]
    revision: str
    markdown: str

    def data(self) -> dict[str, object]:
        return {"version": 1, "revision": self.revision, "unchanged": False, "markdown": self.markdown}


def load_bootstrap(config: ProjectConfiguration) -> BootstrapPackage:
    parser = Parser(Lexer())
    loader = DescriptionLoader(parser)
    base: dict[str, FormatDescription] = {}
    definitions = []
    extensions: list[tuple[str, ExtensionSyntax]] = []
    descriptions: list[tuple[str, FormatDescription]] = []
    paths = [MATERIAL_FORMATS / (name + ".md") for name in ("spec", "plan", "testrun")]
    entries = sorted(config.formats.iterdir())
    if any(not path.is_file() or path.suffix != ".md" for path in entries):
        raise CliInputError("Preset formats/ accepts only Markdown description files")
    paths.extend(entries)
    for index, path in enumerate(paths):
        result = loader.parse(Source(str(path), path.read_bytes().decode("utf-8")))
        if result.tree is None or result.diagnostics:
            raise OperationDiagnosticsError(result.diagnostics)
        description = result.tree
        if description.schema is not None:
            name = format_name(description.schema)
            if name in base or (index >= 3 and name in MATERIALS):
                raise OperationDiagnosticsError([Diagnostic("schema.duplicate_format",
                    f"Format {name} is already declared or reserved", description.schema.span)])
            base[name] = description
            definitions.append(description.schema)
        else:
            assert description.extension is not None
            extensions.append((path.stem, description.extension))
            descriptions.append((path.stem, description))
    merged = extend_formats(definitions, extensions)
    if merged.tree is None or merged.diagnostics:
        raise OperationDiagnosticsError(merged.diagnostics)
    compiled = SchemaCompiler().compile(merged.tree)
    if compiled.catalog is None or compiled.diagnostics:
        raise OperationDiagnosticsError(compiled.diagnostics)
    validator = DocumentValidator(compiled.catalog)
    profile = load_profile(config.profile, validator)
    extras: dict[str, list[FormatDescription]] = {}
    for key, description in descriptions:
        definition, _ = extension_targets(definitions, key)[0]
        extras.setdefault(format_name(definition), []).append(description)
    names = ["spec", "plan", "testrun", *sorted(set(base) - MATERIALS)]
    formats = {format_name(definition): definition for definition in merged.tree}
    rendered = {name: present_format(base[name], extras.get(name, [])) for name in names}

    def cell(text: str | None) -> str:
        return (text or "").replace("|", "\\|").replace("\r", " ").replace("\n", " ")

    table = "| Тип | Назначение | Размещение |\n|---|---|---|\n" + "\n".join(
        f"| `{name}` | {cell(base[name].purpose)} | `{cell(base[name].placement)}` |" for name in names)
    profile_text = config.profile.read_bytes().decode("utf-8").strip()
    delta = (MATERIAL_FORMATS / "delta.md").read_bytes().decode("utf-8").strip()
    body = "\n\n".join(["Используйте этот пакет повторно, пока его полный текст есть в контексте. "
        "Авторский текст расширений добавлен в конец соответствующих описаний форматов.",
        table, *rendered.values(), "# Протокол delta\n\n" + delta]).rstrip() + "\n"
    # Скрытые Registry и профиль остаются входами ревизии: изменение правил
    # проверки должно обновлять пакет, даже если авторская проза не изменилась.
    revision_input = json.dumps({"markdown": body, "profile": profile_text,
        "registry": {name: Serializer().schema(formats[name]) for name in names}},
        ensure_ascii=False, sort_keys=True)
    revision = "sha256:" + hashlib.sha256(("lightspec-bootstrap:2\n" + revision_input).encode("utf-8")).hexdigest()
    markdown = "# Bootstrap lightspec\n\nВерсия: 1\nРевизия: " + revision + "\n\n" + body
    return BootstrapPackage(validator, profile, tuple(merged.tree), rendered, revision, markdown)
