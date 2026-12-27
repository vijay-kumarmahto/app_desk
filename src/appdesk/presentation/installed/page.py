"""Installed inventory, including partial coverage and unavailable roots."""

from dataclasses import dataclass, field

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango

from appdesk.application.inventory import InventoryCriteria, InventoryService, InventoryView, source_label
from appdesk.application.sources import InventorySource, InventoryPage
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import Partition
from ..jobs import ReadJobs
from .details import DetailsDrawer
from ..shared.filters import InventoryFilters


class _Row(GObject.Object):
    def __init__(self, item):
        super().__init__()
        self.item = item


def _column(title, text, expand=False, tooltip=None):
    factory = Gtk.SignalListItemFactory()

    def setup(_, cell):
        cell.set_child(Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END))

    def bind(_, cell):
        item = cell.get_item().item
        value = text(item)
        cell.get_child().set_text(value)
        cell.get_child().set_tooltip_text(tooltip(item) if tooltip else value)

    factory.connect("setup", setup)
    factory.connect("bind", bind)
    return Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand, resizable=True)


def _storage_text(item):
    size = item.installed_bytes
    if size is None:
        return "Unknown"
    return f"≈ {GLib.format_size(size)}"


def _storage_tooltip(item):
    if item.installed_bytes is None:
        return "No installed size available"
    return f"Estimated installed payload · {item.installed_bytes:,} bytes"


def _scope_text(item):
    root = item.key.partition.root_id
    if root.startswith("named-system:"):
        return f"system · {root.removeprefix('named-system:')}"
    return item.scope


def _visible_rows(baseline, page):
    visible = {item.key: item for item in baseline}
    stale = set(visible) if page is None or not page.complete else set()
    if page is not None and not page.complete:
        for item in page.records:
            if item.verified:
                visible[item.key] = item
                stale.discard(item.key)
    return visible.values(), stale


@dataclass
class SourceState:
    source: InventorySource
    generation: int = 0
    report: ReadPage[InventoryPage] | None = None
    baseline: dict[Partition, tuple] = field(default_factory=dict)

    @property
    def inaccessible(self):
        if self.report is None:
            return False
        if not self.report.records:
            return self.report.coverage is Coverage.INACCESSIBLE
        return all(page.coverage is Coverage.INACCESSIBLE for page in self.report.records)

    @property
    def summary(self):
        if not self.generation:
            return "Not checked"
        if self.report is None:
            return "Reading…"
        if not self.report.complete:
            return self.report.reason
        count = sum(len(page.records) for page in self.report.records)
        return f"Complete · {count} records"

    def rows(self):
        pages = {p.partition: p for p in self.report.records} if self.report else {}
        items, stale = [], set()
        for root in self.baseline.keys() | pages.keys():
            visible, old = _visible_rows(self.baseline.get(root, ()), pages.get(root))
            items.extend(visible)
            stale.update(old)
        return items, stale


class InstalledPage(Adw.Bin):
    __gsignals__ = {"sources-changed": (GObject.SignalFlags.RUN_LAST, None, ())}

    def __init__(self, service: InventoryService | tuple[InventorySource, ...] | None, jobs: ReadJobs, details=None):
        super().__init__()
        self.service = service
        self.jobs = jobs
        sources = service or ()
        if service is not None and not isinstance(service, tuple):
            sources = (InventorySource.single(service.partition.provider, service),)
        self.sources = [SourceState(source) for source in sources]
        self.generation = 0
        self.stale = set()
        self.query = ""
        self._view_generation = 0
        self._cursors = [None]
        self.filters = InventoryFilters(self._render)
        self.filters.set_visible(bool(self.sources))
        self.status = Adw.StatusPage(icon_name="computer-symbolic")
        self.refresh = Gtk.Button(label="Refresh", halign=Gtk.Align.END)
        self.refresh.connect("clicked", self._refresh)
        self.refresh.set_visible(bool(self.sources))
        toolbar = Gtk.Box(spacing=8)
        self.progress = Gtk.Label(xalign=0, hexpand=True, wrap=True)
        toolbar.append(self.progress)
        self.retries = []
        for state in self.sources:
            retry = Gtk.Button(label=f"Retry {state.source.label}")
            retry.connect("clicked", lambda _, target=state: self.retry(target))
            self.retries.append(retry)
            toolbar.append(retry)
        toolbar.append(self.refresh)
        self.warning = Gtk.Label(wrap=True, xalign=0)
        self.warning.add_css_class("warning")
        self.rows = Gio.ListStore.new(_Row)
        self.table = Gtk.ColumnView(model=Gtk.NoSelection(model=self.rows))
        for column in (
            _column("Application", lambda i: f"{i.name} · {i.software_type}", True),
            _column("Version", lambda i: i.version or "Unknown"),
            _column("Source", source_label),
            _column("Scope", _scope_text),
            _column("Architecture", lambda i: i.key.architecture),
            _column("Storage", _storage_text, tooltip=_storage_tooltip),
            _column("Status", self._status_text),
        ):
            self.table.append_column(column)
        self.scroller = Gtk.ScrolledWindow(child=self.table, vexpand=True)
        self.pager = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        self.previous = Gtk.Button(label="Previous")
        self.next = Gtk.Button(label="Next")
        self.range_label = Gtk.Label()
        self.previous.connect("clicked", self._previous_page)
        self.next.connect("clicked", self._next_page)
        for widget in (self.previous, self.range_label, self.next):
            self.pager.append(widget)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18,
                      margin_start=36, margin_end=36, margin_bottom=24)
        self.status.set_vexpand(True)
        for widget in (self.filters, toolbar, self.warning, self.status, self.scroller, self.pager):
            box.append(widget)
        self.drawer = DetailsDrawer(box, jobs, details, self._refresh)
        self.set_child(self.drawer.split)
        self.table.set_single_click_activate(True)
        self.table.connect("activate", self._activate_row)
        self.connect("map", self._first_load)
        self.connect("unrealize", lambda *_: jobs.detach("installed"))
        self._render()

    def _activate_row(self, table, position):
        row = self.rows.get_item(position)
        if row is not None:
            self.drawer.open(row.item, row.item.key in self.stale)

    def _status_text(self, item):
        status = item.state.value.title()
        if not item.verified:
            status += " · Unverified"
        if item.key in self.stale:
            status += " · Stale"
        return status

    @property
    def result(self):
        """Single-partition consumers receive their original inventory page."""
        if len(self.sources) == 1:
            report = self.sources[0].report
            if report is not None:
                return report.records[0] if report.records else report
        return None

    def _first_load(self, *_):
        if self.generation == 0:
            self._refresh()

    def _refresh(self, *_):
        criteria = self.filters.criteria(self.query) if self.generation else InventoryCriteria()
        self.generation += 1
        for state in self.sources:
            if criteria.includes_partition(state.source.partition):
                self._start(state, criteria)
        self._changed()

    def retry(self, state):
        self._start(state)
        self._changed()

    def _start(self, state, criteria=InventoryCriteria()):
        # A first or interrupted load still needs a baseline for every root.
        previous = state.report.records if state.report and state.report.complete else ()
        if not previous:
            criteria = InventoryCriteria()
        state.generation += 1
        state.report = None
        scope = InventoryScope(state.source.partition, state.generation)

        def read(req):
            def preview(root, records):
                GLib.idle_add(self._preview, state, req, root, records)

            return state.source.scan(req.scope, req.cancelled, req.cancellable,
                                     preview if scope.generation == 1 else None, criteria, previous)

        def receive(req, report):
            state.report = report
            if report.complete:
                state.baseline.clear()
            for page in report.records:
                if page.complete:
                    state.baseline[page.partition] = page.records
            self._changed()

        self.jobs.submit("installed", scope, read, receive, timeout_ms=10000)

    def _preview(self, state, request, root, records):
        if (not request.cancelled() and request.scope.generation == state.generation
                and state.report is None and records):
            state.baseline[root] = records
            self._render()
        return GLib.SOURCE_REMOVE

    def _changed(self):
        self._render()
        self.emit("sources-changed")

    def search(self, query):
        if self.query != query:
            self.query = query
            self._render()

    def _previous_page(self, *_):
        if len(self._cursors) > 1:
            self._cursors.pop()
            self._show_page()

    def _next_page(self, *_):
        if self._page.next_cursor is not None:
            self._cursors.append(self._page.next_cursor)
            self._show_page()

    def _show_page(self, offset=0):
        self._page = page = self._view.query(self._cursors[-1])
        self.rows.splice(0, self.rows.get_n_items(), [_Row(i) for i in page.records])
        adjustment = self.scroller.get_vadjustment()
        adjustment.set_value(0)
        if offset:
            info = Gtk.ScrollInfo.new()
            info.set_enable_vertical(True)
            adjustment.set_value(offset * adjustment.get_upper() / len(page.records))
            self.table.scroll_to(offset, None, Gtk.ListScrollFlags.NONE, info)
        self.previous.set_sensitive(page.start > 0)
        self.next.set_sensitive(page.next_cursor is not None)
        self.pager.set_visible(page.start > 0 or page.next_cursor is not None)
        self.range_label.set_text(
            f"{page.start + 1}–{page.start + len(page.records)} of {page.total}" if page.total else "")

    def _render(self):
        items, notices, progress = [], [], []
        self.stale = set()
        pending = failed = False
        for state, retry in zip(self.sources, self.retries):
            visible, stale = state.rows()
            items.extend(visible)
            self.stale.update(stale)
            label = state.source.label
            report = state.report
            issue = report is not None and not report.complete
            retry.set_visible(issue)
            if issue:
                failed = True
                notices.append(f"{label}: {report.reason}")
            elif report is None and state.generation:
                pending = True
            if report:
                notices.extend(f"{label}: {text}" for text in report.diagnostics)
            summary = state.summary
            if issue:
                summary = "Unavailable" if state.inaccessible else "Incomplete"
            progress.append(f"{label} · {summary}")

        self.drawer.reconcile(items, self.stale)
        criteria = self.filters.criteria(self.query)
        had_rows = bool(items)
        self._view_generation += 1
        view = InventoryView(items, criteria, self._view_generation)
        self._cursors, offset = [None], 0
        if self.rows.get_n_items():
            adjustment = self.scroller.get_vadjustment()
            count = self.rows.get_n_items()
            # ColumnView uses single-line rows of equal height.
            top = int(adjustment.get_value() * count / max(1, adjustment.get_upper()))
            if self._page.start or top:
                position = self._page.start + min(count - 1, top)
                self._cursors, offset = view.restore(self._view, position)
        self._view = view
        self._show_page(offset)
        if self.stale:
            notices.append("Stale rows are from the last complete scan.")
        self.progress.set_text("     ".join(progress))
        self.warning.set_text("\n".join(notices))
        self.warning.set_visible(bool(notices))
        self.scroller.set_visible(bool(self._page.total))
        self.status.set_visible(not self._page.total)
        if not self.sources:
            title, reason = "Installed unavailable", "No inventory reader is configured."
        elif pending:
            title, reason = "Reading inventory…", "Waiting for software providers."
        elif not self.generation:
            title, reason = "Inventory not loaded", "Select Refresh to start."
        elif had_rows:
            title = "No matches"
            reason = "Try another search or change the filters."
            if failed:
                reason += " Some sources are incomplete."
        elif failed:
            denied = all(state.inaccessible for state in self.sources)
            title = "Inventory inaccessible" if denied else "Inventory incomplete"
            reason = "Retry the affected source."
        else:
            title, reason = "No installations found", "The selected sources returned no records."
        self.status.set_title(title)
        self.status.set_description(reason)
