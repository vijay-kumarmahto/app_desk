"""Static import checks for Project Structure §7."""

import ast
from importlib.util import resolve_name
from pathlib import Path
import unittest


PACKAGE = Path(__file__).resolve().parents[1] / "src" / "appdesk"
ALLOWED = {
    "domain": ("domain",),
    "application": ("application", "domain"),
    "presentation": ("presentation", "application", "domain"),
    "infrastructure": ("infrastructure", "application.ports", "domain"),
    "__main__": ("bootstrap",),
}


def imports(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            for alias in node.names:
                yield node.lineno, f"{base}.{alias.name}"


def violations(path, source):
    parts = path.with_suffix("").parts
    layer = parts[0]
    package = ".".join(("appdesk", *parts[:-1]))
    for line, name in imports(ast.parse(source, filename=str(path)), package):
        root, _, target = name.partition(".")
        if root == "appdesk":
            if layer == "bootstrap":
                continue
            allowed = ALLOWED.get(layer, ())
            if parts[:2] == ("infrastructure", "providers") and len(parts) >= 4:
                if target.startswith("infrastructure.providers."):
                    allowed = (f"infrastructure.providers.{parts[2]}",)
            if any(target == item or target.startswith(item + ".") for item in allowed):
                continue
        elif layer in ("domain", "application"):
            if root not in {"gi", "sqlite3", "subprocess", "apt", "apt_pkg", "snapd"}:
                continue
        else:
            continue
        yield f"{path}:{line} imports {name}"


class ArchitectureTest(unittest.TestCase):
    def test_package(self):
        files = sorted(PACKAGE.rglob("*.py"))
        self.assertTrue(files)
        errors = [
            error
            for file in files
            for error in violations(file.relative_to(PACKAGE), file.read_text())
        ]
        self.assertFalse(errors, "\n".join(errors))

    def test_forbidden_imports(self):
        cases = [
            ("domain/model.py", "from gi.repository import Gtk", "gi.repository.Gtk"),
            ("presentation/view.py", "from ..infrastructure.providers.snap import client",
             "appdesk.infrastructure.providers.snap.client"),
            ("application/query.py", "import appdesk.infrastructure.persistence as db",
             "appdesk.infrastructure.persistence"),
            ("infrastructure/providers/snap/client.py", "from .. import flatpak",
             "appdesk.infrastructure.providers.flatpak"),
            ("__main__.py", "from . import presentation", "appdesk.presentation"),
        ]
        for path, source, name in cases:
            with self.subTest(path=path):
                self.assertEqual(list(violations(Path(path), source)),
                                 [f"{path}:1 imports {name}"])

    def test_provider_can_use_ports_and_local_modules(self):
        path = Path("infrastructure/providers/snap/inventory.py")
        source = "from ....application.ports import discovery\nfrom . import client"
        self.assertEqual(list(violations(path, source)), [])
