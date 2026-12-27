"""Multi-select controls for Installed inventory criteria."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from appdesk.application.inventory import InventoryCriteria, SortOrder


class Facet(Gtk.MenuButton):
    def __init__(self, title, options, changed):
        super().__init__(label=title, hexpand=True)
        self.title = title
        self.changed = changed
        self.set_tooltip_text(title)
        self._updating = False
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      margin_start=12, margin_end=12, margin_top=10, margin_bottom=10)
        self.all = Gtk.CheckButton(label=title, active=True)
        self.all.connect("toggled", self._toggle)
        box.append(self.all)
        box.append(Gtk.Separator())
        self.choices = {}
        for key, label in options:
            check = Gtk.CheckButton(label=label)
            check.connect("toggled", self._toggle)
            self.choices[key] = check
            box.append(check)
        self.set_popover(Gtk.Popover(child=box))

    @property
    def selected(self):
        return frozenset(key for key, check in self.choices.items() if check.get_active())

    def _toggle(self, button):
        if self._updating:
            return
        self._updating = True
        if button == self.all:
            for check in self.choices.values():
                check.set_active(False)
        labels = [check.get_label() for check in self.choices.values() if check.get_active()]
        self.all.set_active(not labels)
        self._updating = False
        if len(labels) > 1:
            self.set_label(f"{self.title.removeprefix('All ')} ({len(labels)})")
        else:
            self.set_label(labels[0] if labels else self.title)
        self.set_tooltip_text(", ".join(labels) or self.title)
        self.changed()


SORT_OPTIONS = (
    (SortOrder.NAME_ASC, "Name A–Z"),
    (SortOrder.NAME_DESC, "Name Z–A"),
    (SortOrder.LARGEST, "Storage largest"),
    (SortOrder.SMALLEST, "Storage smallest"),
    (SortOrder.SOURCE_ASC, "Source A–Z"),
    (SortOrder.SOURCE_DESC, "Source Z–A"),
)


class InventoryFilters(Gtk.Box):
    def __init__(self, changed):
        super().__init__(spacing=8, homogeneous=True)
        self._changed = changed
        self._clearing = False
        self.sources = Facet("All Sources", (
            ("apt", "APT"), ("snap", "Snap"), ("flatpak", "Flatpak"), ("deb", "DEB"), ("desktop", "Launchers"),
        ), self._notify_changed)
        self.sources.choices["apt"].set_tooltip_text("Packages in an APT-managed database")
        self.sources.choices["deb"].set_tooltip_text("Packages with DEB format evidence")
        self.types = Facet("All Types", (
            ("application", "Applications"), ("system package", "System packages"),
            ("library", "Libraries"), ("dependency", "Dependencies"),
            ("runtime", "Runtimes"), ("service", "Services"),
            ("launcher", "Launchers"), ("driver", "Drivers"), ("development tool", "Development tools"),
        ), self._notify_changed)
        self.scopes = Facet("All Scopes", (("user", "User"), ("system", "System")), self._notify_changed)
        for facet in (self.sources, self.types, self.scopes):
            self.append(facet)

        self.sort = Gtk.DropDown.new_from_strings([label for _, label in SORT_OPTIONS])
        self.sort.set_tooltip_text("Sort by")
        self.sort.connect("notify::selected", self._notify_changed)
        self.append(self.sort)
        self.clear = Gtk.Button(label="Clear Filters")
        self.clear.connect("clicked", self._clear)
        self.append(self.clear)

    def _notify_changed(self, *_):
        if not self._clearing:
            self._changed()

    def _clear(self, *_):
        self._clearing = True
        for facet in (self.sources, self.types, self.scopes):
            facet.all.set_active(True)
        self.sort.set_selected(0)
        self._clearing = False
        self._changed()

    def criteria(self, text):
        order, _ = SORT_OPTIONS[self.sort.get_selected()]
        return InventoryCriteria(text, self.sources.selected, self.types.selected,
                                 self.scopes.selected, order)
