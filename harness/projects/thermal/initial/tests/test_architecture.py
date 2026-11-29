"""Границы слоёв являются исполняемым архитектурным контрактом."""

import ast
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import unittest


class ArchitectureTests(unittest.TestCase):
    def test_dependencies_follow_layer_boundaries_and_have_no_cycles(self):
        root = Path(__file__).resolve().parents[1]
        modules = {}
        for path in (root / "thermal").rglob("*.py"):
            parts = path.relative_to(root).with_suffix("").parts
            name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            modules[name] = path
        allowed = {"domain": {"domain"}, "calculation": {"domain", "calculation"},
                   "scheduling": {"domain", "scheduling"},
                   "application": {"domain", "calculation", "scheduling", "application"},
                   "adapters": {"domain", "scheduling", "application", "adapters"},
                   "cli": {"adapters", "application"}, "__main__": {"cli"}}
        graph = {name: set() for name in modules}
        for name, path in modules.items():
            package = name if path.name == "__init__" else name.rpartition(".")[0]
            for node in ast.walk(ast.parse(path.read_text())):
                targets = []
                if isinstance(node, ast.Import):
                    targets = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom):
                    targets = [resolve_name("." * node.level + (node.module or ""), package)]
                for target in targets:
                    if not target.startswith("thermal."):
                        continue
                    self.assertIn(target.split(".")[1], allowed[name.split(".")[1]], f"{name} -> {target}")
                    if target in graph:
                        graph[name].add(target)
        tuple(TopologicalSorter(graph).static_order())


if __name__ == "__main__":
    unittest.main()
