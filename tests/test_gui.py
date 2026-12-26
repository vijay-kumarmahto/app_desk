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

        self.window = MainWindow(self.app)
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
            page = window.stack.get_visible_child().get_child()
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
