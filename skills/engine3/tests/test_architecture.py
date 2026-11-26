"""Проверки архитектуры engine3, включая импорты типов и код тестов.

Проверяется только engine3; filetx остаётся внешней зависимостью.
Вызовы через self/cls и super() считаются внутренними или унаследованными."""

from __future__ import annotations

import ast
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import unittest

from skills.engine3.core.models.common.builtins import (
    ChangeKind, DELTA_SERVICE_PROPERTIES, Route, Stage,
)

ROOT = Path(__file__).resolve().parents[3]
EXCLUDED = {".git", "__pycache__", "archive"}
PACKAGES = {"engine3"}


def source_modules(root):
    modules = {}

    for path in sorted((root / "skills/engine3").rglob("*.py")):
        relative = path.relative_to(root)

        if EXCLUDED.intersection(relative.parts):
            continue

        parts = relative.with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        modules[name] = path

    return modules


def canonical(name):
    # Установленный CLI импортирует соседние пакеты без префикса skills.
    return "skills." + name if name.split(".")[0] in PACKAGES else name


def import_graph(modules, trees):
    graph = {name: set() for name in modules}

    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]

        # Вложенные импорты и блоки TYPE_CHECKING тоже образуют зависимости.
        for node in ast.walk(trees[name]):
            if isinstance(node, ast.Import):
                targets = [canonical(alias.name) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = canonical(resolve_name("." * node.level + (node.module or ""), package))
                targets = []

                for alias in node.names:
                    child = base + "." + alias.name
                    targets.append(child if child in modules else base)
            else:
                continue

            graph[name].update(target for target in targets if target in modules)

    return graph


def private(name):
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def internal_owner(value):
    return (isinstance(value, ast.Name) and value.id in {"self", "cls"}
            or isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "super")


def private_accesses(tree):
    violations = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and private(node.attr) and not internal_owner(node.value):
            violations.append((node.lineno, ast.unparse(node)))
        elif isinstance(node, ast.ImportFrom):
            violations.extend((node.lineno, f"import {node.module}.{alias.name}")
                              for alias in node.names if private(alias.name))
        elif isinstance(node, ast.Call) and len(node.args) > 1:
            # Учитываем также доступ через getattr и mock.patch.object.
            reflective = (isinstance(node.func, ast.Name) and node.func.id in {"getattr", "setattr", "hasattr"}
                          or isinstance(node.func, ast.Attribute) and node.func.attr == "object")
            attribute = node.args[1]

            if (reflective and isinstance(attribute, ast.Constant) and isinstance(attribute.value, str)
                    and private(attribute.value) and not internal_owner(node.args[0])):
                violations.append((node.lineno, ast.unparse(node)))

    return violations


class ArchitectureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = source_modules(ROOT)
        cls.trees = {name: ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
                     for name, path in cls.modules.items()}

    def test_project_imports_are_acyclic_including_type_checking(self):
        self.assertTrue(self.modules)

        try:
            tuple(TopologicalSorter(import_graph(self.modules, self.trees)).static_order())
        except CycleError as error:
            self.fail("Circular imports: " + " -> ".join(error.args[1]))

    def test_no_external_private_access_in_source_or_tests(self):
        violations = [f"{self.modules[name].relative_to(ROOT)}:{line}: {expression}"
                      for name, tree in self.trees.items() for line, expression in private_accesses(tree)]
        self.assertEqual(violations, [], "\n".join(violations))

    def test_protocol_values_are_defined_only_in_common_builtins(self):
        """Запретить новые копии строк протокола в рабочем коде движка."""
        values = set(DELTA_SERVICE_PROPERTIES) | {
            item.value for kind in (ChangeKind, Route, Stage) for item in kind
        }
        violations = []

        for name, tree in self.trees.items():
            if ".tests." in name or name.endswith(".common.builtins"):
                continue

            ignored = set()

            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(node):
                    ignored.update(id(item) for item in ast.walk(node.body[0]))
                elif isinstance(node, ast.Assign) and any(
                        isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets):
                    # Публичное имя класса Source совпадает с названием свойства.
                    ignored.update(id(item) for item in ast.walk(node))

            violations.extend(f"{name}:{node.lineno}: {node.value}"
                              for node in ast.walk(tree) if id(node) not in ignored
                              and isinstance(node, ast.Constant) and isinstance(node.value, str)
                              and node.value in values)

        self.assertEqual(violations, [], "\n".join(violations))

    def test_core_and_operations_do_not_depend_on_outer_layers(self):
        graph = import_graph(self.modules, self.trees)
        violations = []

        for module, targets in graph.items():
            outer = ("skills.engine3.operations", "skills.engine3.adapters") if module.startswith(
                "skills.engine3.core.") else ("skills.engine3.adapters",) if module.startswith(
                "skills.engine3.operations.") else ()
            violations.extend(f"{module} -> {target}" for target in targets
                              if any(target == layer or target.startswith(layer + ".") for layer in outer))

        self.assertEqual(violations, [], "\n".join(violations))

    def test_guard_detects_a_type_only_import_cycle(self):
        modules = {"example.a": Path("example/a.py"), "example.b": Path("example/b.py")}
        trees = {
            "example.a": ast.parse("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from .b import B\n"),
            "example.b": ast.parse("from .a import A\n"),
        }

        with self.assertRaises(CycleError):
            tuple(TopologicalSorter(import_graph(modules, trees)).static_order())

    def test_guard_detects_private_aliases_and_reflection_but_allows_inherited_hooks(self):
        tree = ast.parse("""
class Example:
    def run(self):
        self._owned()
        super()._inherited()

other._hidden()
saved = other._hidden
getattr(other, "_hidden")()
""")
        self.assertCountEqual([line for line, _ in private_accesses(tree)], [7, 8, 9])


if __name__ == "__main__":
    unittest.main()
