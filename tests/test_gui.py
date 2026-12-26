import os
import unittest


@unittest.skipUnless(os.getenv("APPDESK_GUI_TESTS") == "1", "requires a GTK display")
class ShellTest(unittest.TestCase):
    def test_navigation_without_providers(self):
        from appdesk.presentation.main_window import Adw, Gtk, MainWindow
        from gi.repository import GLib

        app = Adw.Application()
        self.assertTrue(app.register())
        window = MainWindow(app)
        self.addCleanup(window.destroy)
        window.present()
        self.assertFalse(window.search.get_sensitive())
        self.assertIsNotNone(window.menu.get_popover())
        self.assertTrue(window.menu.grab_focus())
        self.assertTrue(window.child_focus(Gtk.DirectionType.TAB_FORWARD))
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
            page = window.stack.get_visible_child()
            self.assertEqual(page.get_title(), f"{name.title()} unavailable")
            self.assertTrue(page.get_description().startswith("No "))
        window.settings.emit("clicked")
        self.assertEqual(window.get_visible_dialog().get_heading(), "Settings")
