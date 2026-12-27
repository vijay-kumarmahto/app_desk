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
        records = self.all_inventory_rows(page)
        self.assertEqual(len(records), len(expected))
        actual = {}
        for item in records:
            self.assertEqual(item.key.partition, page.service.partition)
            actual[item.key.native_instance, item.key.architecture] = item.state.value
        self.assertEqual(actual, expected)
        window.stack.set_visible_child_name("explore")
        window.stack.set_visible_child_name("installed")
        self.assertEqual(page.generation, 1)

    def all_inventory_rows(self, page):
        """Check every displayed page against the original full-inventory assertions."""
        records = []
        seen = set()
        while True:
            model = page.table.get_model()
            self.assertLessEqual(model.get_n_items(), 100)
            for row in model:
                self.assertNotIn(row.item.key, seen)
                seen.add(row.item.key)
                records.append(row.item)
            if not page.next.get_sensitive():
                return records
            self.assertEqual(model.get_n_items(), 100)
            page.next.emit("clicked")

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

    def test_refresh_focus_survives_tab_switch(self):
        from unittest.mock import Mock
        from appdesk.domain.identity import Partition
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow

        service = Mock(partition=Partition("fixture", "dpkg", "system", "system"))
        window = MainWindow(self.app, Preferences(), service)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        refresh = window.stack.get_visible_child().refresh
        window.search.grab_focus()
        self.assertTrue(refresh.grab_focus())
        from gi.repository import GLib
        while GLib.MainContext.default().iteration(False):
            pass
        self.assertTrue(refresh.has_focus())
        window.stack.set_visible_child_name("updates")
        window.stack.set_visible_child_name("installed")
        self.assertTrue(refresh.has_focus())
        window.stack.set_visible_child_name("updates")
        refresh.set_sensitive(False)
        window.stack.set_visible_child_name("installed")
        self.assertFalse(refresh.has_focus())
        self.assertIsNotNone(window.tabs.get_focus_child())

    def open_sources(self):
        from appdesk.bootstrap import build_sources
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow

        window = MainWindow(self.app, Preferences(), build_sources())
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        return window, window.stack.get_visible_child()

    def test_stalled_snap_does_not_hold_other_sources_or_retry(self):
        from pathlib import Path
        from threading import Event
        from unittest.mock import patch
        from appdesk.infrastructure.providers.debian.dpkg_inventory import DpkgReader
        from appdesk.infrastructure.providers.flatpak import probe
        from appdesk.infrastructure.providers.snap.client import SnapdClient
        from test_flatpak_inventory import installation, deployment

        database = Path(__file__).parent / "fixtures/debian"
        reader = DpkgReader(database.resolve())
        deb = self.enterContext(patch("appdesk.infrastructure.providers.debian.dpkg_inventory.DpkgReader",
                                      return_value=reader))
        self.enterContext(patch("appdesk.infrastructure.providers.debian.probe.probe_dpkg",
                                return_value=True))
        binding = self.enterContext(patch.object(probe, "_binding"))
        api = binding.return_value
        api.Installation.new_user.return_value = installation("user", deployment())
        named = installation("work", deployment())
        api.get_system_installations.return_value = [installation("default", deployment()), named]

        started, release = Event(), Event()
        self.addCleanup(release.set)

        def stalled():
            started.set()
            release.wait(6)
            raise TimeoutError

        snap = self.enterContext(patch.object(SnapdClient, "list_snaps", side_effect=stalled))
        # Keep this provider-isolation fixture independent of host launchers.
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=os.environ["XDG_CONFIG_HOME"],
                                    XDG_DATA_DIRS=os.environ["XDG_CONFIG_HOME"]))
        window, page = self.open_sources()
        debian, snaps, flatpak, launchers = page.sources
        self.wait_until(lambda: started.is_set() and debian.report and flatpak.report, 5000)
        self.assertIsNone(snaps.report)
        self.assertEqual(page.rows.get_n_items(), 8)
        self.assertTrue(flatpak.report.complete)
        self.assertEqual({root.root_id for root in flatpak.baseline},
                         {"user", "system", "named-system:work"})
        self.assertFalse(page.warning.get_visible())
        window.settings.emit("clicked")
        dialog = window.get_visible_dialog()
        group = dialog.get_extra_child()
        snap_row = group.get_row_at_index(2)
        self.assertIn("Reading", snap_row.get_subtitle())
        self.assertIn("named-system:work", group.get_row_at_index(3).get_subtitle())
        release.set()
        self.wait_until(lambda: snaps.report is not None)
        self.assertIn("timed out", snap_row.get_subtitle())
        self.assertTrue(page.retries[1].get_visible())
        self.assertEqual(page.rows.get_n_items(), 8)
        snap.side_effect = None
        snap.return_value = [dict(name="editor_beta", revision="9", status="active")]
        page.search("editor_beta")
        page.retries[1].emit("clicked")
        self.wait_until(lambda: snaps.report is not None)
        self.assertIn("Complete", snap_row.get_subtitle())
        self.assertEqual(page.rows.get_n_items(), 1)
        self.assertFalse(page.warning.get_visible())
        self.assertEqual(deb.call_count, 1)
        self.assertEqual(binding.call_count, 1)
        self.assertEqual(snap.call_count, 2)
        dialog.close()
        page.search("")
        named.list_installed_refs.side_effect = PermissionError
        page.retry(flatpak)
        self.wait_until(lambda: flatpak.report is not None)
        self.assertFalse(flatpak.report.complete)
        self.assertEqual(page.rows.get_n_items(), 9)
        self.assertEqual([k.partition.root_id for k in page.stale], ["named-system:work"])
        named.list_installed_refs.side_effect = None
        named.list_installed_refs.return_value = []
        page.retries[2].emit("clicked")
        self.wait_until(lambda: flatpak.report is not None)
        self.assertTrue(flatpak.report.complete)
        self.assertFalse(page.stale)
        self.assertEqual(page.rows.get_n_items(), 8)
        self.assertEqual(snap.call_count, 2)

    @unittest.skipUnless(os.getenv("APPDESK_NATIVE_TESTS") == "1", "requires native providers")
    def test_native_combined_inventory(self):
        import subprocess
        from appdesk.infrastructure.providers.snap.client import SnapdClient
        from appdesk.infrastructure.providers.flatpak.probe import probe_flatpak

        window, page = self.open_sources()
        self.wait_until(lambda: all(state.report for state in page.sources))
        debian, snaps, flatpak, launchers = page.sources
        for state in (debian, snaps):
            self.assertTrue(state.report.complete, state.report.reason)
            self.assertFalse(state.report.diagnostics)
        rows = self.all_inventory_rows(page)
        raw = subprocess.check_output(["/usr/bin/dpkg-query", "-W",
            r"-f=${Package}\t${Architecture}\t${Status}\n"], text=True, timeout=8)
        expected = {(name, arch) for name, arch, status in
                    (line.split("\t") for line in raw.splitlines())
                    if status.split()[-1] != "not-installed"}
        self.assertEqual({(r.key.native_instance, r.key.architecture) for r in rows
                          if r.key.partition.provider == "dpkg"}, expected)
        self.assertEqual({(r.key.native_instance, r.revision) for r in rows
                          if r.key.partition.provider == "snapd"},
                         {(row["name"], str(row["revision"])) for row in SnapdClient().list_snaps()})
        probe = probe_flatpak("host")
        self.assertEqual(set(flatpak.baseline), {root.partition for root in probe.roots})
        if not probe.roots:
            self.assertFalse(flatpak.report.complete)
            self.assertTrue(page.retries[2].get_visible())
        for root in probe.roots:
            self.assertEqual({r.key.native_instance for r in rows if r.key.partition == root.partition},
                             {ref.format_ref() for ref in root.installation.list_installed_refs(None)})

    def test_host_sources_stay_unavailable_in_confinement(self):
        from unittest.mock import patch
        from appdesk.infrastructure.providers.snap.client import SnapdClient
        from appdesk.infrastructure.providers.flatpak import probe
        with patch.dict(os.environ, FLATPAK_ID="fixture.appdesk"), \
                patch.object(SnapdClient, "list_snaps") as snap, \
                patch.object(probe, "_binding") as flatpak, \
                patch("appdesk.infrastructure.providers.debian.probe.probe_dpkg") as deb:
            window, page = self.open_sources()
            self.wait_until(lambda: all(state.report for state in page.sources))
            for probe_call in (snap, flatpak, deb):
                probe_call.assert_not_called()
            self.assertEqual(page.status.get_title(), "Inventory inaccessible")
            self.assertTrue(all(b.get_visible() for b in page.retries))
            self.assertEqual(page.rows.get_n_items(), 0)

    def test_combined_filters_survive_refresh_retry_and_tab_switch(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        rows = (item("apt", kind="System package"), item("java-lib"), item("java-app", kind="Application"),
                item("libexample"))
        service = Mock(partition=rows[0].key.partition)

        def discover(scope, cancelled, preview):
            if scope.generation == 2:
                return ReadPage(scope.partition, 2, "all", Coverage.INACCESSIBLE, reason="Denied")
            return ReadPage(scope.partition, scope.generation, "all", Coverage.COMPLETE,
                            tuple(replace(row, generation=scope.generation) for row in rows))

        service.discover.side_effect = discover
        window = MainWindow(self.app, Preferences(), service)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        filters = page.filters

        def names():
            return [row.item.name for row in page.rows]

        window.search.set_text("Java")
        window.search.emit("activate")
        filters.sources.choices["apt"].set_active(True)
        filters.scopes.choices["system"].set_active(True)
        self.assertEqual(names(), ["java-app", "java-lib"])
        filters.types.choices["library"].set_active(True)
        filters.sources.choices["deb"].set_active(True)
        self.assertEqual(names(), ["java-lib"])
        filters.scopes.choices["system"].set_active(False)
        self.assertTrue(filters.scopes.all.get_active())
        filters.scopes.choices["user"].set_active(True)
        self.assertEqual(names(), [])
        self.assertEqual(page.status.get_title(), "No matches")
        filters.scopes.all.set_active(True)
        self.assertEqual(names(), ["java-lib"])
        filters.types.choices["application"].set_active(True)
        self.assertEqual(names(), ["java-app", "java-lib"])
        filters.types.choices["application"].set_active(False)
        window.stack.set_visible_child_name("updates")
        window.stack.set_visible_child_name("installed")
        self.assertEqual(names(), ["java-lib"])
        self.assertEqual(service.discover.call_count, 1)
        page.refresh.emit("clicked")
        self.wait_for_inventory(page)
        self.assertEqual(names(), ["java-lib"])
        self.assertIn("Stale", page._status_text(page.rows.get_item(0).item))
        page.retries[0].emit("clicked")
        self.wait_for_inventory(page)
        self.assertFalse(page.stale)
        self.assertEqual(names(), ["java-lib"])
        filters.sources.all.set_active(True)
        self.assertEqual(filters.types.selected, {"library"})
        self.assertEqual(window.search.get_text(), "Java")
        self.assertEqual(service.discover.call_count, 3)

    @unittest.skipUnless(os.getenv("APPDESK_NATIVE_TESTS") == "1", "requires native providers")
    def test_native_filters_by_source_and_scope(self):
        window, page = self.open_sources()
        self.wait_until(lambda: all(state.report for state in page.sources))
        original = self.all_inventory_rows(page)
        filters = page.filters

        def keys():
            return [row.key for row in self.all_inventory_rows(page)]

        filters.sources.choices["flatpak"].set_active(True)
        filters.scopes.choices["user"].set_active(True)
        self.assertEqual(keys(), [r.key for r in original if r.key.partition.provider == "flatpak"
                                  and r.scope == "user"])
        filters.scopes.all.set_active(True)
        filters.sources.all.set_active(True)
        filters.sources.choices["snap"].set_active(True)
        self.assertEqual(keys(), [r.key for r in original if r.key.partition.provider == "snapd"])
        filters.sources.all.set_active(True)
        filters.scopes.choices["system"].set_active(True)
        filters.sources.choices["apt"].set_active(True)
        window.search.set_text("Java")
        window.search.emit("activate")
        debian = [r for r in original if r.key.partition.provider == "dpkg"]
        expected = [r.key for r in debian if any("java" in name.casefold()
                    for name in (r.name, *r.verified_aliases))]
        has_apt = any(r.key.native_instance == "apt" and r.state.value == "installed" for r in debian)
        self.assertEqual(keys(), expected if has_apt else [])
        filters.sources.choices["deb"].set_active(True)
        self.assertEqual(keys(), expected)
        self.assertEqual(len(keys()), len(set(keys())))

    def test_paging_sort_and_clear_preserve_search(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.installed.page import _storage_text
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        rows = tuple(replace(item(f"java-{n:03}"), installed_bytes=n) for n in range(201))
        rows += (item("java-unknown"), item("another"))
        root = rows[0].key.partition
        service = Mock(partition=root)
        service.discover.return_value = ReadPage(root, 1, "all", Coverage.COMPLETE, rows)
        window = MainWindow(self.app, Preferences(), service)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        window.search.set_text("Java")
        window.search.emit("activate")
        self.assertEqual(page.range_label.get_text(), "1–100 of 202")
        self.assertFalse(page.previous.get_sensitive())
        page.next.emit("clicked")
        self.assertEqual(page.rows.get_item(0).item.name, "java-100")
        page.next.emit("clicked")
        self.assertEqual(page.range_label.get_text(), "201–202 of 202")
        self.assertFalse(page.next.get_sensitive())
        page.previous.emit("clicked")
        self.assertEqual(page.range_label.get_text(), "101–200 of 202")
        window.stack.set_visible_child_name("updates")
        window.stack.set_visible_child_name("installed")
        self.assertEqual(page.range_label.get_text(), "101–200 of 202")
        filters = page.filters
        filters.sort.set_selected(2)
        self.assertFalse(page.previous.get_sensitive())
        self.assertEqual(page.rows.get_item(0).item.installed_bytes, 200)
        ordered = self.all_inventory_rows(page)
        self.assertEqual([r.installed_bytes for r in ordered], list(range(200, -1, -1)) + [None])
        self.assertEqual(_storage_text(ordered[-1]), "Unknown")
        self.assertNotEqual(_storage_text(ordered[-2]), "Unknown")
        filters.sources.choices["deb"].set_active(True)
        self.assertFalse(page.previous.get_sensitive())
        filters.types.choices["library"].set_active(True)
        filters.scopes.choices["user"].set_active(True)
        self.assertEqual(page.status.get_title(), "No matches")
        self.assertFalse(page.pager.get_visible())
        filters.clear.emit("clicked")
        self.assertEqual(window.search.get_text(), "Java")
        self.assertEqual(filters.sort.get_selected(), 0)
        for facet in (filters.sources, filters.types, filters.scopes):
            self.assertTrue(facet.all.get_active())
            self.assertFalse(facet.selected)
        self.assertEqual(page.rows.get_item(0).item.name, "java-000")
        self.assertEqual(page.range_label.get_text(), "1–100 of 202")
        self.assertEqual(service.discover.call_count, 1)

    def test_storage_details_and_sorting_use_comparable_sizes(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.application.details import DetailsService
        from appdesk.application.storage import StorageService, join_storage
        from appdesk.domain.accounting import (
            MeasurementMethod, MeasurementQuality, ResourceCategory, ResourceEvidence,
        )
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        first = replace(item("alpha", "flatpak", "user", "Application", "flatpak"),
                        installed_bytes=100)
        second = replace(item("beta", "flatpak", "user", "Application", "flatpak"),
                         installed_bytes=900)
        data = ResourceEvidence(
            "scan-gui", "filesystem:/example/data", ResourceCategory.DATA,
            frozenset({first.key}), 5_000, MeasurementMethod.FILESYSTEM,
            MeasurementQuality.VERIFIED,
        )
        alternative = ResourceEvidence(
            "scan-gui", "filesystem:/example/payload", ResourceCategory.INSTALLED_PAYLOAD,
            frozenset({first.key}), 7_000, MeasurementMethod.FILESYSTEM,
            MeasurementQuality.VERIFIED,
        )
        storage = StorageService()
        storage.publish(join_storage((first, second), (data, alternative),
                                     scan_id="scan-gui"))
        root = first.key.partition
        service = Mock(partition=root)
        service.discover.return_value = ReadPage(
            root, 1, "all", Coverage.COMPLETE, (first, second))
        details = DetailsService(storage=storage)
        window = MainWindow(self.app, Preferences(), service, details, storage=storage)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        page.filters.sort.set_selected(2)
        self.assertEqual(page.rows.get_item(0).item.key, first.key)
        self.assertIn("Comparable attributable",
                      page._display_storage_tooltip(page.rows.get_item(0).item))
        page.table.emit("activate", 0)
        drawer = page.drawer
        self.wait_until(lambda: drawer.fields["Data"].get_subtitle() != "Unknown")
        self.assertIn("verified", drawer.fields["Data"].get_subtitle())
        self.assertIn("separate", drawer.fields["Installed payload"].get_subtitle())
        self.assertIn("estimated", drawer.fields["Attributable total"].get_subtitle())
        self.assertEqual(drawer.fields["Shared dependencies"].get_subtitle(), "None")
        self.assertEqual(drawer.fields["Cache"].get_subtitle(), "Unknown")

    def test_matching_refresh_discovers_new_rows_and_keeps_anchor(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.application.sources import InventorySource
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        apt, other = item("apt"), item("other")
        original = replace(item("tool"), name="Java tool")
        renamed = replace(original, name="Compiler")
        libraries = tuple(item(f"java-{n:03}") for n in range(205))
        root = apt.key.partition
        deb = Mock(partition=root)
        deb.discover.side_effect = [
            ReadPage(root, 1, "all", Coverage.COMPLETE, (apt, other, original)),
            ReadPage(root, 2, "all", Coverage.COMPLETE, (apt, other, renamed, *libraries)),
            ReadPage(root, 3, "all", Coverage.COMPLETE, (apt, other, renamed, *libraries[1:])),
        ]
        snap = Mock(partition=item("app", "snapd").key.partition)
        snap.discover.return_value = ReadPage(snap.partition, 1, "all", Coverage.COMPLETE, ())
        window = MainWindow(self.app, Preferences(), (
            InventorySource.single("Debian", deb), InventorySource.single("Snap", snap)))
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_until(lambda: all(s.report for s in page.sources))
        page.search("java")
        page.filters.sources.choices["apt"].set_active(True)
        self.assertEqual(page.rows.get_item(0).item, original)
        page.refresh.emit("clicked")
        self.wait_until(lambda: page.sources[0].report)
        self.assertEqual(page._page.total, 205)
        page.next.emit("clicked")
        anchor = page.rows.get_item(0).item.key
        page.refresh.emit("clicked")
        self.wait_until(lambda: page.sources[0].report)
        self.assertEqual(page._page.total, 204)
        self.assertEqual(page.rows.get_item(99).item.key, anchor)
        self.wait_until(lambda: page.scroller.get_vadjustment().get_value() > 0)
        self.assertFalse(page.previous.get_sensitive())
        self.assertEqual(snap.discover.call_count, 1)
        page.search("")
        self.assertIn(renamed, [r.item for r in page.rows])
        self.assertIn(other, self.all_inventory_rows(page))

    def test_details_late_copy_and_disappearance(self):
        from dataclasses import replace
        from threading import Event
        from unittest.mock import Mock
        from appdesk.application.details import DetailsService
        from appdesk.domain.software import Metadata
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        first = replace(item("example"), installed_bytes=100)
        second = replace(first, key=replace(first.key, architecture="i386"), installed_bytes=None)
        started, release, cancelled = Event(), Event(), Event()
        self.addCleanup(release.set)

        def reader(copy, stopped):
            if copy == first:
                started.set()
                release.wait(5)
                if stopped():
                    cancelled.set()
                return Metadata(description="Obsolete", protection="Protected")
            return Metadata(description="Second copy", dependencies="libexample (>= 1)")

        root = first.key.partition
        service = Mock(partition=root)
        service.discover.side_effect = [
            ReadPage(root, 1, "all", Coverage.COMPLETE, (first, second)),
            ReadPage(root, 2, "all", Coverage.COMPLETE, (first,)),
        ]
        window = MainWindow(self.app, Preferences(), service, DetailsService({"dpkg": reader}))
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        drawer = page.drawer
        fields = drawer.fields
        page.table.emit("activate", 0)
        self.assertTrue(drawer.split.get_show_sidebar())
        self.assertEqual(fields["Architecture"].get_subtitle(), "amd64")
        self.wait_until(started.is_set)
        page.table.emit("activate", 1)
        self.assertEqual(fields["Architecture"].get_subtitle(), "i386")
        self.wait_until(lambda: fields["Description"].get_subtitle() == "Second copy")
        release.set()
        self.wait_until(lambda: cancelled.is_set() and page.jobs._running == 0)
        self.assertEqual(fields["Description"].get_subtitle(), "Second copy")
        self.assertEqual(fields["Dependencies"].get_subtitle(), "libexample (>= 1)")
        for name in ("Installed payload", "Publisher", "Permissions", "System protection"):
            self.assertEqual(fields[name].get_subtitle(), "Unknown")
        page.refresh.emit("clicked")
        self.wait_for_inventory(page)
        self.assertIn("no longer", drawer.notice.get_text())
        self.assertTrue(drawer.retry.get_visible())
        self.assertEqual(fields["Dependencies"].get_subtitle(), "Unknown")
        drawer.close_button.emit("clicked")
        self.assertFalse(drawer.split.get_show_sidebar())
        self.assertIsNone(drawer.item)

    def test_details_failure_keeps_identity_and_closes_on_tab_change(self):
        from unittest.mock import Mock
        from appdesk.application.details import DetailsService
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        row = item("editor")
        service = Mock(partition=row.key.partition)
        service.discover.return_value = ReadPage(service.partition, 1, "all", Coverage.COMPLETE, (row,))
        details = DetailsService({"dpkg": Mock(side_effect=OSError("private failure"))})
        window = MainWindow(self.app, Preferences(), service, details)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        page.table.emit("activate", 0)
        drawer = page.drawer
        self.wait_until(drawer.retry.get_visible)
        self.assertEqual(drawer.fields["Native ID"].get_subtitle(), "editor")
        self.assertEqual(drawer.fields["System protection"].get_subtitle(), "Unknown")
        self.assertNotIn("private failure", drawer.notice.get_text())
        window.stack.set_visible_child_name("updates")
        self.wait_until(lambda: drawer.item is None)

    def test_flatpak_permissions_drawer_keeps_conflicts_and_unknowns(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.application.details import DetailsService
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.domain.software import Metadata, PermissionEvidence
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        row = item("Editor", "flatpak", "user", "Application", "flatpak")
        row = replace(row, key=replace(row.key, native_instance="app/org.example.Editor/amd64/stable"))
        service = Mock(partition=row.key.partition)
        service.discover.return_value = ReadPage(row.key.partition, 1, "all", Coverage.COMPLETE, (row,))
        evidence = PermissionEvidence("Shared: network", "Shared: ipc", (("User app", "Shared: !network"),))
        reader = Mock(side_effect=[Metadata(permissions=evidence),
                                   Metadata(permissions=replace(evidence, effective=None, overrides=()))])
        window = MainWindow(self.app, Preferences(), service, DetailsService({"flatpak": reader}))
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        page.table.emit("activate", 0)
        fields = page.drawer.fields
        self.wait_until(lambda: not page.drawer.notice.get_visible())
        self.assertIn("requested", fields["Declared access"].get_subtitle())
        self.assertIn("ipc", fields["Effective access"].get_subtitle())
        self.assertIn("User app · Shared: !network", fields["Overrides"].get_subtitle())
        self.assertEqual(fields["Camera"].get_subtitle(), "Unknown")
        page.table.emit("activate", 0)
        self.wait_until(lambda: not page.drawer.notice.get_visible())
        self.assertIn("network", fields["Declared access"].get_subtitle())
        self.assertIn("Unknown", fields["Effective access"].get_subtitle())
        self.assertNotIn("!network", fields["Overrides"].get_subtitle())

    def test_quick_actions_capture_copy_across_reorder_and_removal(self):
        from dataclasses import replace
        from unittest.mock import Mock, patch
        from gi.repository import Gdk, Gtk
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        first = item("editor")
        second = replace(first, key=replace(first.key, architecture="i386"), verified=False)
        other = item("viewer")
        root = first.key.partition
        service = Mock(partition=root)
        service.discover.side_effect = [
            ReadPage(root, 1, "all", Coverage.COMPLETE, (first, second, other)),
            ReadPage(root, 2, "all", Coverage.COMPLETE, (first, other)),
        ]
        window = MainWindow(self.app, Preferences(), service)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)

        def button():
            return next((b for b, key in page._buttons.items()
                         if key == first.key and b.get_width() > 0), None)

        def choose_details(menu):
            self.wait_until(lambda: menu.get_width() > 0)
            if isinstance(window.get_focus(), Gtk.ScrolledWindow):
                menu.child_focus(Gtk.DirectionType.DOWN)
            self.assertTrue(window.get_focus().is_ancestor(menu), repr(window.get_focus()))
            self.assertTrue(window.get_focus().activate(), repr(window.get_focus()))

        for route in ("ellipsis", "keyboard", "right-click", "menu-key"):
            with self.subTest(route=route):
                self.wait_until(button)
                target = button()
                if route == "ellipsis":
                    target.emit("clicked")
                elif route == "right-click":
                    ok, bounds = target.compute_bounds(page.table)
                    self.assertTrue(ok)
                    page.context_click.emit("pressed", 1, 40, bounds.get_y() + bounds.get_height() / 2)
                else:
                    if route == "keyboard":
                        position = next(i for i, row in enumerate(page.rows) if row.item.key == first.key)
                        page.table.scroll_to(position, None, Gtk.ListScrollFlags.FOCUS, None)
                        self.wait_until(lambda: page._row_button(window.get_focus()) == target)
                        key, modifiers = Gdk.KEY_F10, Gdk.ModifierType.SHIFT_MASK
                    else:
                        target.grab_focus()
                        key, modifiers = Gdk.KEY_Menu, Gdk.ModifierType(0)
                    self.assertTrue(page.menu_keys.emit("key-pressed", key, 0, modifiers))
                menu = page.menu
                self.assertIsNotNone(menu)
                model = menu.get_menu_model()
                title = model.get_item_attribute_value(0, "label", None).get_string()
                self.assertIn("editor · deb · system · amd64", title)
                section = model.get_item_link(0, "section")
                self.assertEqual(section.get_n_items(), 1)
                self.assertEqual(section.get_item_attribute_value(0, "label", None).get_string(), "Details")
                before = page.rows.get_item(0).item.key
                page.filters.sort.set_selected(1 - page.filters.sort.get_selected())
                self.assertNotEqual(page.rows.get_item(0).item.key, before)
                choose_details(menu)
                self.wait_until(lambda: page.drawer.item is not None, 1500)
                self.assertEqual(page.drawer.item.key, first.key)
                page.drawer.close_button.emit("clicked")

        self.wait_until(lambda: any(b.get_width() and k == second.key for b, k in page._buttons.items()))
        next(b for b, k in page._buttons.items() if k == second.key).emit("clicked")
        menu = page.menu
        page.refresh.emit("clicked")
        self.wait_for_inventory(page)
        with patch.object(page.notifications, "add_toast") as toast:
            choose_details(menu)
            self.wait_until(lambda: toast.called, 1500)
            toast.assert_called_once()
        self.assertIsNone(page.drawer.item)

    def test_desktop_alias_search_and_candidate_details(self):
        from pathlib import Path
        from unittest.mock import Mock, patch
        from appdesk.application.sources import InventorySource
        from appdesk.bootstrap import build_sources
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.infrastructure.providers.local import desktop_entries
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        base = Path(os.environ["XDG_CONFIG_HOME"])
        directory = base / "system/applications"
        directory.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(base / "user"),
                                    XDG_DATA_DIRS=str(directory.parent)))
        self.enterContext(patch.object(desktop_entries, "SYSTEM", directory))
        self.enterContext(patch.object(desktop_entries, "_system_file", return_value=True))
        for name in ("Paint", "Draw", "Sketch"):
            (directory / f"{name}.desktop").write_text(
                f"[Desktop Entry]\nName={name}\nType=Application\nExec=graphics\n")
        owners = {str(directory / f"{name}.desktop"): ("dpkg", "graphics", None)
                  for name in ("Paint", "Draw")}
        self.enterContext(patch("appdesk.infrastructure.providers.debian.dpkg_inventory."
                                "DpkgReader.desktop_owners", return_value=owners))
        package = item("graphics")
        root = package.key.partition
        service = Mock(partition=root)
        service.discover.return_value = ReadPage(root, 1, "all", Coverage.COMPLETE, (package,))
        sources = (InventorySource.single("Debian", service), build_sources()[-1])
        window = MainWindow(self.app, Preferences(), sources)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_until(lambda: all(s.report for s in page.sources))
        self.assertEqual(page._page.total, 2)
        for name in ("paint", "Draw.desktop"):
            page.search(name)
            self.assertEqual([row.item.key for row in page.rows], [package.key])
        page.table.emit("activate", 0)
        self.assertIn("Paint", page.drawer.fields["Launcher aliases"].get_subtitle())
        page.drawer.close_button.emit("clicked")
        page.search("")
        page.filters.sources.choices["desktop"].set_active(True)
        self.assertEqual([row.item.name for row in page.rows], ["Sketch"])
        page.table.emit("activate", 0)
        self.assertIn("No files can be removed", page.drawer.notice.get_text())
        self.assertFalse(page.drawer.item.is_installed)
        page.drawer.close_button.emit("clicked")
        (directory / "Paint.desktop").unlink()
        page.filters.clear.emit("clicked")
        page.search("paint")
        page.refresh.emit("clicked")
        self.wait_until(lambda: all(s.report for s in page.sources))
        self.assertEqual(page._page.total, 0)
        page.search("draw")
        self.assertEqual([row.item.key for row in page.rows], [package.key])

    def test_open_selected_copy_and_retry(self):
        from appdesk.application.details import QuickAction
        from dataclasses import replace
        from unittest.mock import Mock, patch
        from appdesk.application.maintenance import MaintenanceService
        from appdesk.application.ports.desktop import LaunchResult, LaunchRoute, LaunchStatus
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        first = replace(item("editor", kind="Application"), verified_aliases=("editor.desktop",))
        second = replace(first, key=replace(first.key, architecture="i386"), verified=False)
        root = first.key.partition
        service = Mock(partition=root)
        service.discover.return_value = ReadPage(root, 1, "all", Coverage.COMPLETE, (first, second))
        route = LaunchRoute(first.key, 1, 1000, (1, 2, 3), (4, 5, 6))
        launcher = Mock()
        launcher.resolve.return_value = route
        launcher.launch.side_effect = [
            LaunchResult(first.key, status, status.value)
            for status in (LaunchStatus.REJECTED, LaunchStatus.ACCEPTED, LaunchStatus.BLOCKED)
        ]
        maintenance = MaintenanceService(launcher)
        window = MainWindow(self.app, Preferences(), service, maintenance=maintenance)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_for_inventory(page)
        self.wait_until(lambda: page.opener.route == route)
        for index in range(2):
            page.table.emit("activate", index)
            key = page.drawer.item.key
            self.assertEqual(page.drawer.open_button.get_visible(), key == first.key)
            page._popup(key, 50, 50)
            section = page.menu.get_menu_model().get_item_link(0, "section")
            self.assertEqual(section.get_n_items(), 2 if key == first.key else 1)
            page.menu.popdown()

        with patch.object(page.notifications, "add_toast") as toast:
            page._popup(first.key, 50, 50)
            self.assertTrue(page.menu.activate_action("row.open", None))
            self.wait_until(lambda: toast.called)
            failure = toast.call_args.args[0]
            self.assertEqual(failure.get_button_label(), "Retry")
            failure.emit("button-clicked")
            self.wait_until(lambda: toast.call_count == 2)
            self.assertEqual(toast.call_args.args[0].get_title(), "accepted")
            page._dispatch(first.key, QuickAction.DETAILS)
            page.drawer.open_button.emit("clicked")
            page.drawer.open_button.emit("clicked")
            self.wait_until(lambda: toast.call_count == 3)
            self.assertFalse(page.drawer.open_button.get_visible())
            failure.emit("button-clicked")
            self.assertEqual(launcher.launch.call_count, 3)
            for call in launcher.launch.call_args_list:
                self.assertEqual(call.args, (first, route))

    def test_duplicate_comparison_menu_view_and_back(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.application.sources import InventorySource
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        system = replace(
            item("Editor", kind="Application"), app_key="org.example.Editor",
            version="1.0", installed_bytes=2048,
        )
        user = replace(
            item("Editor", "flatpak", "user", "Application", "flatpak"),
            app_key="org.example.Editor", version="2.0", installed_bytes=None,
        )
        snap = replace(
            item("Editor", "snapd", "system", "Application", "snap"),
            app_key="org.example.Editor", version=None, installed_bytes=4096,
        )
        fork_system = replace(
            item("Fork Editor", kind="Application"), app_key="org.example.ForkA",
        )
        fork_user = replace(
            item("fork editor", "flatpak", "user", "Application", "flatpak"),
            app_key="org.example.ForkB",
        )
        groups = (
            ("Debian", system, fork_system),
            ("Snap", snap),
            ("Flatpak", user, fork_user),
        )
        sources = []
        for label, *rows in groups:
            root = rows[0].key.partition
            service = Mock(partition=root)
            service.discover.return_value = ReadPage(
                root, 1, "all", Coverage.COMPLETE, tuple(rows))
            sources.append(InventorySource.single(label, service))
        window = MainWindow(self.app, Preferences(), tuple(sources))
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_until(lambda: all(state.report for state in page.sources))
        window.search.set_text("Editor")
        window.search.emit("activate")
        page.filters.scopes.choices["system"].set_active(True)
        self.assertEqual(page.status.get_visible(), False)

        model = window.menu.get_menu_model()
        entries = {}
        for index in range(model.get_n_items()):
            label = model.get_item_attribute_value(index, "label", None).get_string()
            action = model.get_item_attribute_value(index, "action", None).get_string()
            entries[label] = action
        self.assertEqual(entries["Duplicate applications"], "win.duplicates")
        self.assertNotIn("Duplicate applications (unavailable)", entries)

        target = page.filters.clear
        target.grab_focus()
        self.wait_until(lambda: window.get_focus() == target)
        window.stack.set_visible_child_name("updates")
        self.wait_until(lambda: window.stack.get_visible_child_name() == "updates")
        self.assertTrue(window.activate_action("win.duplicates", None))
        self.assertEqual(window.stack.get_visible_child_name(), "installed")
        self.assertEqual(page.view_stack.get_visible_child_name(), "duplicates")

        view = page.duplicates
        self.assertEqual(len(view.group_cards), 1)
        self.assertEqual(len(view.possible_cards), 1)
        group = view.group_cards[0]
        self.assertEqual(group.get_title(), "Editor")
        description = group.get_description()
        self.assertIn("Confirmed match · 3 installations", description)
        self.assertIn("org.example.Editor", description)
        self.assertIn("matching stable upstream identity", description)
        rows = {row.key: row for row in group.copy_rows}
        self.assertEqual(set(rows), {system.key, user.key, snap.key})
        self.assertTrue(rows[user.key].out_of_filter)
        self.assertIn("Outside current filters", rows[user.key].get_title())
        self.assertIn("Version: 2.0", rows[user.key].get_subtitle())
        self.assertIn("Root: user", rows[user.key].get_subtitle())
        self.assertIn("Source: flatpak", rows[user.key].get_subtitle())
        self.assertIn("Storage: Unknown", rows[user.key].get_subtitle())
        self.assertIn("Running: Unknown", rows[user.key].get_subtitle())
        self.assertIn("Root: system", rows[system.key].get_subtitle())
        self.assertIn("Version: 1.0", rows[system.key].get_subtitle())
        self.assertIn("Version: Unknown", rows[snap.key].get_subtitle())
        self.assertNotIn("Outside current filters", rows[system.key].get_title())
        possible = view.possible_cards[0]
        self.assertIn("Possible match · not confirmed", possible.get_description())
        self.assertIn("different stable upstream identities", possible.get_description())
        possible_rows = {row.key: row for row in possible.copy_rows}
        self.assertEqual(set(possible_rows), {fork_system.key, fork_user.key})
        self.assertIn("Subject 1", possible_rows[fork_system.key].get_title())
        self.assertIn("Subject 2", possible_rows[fork_user.key].get_title())
        self.assertTrue(possible_rows[fork_user.key].out_of_filter)
        self.assertIn("Outside current filters", possible_rows[fork_user.key].get_title())
        self.assertIn("Removal actions are disabled", view.removal_disabled.get_text())

        ancestors = []
        pending = [view]
        from gi.repository import Gtk
        while pending:
            widget = pending.pop()
            if isinstance(widget, Gtk.Button):
                ancestors.append(widget)
            child = widget.get_first_child()
            while child is not None:
                pending.append(child)
                child = child.get_next_sibling()
        self.assertFalse(any("remove" in (button.get_label() or "").casefold()
                             or "uninstall" in (button.get_label() or "").casefold()
                             for button in ancestors))

        self.wait_until(lambda: window.get_focus() == view.back)
        view.back.emit("clicked")
        self.assertEqual(page.view_stack.get_visible_child_name(), "inventory")
        self.assertEqual(window.search.get_text(), "Editor")
        self.assertEqual(page.filters.scopes.selected, {"system"})
        self.wait_until(lambda: window.get_focus() == target)
        self.assertEqual(page.filters.sort.get_selected(), 0)

    def test_storage_analysis_menu_breakdown_partial_and_details(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.application.details import DetailsService
        from appdesk.application.sources import InventorySource
        from appdesk.application.storage import StorageService, StorageJoin, join_storage
        from appdesk.domain.accounting import (
            MeasurementMethod, MeasurementQuality, ResourceCategory, ResourceEvidence,
        )
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        mib = 1024 * 1024
        alpha = replace(item("alpha", "flatpak", "user", "Application", "flatpak"),
                        installed_bytes=120 * mib)
        beta = replace(item("beta", "dpkg", "system", "System package", "deb"),
                       installed_bytes=90 * mib)
        shared = ResourceEvidence(
            "scan-gui-40", "runtime:shared", ResourceCategory.SHARED_DEPENDENCY,
            frozenset({alpha.key, beta.key}), 50 * mib,
            MeasurementMethod.FILESYSTEM, MeasurementQuality.VERIFIED,
        )
        storage = StorageService()
        joined = join_storage((alpha, beta), (shared,), scan_id="scan-gui-40")
        storage.publish(joined)
        sources = []
        for label, row in (("Flatpak", alpha), ("Debian", beta)):
            root = row.key.partition
            service = Mock(partition=root)
            service.discover.return_value = ReadPage(
                root, 1, "all", Coverage.COMPLETE, (row,))
            sources.append(InventorySource.single(label, service))
        details = DetailsService(storage=storage)
        window = MainWindow(self.app, Preferences(), tuple(sources), details, storage=storage)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_until(lambda: all(state.report for state in page.sources))

        model = window.menu.get_menu_model()
        entries = {}
        for index in range(model.get_n_items()):
            label = model.get_item_attribute_value(index, "label", None).get_string()
            action = model.get_item_attribute_value(index, "action", None).get_string()
            entries[label] = action
        self.assertEqual(entries["Storage analysis"], "win.storage")
        self.assertNotIn("Storage analysis (unavailable)", entries)

        target = page.filters.clear
        target.grab_focus()
        self.wait_until(lambda: window.get_focus() == target)
        window.stack.set_visible_child_name("updates")
        self.wait_until(lambda: window.stack.get_visible_child_name() == "updates")
        self.assertTrue(window.activate_action("win.storage", None))
        self.assertEqual(window.stack.get_visible_child_name(), "installed")
        self.assertEqual(page.view_stack.get_visible_child_name(), "storage")
        view = page.storage_view
        self.wait_until(lambda: view.report is not None and view.report.has_scan)
        report = view.report
        self.assertEqual(report.exclusive_bytes, 210 * mib)
        self.assertEqual(report.shared_bytes, 50 * mib)
        self.assertEqual(view.consumer_keys, (alpha.key, beta.key))
        self.assertEqual(
            sum(group.total_bytes for group in view.source_section.groups),
            report.total_bytes)
        self.assertEqual(
            sum(group.total_bytes for group in view.type_section.groups),
            report.total_bytes)
        self.assertIn("Shared (cross-source)",
                      [group.label for group in view.source_section.groups])
        self.assertIn("Shared (cross-type)",
                      [group.label for group in view.type_section.groups])
        self.assertEqual(view.partial.get_visible(), False)
        self.assertIn("estimated", view.summary_cards["recoverable"].value.get_text())

        # Filtering recomputes only the matching components while preserving shared evidence.
        page.filters.sources.choices["flatpak"].set_active(True)
        self.assertEqual(view.report.component_count, 1)
        self.assertEqual(view.report.exclusive_bytes, 120 * mib)
        self.assertEqual(view.report.shared_bytes, 50 * mib)
        self.assertEqual(view.consumer_keys, (alpha.key,))
        page.filters.clear.emit("clicked")

        # An interrupted scan is visibly partial and refuses exact savings.
        interrupted = StorageJoin(
            "scan-gui-40", joined.resources, joined.alternatives,
            Coverage.INCOMPLETE, ("Traversal interrupted.",))
        storage.publish(interrupted)
        page._update_storage(page.filters.criteria(page.query), [])
        self.assertTrue(view.partial.get_visible())
        self.assertTrue(view.report.partial)
        self.assertIn("Partial report", view.coverage.get_text())
        self.assertIn("cannot establish exact savings", view.coverage.get_text())
        self.assertEqual(view.summary_cards["recoverable"].value.get_text(), "Unknown")
        self.assertIsNone(view.report.recoverable_cache_bytes)

        # Selecting a largest-consumer row opens the shared details drawer.
        view.consumer_table.emit("activate", 0)
        self.wait_until(lambda: page.drawer.split.get_show_sidebar())
        self.assertEqual(page.drawer.item.key, alpha.key)
        page.drawer.split.set_show_sidebar(False)

        view.back.emit("clicked")
        self.assertEqual(page.view_stack.get_visible_child_name(), "inventory")
        self.wait_until(lambda: window.get_focus() == target)

    def test_duplicate_group_combined_footprint_and_separate_savings(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from appdesk.application.sources import InventorySource
        from appdesk.application.storage import StorageService, join_storage
        from appdesk.domain.accounting import (
            MeasurementMethod, MeasurementQuality, ResourceCategory, ResourceEvidence,
        )
        from appdesk.domain.evidence import Coverage, ReadPage
        from appdesk.infrastructure.persistence.preferences import Preferences
        from appdesk.presentation.main_window import MainWindow
        from test_inventory_filters import item

        mib = 1024 * 1024
        system = replace(item("Editor", kind="Application"),
                         app_key="org.example.Editor", installed_bytes=120 * mib)
        user = replace(item("Editor", "flatpak", "user", "Application", "flatpak"),
                       app_key="org.example.Editor", installed_bytes=90 * mib)
        shared = ResourceEvidence(
            "scan-gui-41", "profile:org.example.Editor", ResourceCategory.DATA,
            frozenset({system.key, user.key}), 50 * mib,
            MeasurementMethod.FILESYSTEM, MeasurementQuality.VERIFIED,
        )
        storage = StorageService()
        storage.publish(join_storage((system, user), (shared,), scan_id="scan-gui-41"))
        sources = []
        for label, row in (("Debian", system), ("Flatpak", user)):
            root = row.key.partition
            service = Mock(partition=root)
            service.discover.return_value = ReadPage(
                root, 1, "all", Coverage.COMPLETE, (row,))
            sources.append(InventorySource.single(label, service))
        window = MainWindow(self.app, Preferences(), tuple(sources), storage=storage)
        self.addCleanup(window.destroy)
        window.present()
        window.stack.set_visible_child_name("installed")
        page = window.stack.get_visible_child()
        self.wait_until(lambda: all(state.report for state in page.sources))
        self.assertTrue(window.activate_action("win.duplicates", None))
        view = page.duplicates
        self.wait_until(lambda: len(view.group_cards) == 1)
        card = view.group_cards[0]
        description = card.get_description()
        self.assertIn("Combined footprint (resource union)", description)
        self.assertIn("shared references", description)
        self.assertIn("counted once", description)
        self.assertIn("Expected savings are separate", description)
        self.assertIn("no copy is preselected", description)
        self.assertEqual(card.footprint.combined_bytes, 260 * mib)
        self.assertEqual(card.footprint.exclusive_bytes, 210 * mib)
        self.assertEqual(card.footprint.shared_bytes, 50 * mib)
        rows = {row.key: row for row in card.copy_rows}
        self.assertEqual(rows[system.key].expected_savings_bytes, 120 * mib)
        self.assertEqual(rows[user.key].expected_savings_bytes, 90 * mib)
        for row in rows.values():
            self.assertIn("Expected savings if removed:", row.get_subtitle())
            self.assertIn("shared references", row.get_subtitle())
