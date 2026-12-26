"""The provider-free AppDesk shell."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk


PAGES = (
    ("Explore", "view-grid-symbolic", "No software catalog is connected."),
    ("Installed", "computer-symbolic", "No provider can read installed software yet."),
    ("Updates", "software-update-available-symbolic", "No provider can check for updates yet."),
)


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="AppDesk",
                         default_width=1100, default_height=700)
        self.stack = Gtk.Stack()
        for title, icon, reason in PAGES:
            page = Adw.StatusPage(title=f"{title} unavailable", icon_name=icon,
                                  description=reason)
            self.stack.add_titled(page, title.lower(), title)

        menu = Gio.Menu()
        for label in ("Install from file or URL", "Storage analysis", "Duplicate applications"):
            menu.append(f"{label} (unavailable)", "win.unavailable")
        menu.append("Close window", "window.close")
        self.menu = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                   tooltip_text="Main menu")
        self.search = Gtk.SearchEntry(placeholder_text="Search unavailable", hexpand=True,
                                      sensitive=False, tooltip_text="No searchable data yet")
        left = Gtk.Box(spacing=10, margin_end=12, hexpand=True)
        left.append(self.menu)
        left.append(self.search)

        self.tabs = Gtk.StackSwitcher(stack=self.stack)
        self.settings = Gtk.Button(icon_name="emblem-system-symbolic",
                                   tooltip_text="Settings", margin_start=12)
        self.settings.connect("clicked", self._show_settings)
        header = Gtk.CenterBox(margin_start=24, margin_end=24, margin_top=10,
                               margin_bottom=10)
        header.set_start_widget(left)
        header.set_center_widget(self.tabs)
        right = Gtk.Box(spacing=10)
        right.append(self.settings)
        right.append(Gtk.WindowControls(side=Gtk.PackType.END))
        header.set_end_widget(right)

        view = Adw.ToolbarView()
        view.add_top_bar(Gtk.WindowHandle(child=header))
        view.set_content(self.stack)
        self.set_content(view)

    def _show_settings(self, button):
        dialog = Adw.AlertDialog(heading="Settings",
                                 body="Preferences are unavailable in this build.")
        dialog.add_response("close", "Close")
        dialog.present(self)


def run() -> int:
    app = Adw.Application()

    def activate(application):
        window = application.get_active_window() or MainWindow(application)
        window.present()

    app.connect("activate", activate)
    return app.run([])
