import os
import unittest


@unittest.skipUnless(os.getenv("APPDESK_GUI_TESTS") == "1", "requires a GTK display")
class ShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from appdesk.presentation.main_window import Adw

        cls.app = Adw.Application()
        cls.app.register()

    def setUp(self):
        from appdesk.presentation.main_window import MainWindow

        from appdesk.infrastructure.persistence.preferences import Preferences
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_CONFIG_HOME=directory, XDG_CACHE_HOME=directory + "/cache"))
        self.window = MainWindow(self.app, Preferences())
        self.addCleanup(self.window.destroy)
        self.window.present()

    def test_navigation_without_providers(self):
        from gi.repository import GLib, Gtk

        window = self.window
        self.assertTrue(window.search.get_sensitive())
        self.assertIsNotNone(window.menu.get_popover())
        self.assertTrue(window.menu.grab_focus())
        for _ in range(12):
            self.assertTrue(window.child_focus(Gtk.DirectionType.TAB_FORWARD))
            if window.get_focus().is_ancestor(window.tabs):
                break
        for name in ("explore", "installed", "updates"):
            if name != "explore":
                self.assertTrue(window.tabs.child_focus(Gtk.DirectionType.RIGHT))
            focused = window.get_focus()
            self.assertTrue(focused.is_ancestor(window.tabs))
            self.assertTrue(focused.activate())
            loop = GLib.MainLoop()
            GLib.timeout_add(300, loop.quit)
            loop.run()
            self.assertEqual(window.stack.get_visible_child_name(), name)
            module = window.stack.get_visible_child()
            page = module.status if name == "installed" else module.get_child()
            if name == "installed":
                self.assertEqual(module.rows.get_n_items(), 0)
                self.assertFalse(module.refresh.get_visible())
            self.assertEqual(page.get_title(), f"{name.title()} unavailable")
            self.assertTrue(page.get_description().startswith("No "))
        window.settings.emit("clicked")
        self.assertEqual(window.get_visible_dialog().get_heading(), "Settings")

    def test_active_search_and_focus(self):
        from unittest.mock import Mock
        from gi.repository import GLib

        window = self.window
        stack = window.stack
        explore, installed, updates = (
            stack.get_child_by_name(name) for name in ("explore", "installed", "updates")
        )
        for page in (explore, installed, updates):
            page.search = Mock(wraps=page.search)

        window.search.grab_focus()
        window.search.set_text("editor")
        stack.set_visible_child_name("installed")
        self.assertEqual(window.search.get_text(), "")
        installed.search.assert_called_once_with("")
        window.settings.grab_focus()
        window.search.set_text("terminal")
        window.search.emit("activate")
        installed.search.assert_called_with("terminal")
        stack.set_visible_child_name("updates")
        window.search.set_text("kernel")
        loop = GLib.MainLoop()
        GLib.timeout_add(300, loop.quit)
        loop.run()
        explore.search.assert_not_called()
        self.assertEqual(installed.search.call_count, 2)
        self.assertEqual(updates.search.call_count, 2)
        updates.search.assert_called_with("kernel")
        stack.set_visible_child_name("explore")
        self.assertTrue(window.get_focus().is_ancestor(window.search))
        self.assertEqual(window.search.get_text(), "editor")
        explore.search.assert_called_once_with("editor")
        window.search.set_text("")
        explore.search.assert_called_with("")
        stack.set_visible_child_name("installed")
        self.assertEqual(window.get_focus(), window.settings)
        self.assertEqual(window.search.get_text(), "terminal")
        self.assertEqual(updates.search.call_count, 2)

    def test_theme_survives_reopening(self):
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import Adw, MainWindow

        window = self.window
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        window.search.set_text("editor")
        window.theme.emit("clicked")
        style = Adw.StyleManager.get_default()
        self.assertTrue(style.get_dark())
        self.assertIs(window.stack.get_visible_child(), page)
        self.assertEqual(window.search.get_text(), "editor")
        window.destroy()
        style.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        reopened = MainWindow(self.app, Preferences())
        self.addCleanup(reopened.destroy)
        reopened.present()
        self.assertTrue(style.get_dark())
        reopened.settings.emit("clicked")
        group = reopened.get_visible_dialog().get_extra_child()
        row = group.get_row_at_index(0)
        self.assertTrue(row.get_active())
        row.set_active(False)
        self.assertFalse(style.get_dark())
        self.assertFalse(Preferences().load_dark())

    def test_tab_switch_while_inventory_stalls(self):
        from threading import Event
        from gi.repository import GLib
        from appdesk.application.inventory import read_inventory
        from appdesk.application.ports.discovery import InventoryScope
        from appdesk.domain.identity import Partition
        from appdesk.presentation.jobs import ReadJobs

        started, release, finished = Event(), Event(), Event()
        loop = GLib.MainLoop()

        class StalledReader:
            def inventory(self, scope, cursor):
                started.set()
                release.wait(3)
                finished.set()
                raise TimeoutError

        jobs = ReadJobs()
        scope = InventoryScope(Partition("host", "dpkg", "system", "system"), 1)
        results = []
        jobs.submit("installed", scope,
                    lambda req: read_inventory(StalledReader(), req.scope, cancelled=req.cancelled),
                    lambda req, page: results.append(page), timeout_ms=2000)

        def switch():
            if not started.is_set():
                return GLib.SOURCE_CONTINUE
            self.window.stack.set_visible_child_name("updates")
            loop.quit()
            return GLib.SOURCE_REMOVE

        tick = GLib.timeout_add(10, switch)
        watchdog = GLib.timeout_add(1000, loop.quit)
        try:
            loop.run()
            self.assertEqual(self.window.stack.get_visible_child_name(), "updates")
            self.assertFalse(finished.is_set())
            self.assertEqual(results, [])
        finally:
            for source in (tick, watchdog):
                if GLib.MainContext.default().find_source_by_id(source):
                    GLib.source_remove(source)
            jobs.detach("installed")
            release.set()

    def test_installed_inventory_states(self):
        from dataclasses import replace
        from appdesk.application.capabilities import CapabilityRegistry
        from appdesk.application.inventory import InventoryService
        from appdesk.domain.capabilities import ReadOperation
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.domain.identity import InstallKey, Partition
        from appdesk.domain.software import Installation, InstallationState
        from appdesk.infrastructure.environment import probe_environment
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow

        root = Partition("fixture", "dpkg", "system", "system")

        class Reader:
            def inventory(self, scope, cursor):
                empty = ReadPage(root, scope.generation, "all", Coverage.COMPLETE)
                if scope.generation == 1:
                    return empty
                if scope.generation == 2:
                    return replace(empty, coverage=Coverage.INACCESSIBLE, reason="Access denied")
                if scope.generation == 3:
                    return replace(empty, coverage=Coverage.INCOMPLETE, reason="Scan interrupted")
                item = Installation(
                    key=InstallKey(root, "editor", "amd64"), name="Editor", version="1",
                    revision=None, origin=None, input_format="deb", software_type="app",
                    scope="system", state=InstallationState.INSTALLED, verified=True,
                    generation=scope.generation,
                )
                other = replace(item, key=replace(item.key, architecture="i386"),
                                state=InstallationState.RESIDUAL)
                result = replace(empty, records=(item, other))
                if scope.generation == 4:
                    return replace(result, coverage=Coverage.INCOMPLETE, reason="Scan interrupted")
                return result

        registry = CapabilityRegistry()
        registry.register(ReadOperation.INVENTORY, root, Reader)
        service = InventoryService(registry, root,
                                   lambda gen: probe_environment("fixture", gen, {root: lambda: True}))
        window = MainWindow(self.app, Preferences(), service)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()

        def refresh(initial=False):
            if not initial:
                page.refresh.emit("clicked")
            self.wait_for_inventory(page)

        for title in ("No installations found", "Inventory inaccessible", "Inventory incomplete"):
            refresh(initial=title == "No installations found")
            self.assertTrue(page.status.get_visible())
            self.assertEqual(page.status.get_title(), title)
            self.assertFalse(page.scroller.get_visible())
        refresh()
        self.assertTrue(page.warning.get_visible())
        self.assertIn("Scan interrupted", page.warning.get_text())
        self.assertTrue(page.scroller.get_visible())
        self.assertEqual(page.table.get_model().get_n_items(), 2)
        refresh()
        self.assertFalse(page.warning.get_visible())
        window.search.set_text("missing")
        window.search.emit("activate")
        self.assertEqual(page.status.get_title(), "No matches")
        window.search.set_text("")
        self.assertEqual(page.rows.get_n_items(), 2)

    @unittest.skipUnless(os.getenv("APPDESK_NATIVE_TESTS") == "1", "requires native dpkg host")
    def test_live_inventory_matches_status_without_apt(self):
        from pathlib import Path
        from unittest.mock import patch
        from appdesk.bootstrap import build_inventory
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow

        expected = {}
        for stanza in Path("/var/lib/dpkg/status").read_text().strip().split("\n\n"):
            fields = dict(line.split(": ", 1) for line in stanza.splitlines()
                          if not line.startswith((" ", "\t")) and ": " in line)
            _, error, state = fields["Status"].split()
            if state == "not-installed":
                continue
            if state == "config-files":
                kind = "residual"
            elif error == "ok" and state in {"installed", "triggers-pending", "triggers-awaited"}:
                kind = "installed"
            else:
                kind = "broken"
            expected[fields["Package"], fields["Architecture"]] = kind

        with patch.dict(os.environ, PATH=""):
            window = MainWindow(self.app, Preferences(), build_inventory())
            self.addCleanup(window.destroy)
            window.present()
            window.stack.set_visible_child_name("installed")
            page = window.stack.get_visible_child()
            self.wait_for_inventory(page)
        self.assertTrue(page.result.complete, page.result.reason)
        self.assertEqual(page.generation, 1)
        model = page.table.get_model()
        self.assertEqual(model.get_n_items(), len(expected))
        actual = {}
        for row in model:
            item = row.item
            self.assertEqual(item.key.partition, page.service.partition)
            actual[item.key.native_instance, item.key.architecture] = item.state.value
        self.assertEqual(actual, expected)
        window.stack.set_visible_child_name("explore")
        window.stack.set_visible_child_name("installed")
        self.assertEqual(page.generation, 1)

    def wait_for_inventory(self, page):
        self.wait_until(lambda: page.result is not None)

    def wait_until(self, ready, timeout=12000):
        from gi.repository import GLib

        loop = GLib.MainLoop()

        def poll():
            if not ready():
                return GLib.SOURCE_CONTINUE
            loop.quit()
            return GLib.SOURCE_REMOVE

        tick = GLib.timeout_add(20, poll)
        watchdog = GLib.timeout_add(timeout, loop.quit)
        loop.run()
        for source in (tick, watchdog):
            if GLib.MainContext.default().find_source_by_id(source):
                GLib.source_remove(source)
        self.assertTrue(ready())

    @unittest.skipUnless(os.path.isfile("/usr/bin/dpkg-query"), "requires dpkg-query")
    def test_cached_startup_and_external_changes(self):
        from pathlib import Path
        from threading import Event
        from tempfile import TemporaryDirectory
        from appdesk.application.capabilities import CapabilityRegistry
        from appdesk.application.inventory import InventoryService
        from appdesk.domain.capabilities import ReadOperation
        from appdesk.domain.identity import Partition
        from appdesk.infrastructure.environment import probe_environment
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.infrastructure.persistence.projections import InventoryCache, load_inventory
        from appdesk.infrastructure.persistence.sqlite import open_cache
        from appdesk.infrastructure.providers.debian.dpkg_inventory import DpkgReader
        from appdesk.presentation.main_window import MainWindow
        from contextlib import closing

        database = Path(self.enterContext(TemporaryDirectory()))
        status = database / "status"
        source = Path(__file__).parent / "fixtures/debian/status"
        initial = source.read_text().split("\n\n")[0]
        status.write_text(initial + "\n")
        root = Partition("fixture", "dpkg", "system", "system")
        gate = Event()
        gate.set()
        self.addCleanup(gate.set)

        def reader():
            gate.wait(5)
            return DpkgReader(database)

        def launch():
            registry = CapabilityRegistry()
            registry.register(ReadOperation.INVENTORY, root, reader)
            service = InventoryService(registry, root, lambda gen: probe_environment(
                "fixture", gen, {root: lambda: True}), cache=InventoryCache())
            window = MainWindow(self.app, Preferences(), service)
            self.addCleanup(window.destroy)
            window.present()
            window.stack.set_visible_child_name("installed")
            return window, window.stack.get_visible_child()

        first, page = launch()
        self.wait_for_inventory(page)
        self.assertTrue(page.result.complete, page.result.reason)
        self.assertEqual(page.rows.get_n_items(), 1)
        first.destroy()
        gate.clear()
        window, page = launch()
        self.wait_until(lambda: page.rows.get_n_items() > 0, timeout=3000)
        self.assertIsNone(page.result)
        self.assertEqual(page.rows.get_n_items(), 1)
        self.assertIn("Stale", page._status_text(page.rows.get_item(0).item))
        self.assertTrue(page.warning.get_visible())
        gate.set()
        self.wait_for_inventory(page)
        self.assertFalse(page.stale)

        def refresh():
            page.refresh.emit("clicked")
            self.wait_for_inventory(page)

        window.search.set_text("new-editor")
        window.search.emit("activate")
        status.write_text(initial + "\n\n" + initial.replace("libexample", "new-editor") + "\n")
        refresh()
        self.assertEqual(page.rows.get_n_items(), 1)
        self.assertEqual(page.rows.get_item(0).item.name, "new-editor")
        window.search.set_text("")
        self.assertEqual(page.rows.get_n_items(), 2)
        status.unlink()
        refresh()
        self.assertFalse(page.result.complete)
        self.assertEqual(page.rows.get_n_items(), 2)
        self.assertIn("dpkg", page.warning.get_text())
        self.assertEqual(len(page.stale), 2)
        with closing(open_cache()) as db:
            self.assertEqual(len(load_inventory(db, root)), 2)
        status.write_text(initial + "\n")
        refresh()
        self.assertTrue(page.result.complete)
        self.assertEqual(page.rows.get_n_items(), 1)
        self.assertFalse(page.warning.get_visible())
        with closing(open_cache()) as db:
            self.assertEqual([row.name for row in load_inventory(db, root)], ["libexample"])

        # An unusable XDG location must not suppress fresh provider data.
        from unittest.mock import patch
        with patch.dict(os.environ, XDG_CACHE_HOME=str(status)):
            refresh()
        self.assertTrue(page.result.complete)
        self.assertEqual(page.rows.get_n_items(), 1)
        self.assertIn("Cache unavailable", page.warning.get_text())
