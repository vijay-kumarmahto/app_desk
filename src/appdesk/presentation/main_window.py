"""AppDesk shell with an optional inventory service."""

from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk
from .installed.page import InstalledPage
from .jobs import ReadJobs
from .settings import ThemeButton
from .shared.activity import Activity


PAGES = (
    ("Explore", "view-grid-symbolic", "No software catalog is connected."),
    ("Installed", "computer-symbolic", ""),
    ("Updates", "software-update-available-symbolic", "No provider can check for updates yet."),
)


@dataclass
class TabState:
    query: str = ""
    focus: Gtk.Widget | None = None


class ModulePage(Adw.Bin):
    def __init__(self, title, icon, reason):
        super().__init__()
        self.set_child(Adw.StatusPage(title=f"{title} unavailable", icon_name=icon,
                                      description=reason))
        self.reason = reason

    def search(self, query):
        message = "Search is unavailable. " if query else ""
        self.get_child().set_description(message + self.reason)


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, application, preferences, inventory=None, details=None, maintenance=None,
                 duplicates=None, storage=None, activity_read=None, activity_retry=None):
        super().__init__(application=application, title="AppDesk",
                         default_width=1100, default_height=700)
        self.stack = Gtk.Stack()
        self.states = {}
        self._pending = None
        for title, icon, reason in PAGES:
            self.states[title.lower()] = TabState()
            page = (InstalledPage(inventory, ReadJobs(), details, maintenance, duplicates,
                                  storage=storage)
                    if title == "Installed" else ModulePage(title, icon, reason))
            self.stack.add_titled(page, title.lower(), title)

        menu = Gio.Menu()
        menu.append("Install from file or URL (unavailable)", "win.unavailable")
        menu.append("Storage analysis", "win.storage")
        menu.append("Duplicate applications", "win.duplicates")
        menu.append("Activity", "win.activity")
        menu.append("Close window", "window.close")
        actions = Gio.SimpleActionGroup()
        self.duplicates_action = Gio.SimpleAction.new("duplicates", None)
        self.duplicates_action.connect("activate", self._show_duplicates)
        actions.add_action(self.duplicates_action)
        self.storage_action = Gio.SimpleAction.new("storage", None)
        self.storage_action.connect("activate", self._show_storage)
        actions.add_action(self.storage_action)
        self.activity_action = Gio.SimpleAction.new("activity", None)
        actions.add_action(self.activity_action)
        self.insert_action_group("win", actions)
        self.menu = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                   tooltip_text="Main menu")
        self.search = Gtk.SearchEntry(placeholder_text="Search Explore", hexpand=True)
        left = Gtk.Box(spacing=10, margin_end=12, hexpand=True)
        left.append(self.menu)
        left.append(self.search)

        self.tabs = Gtk.StackSwitcher(stack=self.stack)
        self.settings = Gtk.Button(icon_name="emblem-system-symbolic",
                                   tooltip_text="Settings", margin_start=12)
        self.theme = ThemeButton(preferences)
        self.settings.connect("clicked", self.theme.show_settings, self.stack.get_child_by_name("installed"))
        header = Gtk.CenterBox(margin_start=24, margin_end=24, margin_top=10,
                               margin_bottom=10)
        header.set_start_widget(left)
        header.set_center_widget(self.tabs)
        right = Gtk.Box(spacing=10)
        right.append(self.theme)
        right.append(self.settings)
        right.append(Gtk.WindowControls(side=Gtk.PackType.END))
        header.set_end_widget(right)

        view = Adw.ToolbarView()
        view.add_top_bar(Gtk.WindowHandle(child=header))
        view.set_content(self.stack)
        overlay = Adw.ToastOverlay(child=view)
        self.set_content(overlay)
        self.activity = Activity(self, overlay, activity_read or tuple, activity_retry)
        self.activity_action.connect("activate", self.activity.show)
        if activity_read:
            self.activity.refresh(notify=True)

        self._active = self.stack.get_visible_child_name()
        self._changed_id = self.search.connect("changed", self._edited)
        self.search.connect("activate", self._dispatch)
        self.stack.connect("notify::visible-child", self._switch)
        self.connect("notify::focus-widget", self._remember_focus)
        self.connect("unmap", lambda *_: self._cancel_pending())

    def _remember_focus(self, *_):
        focus = self.get_focus()
        if focus is None:
            return
        state = self.states[self._active]
        if focus.is_ancestor(self.stack.get_child_by_name(self._active)):
            state.focus = focus
            return
        # Moving through the switcher should preserve the control we left.
        for key in ("search", "theme", "settings", "menu"):
            widget = getattr(self, key)
            if focus == widget or focus.is_ancestor(widget):
                state.focus = widget
                break

    def _switch(self, *_):
        self._cancel_pending()
        previous = self._active
        self._active = self.stack.get_visible_child_name()
        state = self.states[self._active]
        if self._active == "installed" and previous != "installed":
            restored = self.stack.get_child_by_name("installed").back_to_inventory()
            if restored is not None:
                state.focus = restored
        with self.search.handler_block(self._changed_id):
            self.search.set_placeholder_text(f"Search {self._active.title()}")
            self.search.set_text(state.query)
        target = state.focus
        if not (target and target.get_root() == self and target.is_visible()
                and target.is_sensitive() and target.grab_focus()):
            if not self.tabs.get_focus_child():
                self.tabs.child_focus(Gtk.DirectionType.TAB_FORWARD)
        self._dispatch()

    def _show_duplicates(self, *_):
        if self.stack.get_visible_child_name() != "installed":
            self.stack.set_visible_child_name("installed")
        self.stack.get_child_by_name("installed").show_duplicates()

    def _show_storage(self, *_):
        if self.stack.get_visible_child_name() != "installed":
            self.stack.set_visible_child_name("installed")
        self.stack.get_child_by_name("installed").show_storage()

    def _cancel_pending(self):
        if self._pending is not None:
            GLib.source_remove(self._pending)
            self._pending = None

    def _edited(self, entry):
        self._cancel_pending()
        query = entry.get_text()
        self.states[self._active].query = query
        if query:
            self._pending = GLib.timeout_add(200, self._after_typing)
        else:
            self._dispatch()

    def _after_typing(self):
        self._pending = None
        self._dispatch()
        return GLib.SOURCE_REMOVE

    def _dispatch(self, *_):
        self._cancel_pending()
        self.stack.get_visible_child().search(self.states[self._active].query)



def run(preferences, inventory, details=None, maintenance=None, duplicates=None,
        storage=None, activity_read=None, activity_retry=None) -> int:
    app = Adw.Application()

    def activate(application):
        window = application.get_active_window() or MainWindow(
            application, preferences, inventory, details, maintenance, duplicates,
            storage=storage, activity_read=activity_read, activity_retry=activity_retry)
        window.present()

    app.connect("activate", activate)
    return app.run([])
