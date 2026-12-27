"""Installed inventory, including partial coverage and unavailable roots."""

from dataclasses import dataclass, field

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from appdesk.application.details import QuickAction, actions_for
from appdesk.application.duplicates import DuplicateService
from appdesk.application.inventory import InventoryCriteria, InventoryService, InventoryView, link_launchers, source_label
from appdesk.application.sources import InventorySource, InventoryPage
from appdesk.application.storage import StorageReport, analyze
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import Partition
from ..jobs import ReadJobs
from .details import DetailsDrawer
from .duplicates import DuplicatesView
from .launch import OpenController
from .storage import StorageView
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


def _storage_text(item, sizes=None):
    size = (sizes[item.key] if sizes is not None and item.key in sizes
            else item.installed_bytes)
    if size is None:
        return "Unknown"
    return f"≈ {GLib.format_size(size)}"


def _storage_tooltip(item, sizes=None):
    if sizes is not None and item.key in sizes:
        size = sizes[item.key]
        if size is None:
            return "No comparable attributable storage available"
        return f"Comparable attributable storage · {size:,} bytes"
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

    def __init__(self, service: InventoryService | tuple[InventorySource, ...] | None, jobs: ReadJobs,
                 details=None, maintenance=None, duplicates=None, storage=None):
        super().__init__()
        self.service = service
        self.jobs = jobs
        self.storage = storage
        self._storage_sizes = None
        self.duplicate_service = (duplicates if isinstance(duplicates, DuplicateService)
                                  else DuplicateService(duplicates))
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
            _column("Storage", self._display_storage_text,
                    tooltip=self._display_storage_tooltip),
            _column("Status", self._status_text),
        ):
            self.table.append_column(column)
        self._buttons = {}
        self.menu = None
        self.table.append_column(self._action_column())
        self.context_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        self.context_click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.context_click.connect("pressed", self._right_click)
        self.table.add_controller(self.context_click)
        self.menu_keys = Gtk.EventControllerKey()
        self.menu_keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.menu_keys.connect("key-pressed", self._menu_key)
        self.table.add_controller(self.menu_keys)
        self.scroller = Gtk.ScrolledWindow(child=self.table, vexpand=True)
        self.pager = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        self.previous = Gtk.Button(label="Previous")
        self.next = Gtk.Button(label="Next")
        self.range_label = Gtk.Label()
        self.previous.connect("clicked", self._previous_page)
        self.next.connect("clicked", self._next_page)
        for widget in (self.previous, self.range_label, self.next):
            self.pager.append(widget)
        self.inventory_view = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.status.set_vexpand(True)
        for widget in (toolbar, self.warning, self.status, self.scroller, self.pager):
            self.inventory_view.append(widget)
        self.duplicates = DuplicatesView(
            on_back=self.back_to_inventory,
            on_refresh=self._refresh,
            on_details=lambda key: self._dispatch(key, QuickAction.DETAILS),
        )
        self.duplicates_view = self.duplicates
        self.storage_view = StorageView(
            on_back=self.back_to_inventory,
            on_refresh=self._refresh,
            on_details=lambda key: self._dispatch(key, QuickAction.DETAILS),
        )
        self.view_stack = Gtk.Stack(vexpand=True)
        self.view_stack.add_named(self.inventory_view, "inventory")
        self.view_stack.add_named(self.duplicates, "duplicates")
        self.view_stack.add_named(self.storage_view, "storage")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18,
                      margin_start=36, margin_end=36, margin_bottom=24)
        box.append(self.filters)
        box.append(self.view_stack)
        self.drawer = DetailsDrawer(box, jobs, details, self._refresh)
        self.notifications = Adw.ToastOverlay(child=self.drawer.split)
        self.set_child(self.notifications)
        self.opener = OpenController(maintenance, jobs, self.notifications, self.drawer, self._dispatch)
        self.connect("unrealize", lambda *_: self.opener.sync((), set()))
        self.table.set_single_click_activate(True)
        self.table.connect("activate", self._activate_row)
        self._last_inventory_focus = None
        self._return_focus = None
        self._focus_handler = 0
        self.connect("map", self._first_load)
        self.connect("map", self._watch_focus)
        self.connect("unmap", self._unwatch_focus)
        self.connect("unrealize", lambda *_: jobs.detach("installed"))
        self._render()

    def _watch_focus(self, *_):
        root = self.get_root()
        if root is not None and not self._focus_handler:
            self._focus_handler = root.connect("notify::focus-widget", self._focus_changed)

    def _unwatch_focus(self, *_):
        if self._focus_handler:
            root = self.get_root()
            if root is not None:
                root.disconnect(self._focus_handler)
            self._focus_handler = 0

    def _inventory_focus(self, focus):
        return focus is not None and (focus.is_ancestor(self.inventory_view)
                                      or focus.is_ancestor(self.filters))

    def _focus_changed(self, root, *_):
        focus = root.get_focus()
        if self._inventory_focus(focus):
            self._last_inventory_focus = focus
            if (self.view_stack.get_visible_child_name() in ("duplicates", "storage")
                    and focus.is_ancestor(self.filters)):
                self._return_focus = focus

    def show_duplicates(self, *_):
        if self.view_stack.get_visible_child_name() == "duplicates":
            return
        root = self.get_root()
        focus = root.get_focus() if root is not None else None
        if self._inventory_focus(focus):
            self._last_inventory_focus = focus
        self._return_focus = self._last_inventory_focus
        self.drawer.split.set_show_sidebar(False)
        self.view_stack.set_visible_child_name("duplicates")
        self.duplicates.back.grab_focus()

    def show_storage(self, *_):
        if self.view_stack.get_visible_child_name() == "storage":
            return
        root = self.get_root()
        focus = root.get_focus() if root is not None else None
        if self._inventory_focus(focus):
            self._last_inventory_focus = focus
        self._return_focus = self._last_inventory_focus
        self.drawer.split.set_show_sidebar(False)
        self.view_stack.set_visible_child_name("storage")
        self._update_storage(self.filters.criteria(self.query),
                             self._storage_notices(),
                             pending=self._inventory_pending())
        self.storage_view.back.grab_focus()

    def back_to_inventory(self, *_):
        if self.view_stack.get_visible_child_name() not in ("duplicates", "storage"):
            return None
        self.view_stack.set_visible_child_name("inventory")
        target, self._return_focus = self._return_focus, None
        root = self.get_root()
        if target is not None and (root is None or target.get_root() != root
                                   or not target.is_visible() or not target.is_sensitive()):
            target = None
        if target is not None and target.grab_focus():
            return target
        if self.filters.get_visible() and self.filters.child_focus(Gtk.DirectionType.TAB_FORWARD):
            return root.get_focus() if root is not None else None
        if self.refresh.get_visible() and self.refresh.grab_focus():
            return self.refresh
        return None

    def _activate_row(self, table, position):
        row = self.rows.get_item(position)
        if row is not None:
            self._dispatch(row.item.key, QuickAction.DETAILS)

    def _dispatch(self, key, action, route=None):
        if action not in actions_for(key, self._snapshot, self.opener.route):
            message = ("Open is no longer available. Refresh to check again."
                       if action is QuickAction.OPEN else "Installation no longer available")
            self.notifications.add_toast(Adw.Toast(title=message))
            return
        if action is QuickAction.DETAILS:
            self.drawer.open(self._snapshot[key], key in self.stale)
            self.opener.update_button()
        elif action is QuickAction.OPEN:
            self.opener.submit(key, route)

    def _action_column(self):
        factory = Gtk.SignalListItemFactory()

        def setup(_, cell):
            button = Gtk.Button(icon_name="view-more-symbolic", valign=Gtk.Align.CENTER)
            button.add_css_class("flat")
            button.connect("clicked", self._ellipsis)
            cell.set_activatable(False)
            cell.set_child(button)

        def bind(_, cell):
            button = cell.get_child()
            item = cell.get_item().item
            self._buttons[button] = item.key
            label = f"Actions for {item.name} · {source_label(item)} · {_scope_text(item)} · {item.key.architecture}"
            button.set_tooltip_text(label)
            button.update_property([Gtk.AccessibleProperty.LABEL], [label])

        factory.connect("setup", setup)
        factory.connect("bind", bind)
        factory.connect("unbind", lambda _, cell: self._buttons.pop(cell.get_child(), None))
        return Gtk.ColumnViewColumn(title="Actions", factory=factory)

    def _row_button(self, widget):
        # The ColumnView row contains both the focused cell and its bound button.
        while widget is not None and widget != self.table:
            if widget.get_css_name() == "row":
                return next((b for b in self._buttons if b.is_ancestor(widget)), None)
            widget = widget.get_parent()
        return None

    def _right_click(self, gesture, count, x, y):
        button = self._row_button(self.table.pick(x, y, Gtk.PickFlags.DEFAULT))
        if button is not None and count == 1:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self._popup(self._buttons[button], x, y)

    def _menu_key(self, controller, key, code, modifiers):
        if key != Gdk.KEY_Menu and not (key == Gdk.KEY_F10 and modifiers & Gdk.ModifierType.SHIFT_MASK):
            return False
        button = self._row_button(self.get_root().get_focus())
        if button is None:
            return False
        self._ellipsis(button)
        return True

    def _ellipsis(self, button):
        ok, bounds = button.compute_bounds(self.table)
        if ok and button in self._buttons:
            self._popup(self._buttons[button], bounds.get_x(), bounds.get_y() + bounds.get_height())

    def _popup(self, key, x, y):
        actions = actions_for(key, self._snapshot, self.opener.route)
        if not actions:
            return
        if self.menu:
            self.menu.popdown()
        item = self._snapshot[key]
        title = f"{item.name} · {source_label(item)} · {_scope_text(item)} · {key.architecture}"
        model = Gio.Menu()
        section = Gio.Menu()
        group = Gio.SimpleActionGroup()
        for action in actions:
            name = action.name.lower()
            handler = Gio.SimpleAction.new(name, None)
            handler.connect("activate", self._choose, key, action, self.opener.route)
            group.add_action(handler)
            section.append(action.value, f"row.{name}")
        model.append_section(title, section)
        # Parent to the stable table so recycling a cell cannot retarget the menu.
        menu = Gtk.PopoverMenu.new_from_model(model)
        menu.insert_action_group("row", group)
        menu.set_parent(self.table)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        menu.set_pointing_to(rect)
        menu.connect("closed", self._closed)
        self.menu = menu
        menu.popup()

    def _closed(self, menu):
        if self.menu == menu:
            self.menu = None
        # GTK closes a menu before invoking its action. Keep the action
        # group attached until the current event has finished.
        GLib.idle_add(menu.unparent)

    def _choose(self, handler, parameter, key, action, route):
        if self.menu:
            self.menu.popdown()
        self._dispatch(key, action, route)

    def _display_storage_text(self, item):
        return _storage_text(item, self._storage_sizes)

    def _display_storage_tooltip(self, item):
        return _storage_tooltip(item, self._storage_sizes)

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

        items = link_launchers(items, self.stale)
        self._snapshot = {item.key: item for item in items}
        self.drawer.reconcile(items, self.stale)
        self.opener.sync(items, self.stale)
        criteria = self.filters.criteria(self.query)
        had_rows = bool(items)
        self._view_generation += 1
        sizes = (self.storage.comparable_sizes
                 if self.storage is not None else None)
        self._storage_sizes = sizes
        view = InventoryView(items, criteria, self._view_generation,
                             comparable_sizes=sizes)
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
        self._update_duplicates(criteria, notices, pending=pending)
        if self.view_stack.get_visible_child_name() == "storage":
            self._update_storage(criteria, notices, pending=pending)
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

    def _update_duplicates(self, criteria, notices, *, pending=False):
        report = self.duplicate_service.compare(self._snapshot.values(), criteria,
                                                storage=self.storage)
        self.duplicates.render(
            report,
            notice="\n".join(notices),
            pending=pending,
            unavailable=not self.sources,
        )

    def _storage_notices(self):
        notices = []
        for state in self.sources:
            report = state.report
            if report is not None and not report.complete:
                notices.append(f"{state.source.label}: {report.reason}")
            if report:
                notices.extend(f"{state.source.label}: {text}" for text in report.diagnostics)
        if self.stale:
            notices.append("Stale rows are from the last complete scan.")
        return notices

    def _inventory_pending(self):
        return any(state.generation and state.report is None for state in self.sources)

    def _update_storage(self, criteria, notices, *, pending=False):
        if self.storage is not None and callable(getattr(self.storage, "analyze", None)):
            report = self.storage.analyze(self._snapshot.values(), criteria)
        else:
            report = analyze(self._snapshot.values(), criteria, None)
        if not isinstance(report, StorageReport):
            report = analyze(self._snapshot.values(), criteria, None)
        self.storage_view.render(
            report,
            notice="\n".join(notices),
            pending=pending,
            unavailable=not self.sources,
        )
