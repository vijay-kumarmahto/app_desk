"""Installed inventory, including partial coverage and unavailable roots."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango

from appdesk.application.inventory import InventoryService
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage
from ..jobs import ReadJobs


class _Row(GObject.Object):
    def __init__(self, item):
        super().__init__()
        self.item = item


def _column(title, text, expand=False):
    factory = Gtk.SignalListItemFactory()

    def setup(_, cell):
        cell.set_child(Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END))

    def bind(_, cell):
        value = text(cell.get_item().item)
        cell.get_child().set_text(value)
        cell.get_child().set_tooltip_text(value)

    factory.connect("setup", setup)
    factory.connect("bind", bind)
    return Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand, resizable=True)


class InstalledPage(Adw.Bin):
    def __init__(self, service: InventoryService | None, jobs: ReadJobs):
        super().__init__()
        self.service = service
        self.jobs = jobs
        self.generation = 0
        self.query = ""
        self.result = None
        self.status = Adw.StatusPage(icon_name="computer-symbolic")
        self.refresh = Gtk.Button(label="Refresh", halign=Gtk.Align.END)
        self.refresh.connect("clicked", self._refresh)
        self.refresh.set_visible(service is not None)
        self.warning = Gtk.Label(wrap=True, xalign=0)
        self.warning.add_css_class("warning")
        self.rows = Gio.ListStore.new(_Row)
        self.table = Gtk.ColumnView(model=Gtk.NoSelection(model=self.rows))
        for column in (
            _column("Application", lambda i: f"{i.name} · {i.software_type}", True),
            _column("Version", lambda i: i.version or "Unknown"),
            _column("Source", lambda i: i.input_format or i.key.partition.provider),
            _column("Scope", lambda i: i.scope),
            _column("Architecture", lambda i: i.key.architecture),
            _column("Storage", lambda i: "Unknown"),
            _column("Status", lambda i: i.state.value.title() + ("" if i.verified else " · Unverified")),
        ):
            self.table.append_column(column)
        self.scroller = Gtk.ScrolledWindow(child=self.table, vexpand=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18,
                      margin_start=36, margin_end=36, margin_bottom=24)
        self.status.set_vexpand(True)
        for widget in (self.refresh, self.warning, self.status, self.scroller):
            box.append(widget)
        self.set_child(box)
        self.connect("map", self._first_load)
        self.connect("unrealize", lambda *_: jobs.detach("installed"))
        self._render()

    def _first_load(self, *_):
        if self.generation == 0:
            self._refresh()

    def _refresh(self, *_):
        service = self.service
        if service is None:
            return
        self.generation += 1
        scope = InventoryScope(service.partition, self.generation)
        self.result = None
        self._render()
        self.jobs.submit("installed", scope, lambda req: service.discover(req.scope, req.cancelled),
                         self._receive, timeout_ms=10000)

    def _receive(self, request, page):
        self.result = page
        self._render()

    def search(self, query):
        self.query = query.strip().casefold()
        self._render()

    def _render(self):
        page = self.result
        items = [] if page is None else [
            item for item in page.records
            if self.query in item.name.casefold() or self.query in item.key.native_instance.casefold()
        ]
        items.sort(key=lambda i: (i.name.casefold(), i.key))
        self.rows.splice(0, self.rows.get_n_items(), [_Row(i) for i in items])
        self.scroller.set_visible(bool(items))
        self.status.set_visible(not items)
        self.warning.set_visible(False)
        if self.service is None:
            title, reason = "Installed unavailable", "No inventory reader is configured."
        elif page is None:
            title, reason = (("Reading inventory…", "Waiting for the software provider.")
                             if self.generation else ("Inventory not loaded", "Select Refresh to start."))
        elif page.coverage is Coverage.INACCESSIBLE:
            title, reason = "Inventory inaccessible", page.reason
        elif not page.complete:
            title, reason = "Inventory incomplete", page.reason
            self.warning.set_text(f"{title} — {reason}")
            self.warning.set_visible(bool(items))
        elif page.records:
            title, reason = "No matches", "Try another search."
        else:
            title, reason = "No installations found", "The selected source returned no records."
        self.status.set_title(title)
        self.status.set_description(GLib.markup_escape_text(reason))
