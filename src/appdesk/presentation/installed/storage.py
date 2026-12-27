"""On-demand, read-only storage analysis subview for Installed."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango

from appdesk.application.inventory import source_label
from appdesk.application.storage import (
    StorageConsumer,
    StorageGroup,
    StorageReport,
)
from appdesk.domain.accounting import MeasurementQuality, ResourceCategory

BAR_COLORS = {
    ResourceCategory.INSTALLED_PAYLOAD: (0x60 / 255, 0x75 / 255, 0xD6 / 255),
    ResourceCategory.DATA: (0x56 / 255, 0xB3 / 255, 0x9E / 255),
    ResourceCategory.CACHE: (0xE3 / 255, 0xAD / 255, 0x5B / 255),
    ResourceCategory.CONFIGURATION: (0xA2 / 255, 0x8B / 255, 0xC8 / 255),
    ResourceCategory.SHARED_DEPENDENCY: (0x8C / 255, 0x8C / 255, 0x8C / 255),
}

CATEGORY_LABELS = {
    ResourceCategory.INSTALLED_PAYLOAD: "Software / runtime",
    ResourceCategory.DATA: "Application data",
    ResourceCategory.CACHE: "Cache",
    ResourceCategory.CONFIGURATION: "Configuration",
    ResourceCategory.SHARED_DEPENDENCY: "Shared dependency",
}


def _bytes_text(total: int, verified: int, estimated: int) -> str:
    if estimated:
        if verified:
            return (f"≈ {GLib.format_size(total)} (estimated; includes "
                    f"{GLib.format_size(verified)} verified)")
        return f"≈ {GLib.format_size(total)} (estimated)"
    return f"{GLib.format_size(total)} (verified)"


def _known_text(total: int, *, estimated: bool = True) -> str:
    if estimated:
        return f"≈ {GLib.format_size(total)} (estimated)"
    return f"{GLib.format_size(total)} (verified)"


def _scope_text(item) -> str:
    root = item.key.partition.root_id
    if root.startswith("named-system:"):
        return f"system · {root.removeprefix('named-system:')}"
    return item.scope


def _recoverable_text(report: StorageReport) -> tuple[str, str]:
    if report.recoverable_cache_bytes is None:
        return "Unknown", report.recoverable_cache_reason
    amount = f"≈ {GLib.format_size(report.recoverable_cache_bytes)}"
    if report.recoverable_cache_is_estimate:
        amount += " (estimated)"
    return amount, report.recoverable_cache_reason


def _as_of_text(report: StorageReport) -> str:
    if report.measured_at is None:
        return "measurement time unknown"
    return report.measured_at.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def _coverage_text(report: StorageReport) -> str:
    if not report.has_scan:
        return "Storage has not been measured yet."
    base = f"Scan {report.scan_id} · as of {_as_of_text(report)}"
    if report.complete:
        return f"Complete · {base}"
    return (f"Partial report · {base} · coverage {report.coverage.value}. "
            "Interrupted or incomplete coverage cannot establish exact savings.")


class SummaryCard(Gtk.Box):
    """One compact summary value, visible only on the storage subview."""

    def __init__(self, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                         hexpand=True, css_classes=["card"])
        self.set_margin_top(8)
        self.set_margin_bottom(8)
        self.set_margin_start(12)
        self.set_margin_end(12)
        self.heading = Gtk.Label(label=title, xalign=0, css_classes=["dim-label"])
        self.value = Gtk.Label(xalign=0, wrap=True)
        self.value.add_css_class("title-3")
        self.detail = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        for widget in (self.heading, self.value, self.detail):
            self.append(widget)

    def set_content(self, value: str, detail: str = ""):
        self.value.set_text(value)
        self.detail.set_text(detail)
        self.detail.set_visible(bool(detail))
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [f"{self.heading.get_text()}: {value}. {detail}".strip()])


class BreakdownBar(Gtk.Label):
    """Accessible segmented bar for the four reported storage categories."""

    def __init__(self):
        super().__init__(xalign=0, use_markup=True, width_chars=44, max_width_chars=44)
        self.add_css_class("title-3")
        self.segments: tuple[tuple[ResourceCategory, int], ...] = ()
        self.set_tooltip_text("Storage categories: software/runtime, data, cache, configuration")

    @staticmethod
    def _hex(category: ResourceCategory) -> str:
        red, green, blue = (round(value * 255) for value in BAR_COLORS[category])
        return f"#{red:02X}{green:02X}{blue:02X}"

    def set_values(self, values):
        self.segments = tuple(
            (category, value)
            for category, value in values.items()
            if value > 0
        )
        description = ", ".join(
            f"{CATEGORY_LABELS[category]}: {GLib.format_size(value)}"
            for category, value in self.segments
        ) or "No attributable storage recorded"
        total = sum(value for _, value in self.segments)
        if total <= 0:
            self.set_markup("<span foreground=\"#CCCCCC\">" + "▬" * 40 + "</span>")
        else:
            blocks = [max(1, round(40 * value / total)) for _, value in self.segments]
            # Keep the visual bar at 40 columns after minimum rounding.
            while sum(blocks) > 40 and max(blocks) > 1:
                blocks[blocks.index(max(blocks))] -= 1
            while sum(blocks) < 40:
                blocks[-1] += 1
            self.set_markup("".join(
                f"<span foreground=\"{self._hex(category)}\">" + "▬" * amount + "</span>"
                for (category, _), amount in zip(self.segments, blocks)
            ))
        self.update_property([Gtk.AccessibleProperty.LABEL], [description])


class GroupBarRow(Gtk.Box):
    """Labeled horizontal bar for one source or type group."""

    def __init__(self, group: StorageGroup, maximum: int):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.group = group
        header = Gtk.Box(spacing=12)
        self.label = Gtk.Label(label=group.label, xalign=0, hexpand=True)
        self.value = Gtk.Label(xalign=1)
        self.value.set_text(_bytes_text(
            group.total_bytes, group.verified_bytes, group.estimated_bytes))
        header.append(self.label)
        header.append(self.value)
        self.append(header)
        self.bar = Gtk.ProgressBar()
        self.bar.set_fraction(group.total_bytes / maximum if maximum else 0)
        if group.estimated_bytes:
            self.bar.add_css_class("storage-estimated")
        self.append(self.bar)
        detail_parts = []
        if group.shared:
            detail_parts.append("shared resources counted once")
        if group.exclusive_bytes:
            detail_parts.append(f"exclusive {GLib.format_size(group.exclusive_bytes)}")
        if group.shared_bytes:
            detail_parts.append(f"shared references {GLib.format_size(group.shared_bytes)}")
        if group.unmeasured_resources:
            detail_parts.append(f"{group.unmeasured_resources} unmeasured")
        self.detail = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        self.detail.set_text(" · ".join(detail_parts))
        self.detail.set_visible(bool(detail_parts))
        self.append(self.detail)
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            [f"{group.label}: {self.value.get_text()}. "
             f"{self.detail.get_text()}".strip()],
        )


class GroupSection(Gtk.Box):
    """Breakdown section for either installation source or software type."""

    def __init__(self, title):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
        self.heading = Gtk.Label(label=title, xalign=0)
        self.heading.add_css_class("title-4")
        self.append(self.heading)
        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.append(self.rows_box)
        self.rows: list[GroupBarRow] = []
        self.groups: tuple[StorageGroup, ...] = ()
        self.empty = Gtk.Label(label="No matching storage groups.",
                               xalign=0, css_classes=["dim-label"])
        self.append(self.empty)

    def clear(self):
        child = self.rows_box.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self.rows_box.remove(child)
            child = following
        self.rows = []
        self.groups = ()

    def render(self, groups: tuple[StorageGroup, ...]):
        self.clear()
        self.groups = groups
        maximum = max((group.total_bytes for group in groups), default=0)
        for group in groups:
            row = GroupBarRow(group, maximum)
            self.rows.append(row)
            self.rows_box.append(row)
        self.empty.set_visible(not groups)


class _ConsumerRow(GObject.Object):
    def __init__(self, consumer: StorageConsumer):
        super().__init__()
        self.consumer = consumer


def _plain_column(title, text, expand=False, tooltip=None):
    factory = Gtk.SignalListItemFactory()

    def setup(_, cell):
        label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        cell.set_child(label)

    def bind(_, cell):
        consumer = cell.get_item().consumer
        value = text(consumer)
        label = cell.get_child()
        label.set_text(value)
        label.set_tooltip_text(tooltip(consumer) if tooltip else value)

    factory.connect("setup", setup)
    factory.connect("bind", bind)
    return Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand,
                                resizable=True)


def _consumer_storage_text(consumer: StorageConsumer) -> str:
    if consumer.attributable_bytes is not None:
        text = _known_text(consumer.attributable_bytes)
    elif consumer.storage is not None:
        text = "Unmeasured"
    else:
        text = "Unknown"
    if consumer.shared_bytes:
        text += f" · references {GLib.format_size(consumer.shared_bytes)} shared"
    return text


def _consumer_storage_tooltip(consumer: StorageConsumer) -> str:
    storage = consumer.storage
    if storage is None:
        return "No joined storage evidence for this installation"
    lines = []
    if consumer.attributable_bytes is not None:
        lines.append(f"Attributable exclusive storage: {consumer.attributable_bytes:,} bytes")
    if consumer.shared_bytes is not None:
        lines.append(f"Shared references: {consumer.shared_bytes:,} bytes")
    lines.append(f"Quality: {consumer.quality.value}")
    if storage.unmeasured_resources:
        lines.append(f"Unmeasured resources: {storage.unmeasured_resources}")
    return "\n".join(lines)


class StorageView(Gtk.Box):
    """Installed subview with on-demand filtered storage breakdown."""

    def __init__(self, *, on_back=None, on_refresh=None, on_details=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, vexpand=True)
        self.on_details = on_details
        header = Gtk.Box(spacing=10)
        self.back = Gtk.Button(label="← Installed", valign=Gtk.Align.CENTER)
        self.back.set_tooltip_text("Back to Installed inventory")
        self.back_button = self.back
        if on_back is not None:
            self.back.connect("clicked", lambda *_: on_back())
        self.title = Gtk.Label(label="Storage analysis", xalign=0, hexpand=True)
        self.title.add_css_class("title-2")
        self.refresh = Gtk.Button(label="Refresh", valign=Gtk.Align.CENTER)
        self.refresh.set_tooltip_text("Refresh inventory and storage analysis")
        if on_refresh is not None:
            self.refresh.connect("clicked", lambda *_: on_refresh())
        header.append(self.back)
        header.append(self.title)
        header.append(self.refresh)
        self.append(header)

        self.coverage = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.append(self.coverage)
        self.partial = Gtk.Label(
            label="Partial report: interrupted or incomplete coverage reports "
                  "partial values only and claims no exact savings.",
            xalign=0, wrap=True, css_classes=["warning"])
        self.partial.set_visible(False)
        self.append(self.partial)
        self.notice = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"])
        self.notice.set_visible(False)
        self.append(self.notice)

        cards = Gtk.Box(spacing=12, homogeneous=True)
        self.summary_cards = {
            "components": SummaryCard("Matching components"),
            "attributable": SummaryCard("Attributable storage"),
            "shared": SummaryCard("Shared dependencies"),
            "recoverable": SummaryCard("Recoverable cache"),
        }
        for card in self.summary_cards.values():
            cards.append(card)
        self.append(cards)
        self.read_only = Gtk.Label(
            label="Read-only analysis. Potentially recoverable cache is an "
                  "estimate until cleanup is independently verified; no "
                  "cleanup action is available here.",
            xalign=0, wrap=True, css_classes=["dim-label"])
        self.append(self.read_only)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                            margin_bottom=24)
        self.breakdown_card = Adw.PreferencesGroup(title="Storage breakdown")
        self.breakdown_heading = Gtk.Label(xalign=0, wrap=True)
        self.breakdown_card.add(self.breakdown_heading)
        self.breakdown_bar = BreakdownBar()
        self.breakdown_card.add(self.breakdown_bar)
        self.legend_rows = {}
        for category in (
            ResourceCategory.INSTALLED_PAYLOAD,
            ResourceCategory.DATA,
            ResourceCategory.CACHE,
            ResourceCategory.CONFIGURATION,
            ResourceCategory.SHARED_DEPENDENCY,
        ):
            row = Adw.ActionRow(title=CATEGORY_LABELS[category],
                                use_markup=False, subtitle_selectable=True)
            row.add_prefix(Gtk.Label(label="■", css_classes=["storage-swatch"]))
            self.legend_rows[category] = row
            self.breakdown_card.add(row)
        self.breakdown_summary = Gtk.Label(xalign=0, wrap=True,
                                            css_classes=["dim-label"])
        self.breakdown_card.add(self.breakdown_summary)
        self.body.append(self.breakdown_card)

        self.breakdown_sections = Gtk.Box(spacing=24, homogeneous=True)
        self.source_section = GroupSection("By installation source")
        self.type_section = GroupSection("By software type")
        self.breakdown_sections.append(self.source_section)
        self.breakdown_sections.append(self.type_section)
        self.body.append(self.breakdown_sections)

        consumers_heading = Gtk.Label(label="Largest storage consumers", xalign=0)
        consumers_heading.add_css_class("title-4")
        self.body.append(consumers_heading)
        self.consumer_note = Gtk.Label(
            label="Sorted by attributable exclusive storage; select a row to "
                  "open installation details.",
            xalign=0, wrap=True, css_classes=["dim-label"])
        self.body.append(self.consumer_note)
        self.rows = Gio.ListStore.new(_ConsumerRow)
        self.consumer_table = Gtk.ColumnView(model=Gtk.NoSelection(model=self.rows))
        self.consumer_table.set_single_click_activate(True)
        for column in (
            _plain_column("Application",
                          lambda c: f"{c.item.name} · {c.item.software_type}", True),
            _plain_column("Version", lambda c: c.item.version or "Unknown"),
            _plain_column("Source", lambda c: source_label(c.item)),
            _plain_column("Scope", lambda c: _scope_text(c.item)),
            _plain_column("Architecture", lambda c: c.key.architecture),
            _plain_column("Storage", _consumer_storage_text,
                          tooltip=_consumer_storage_tooltip),
        ):
            self.consumer_table.append_column(column)
        self.consumer_table.connect("activate", self._activate_consumer)
        self.consumer_scroller = Gtk.ScrolledWindow(
            child=self.consumer_table, min_content_height=160,
            hscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        self.body.append(self.consumer_scroller)
        self.consumers_empty = Gtk.Label(
            label="No matching installations for the current filters.",
            xalign=0, css_classes=["dim-label"])
        self.body.append(self.consumers_empty)

        self.scroller = Gtk.ScrolledWindow(child=self.body, vexpand=True,
                                           hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.append(self.scroller)
        self.status = Adw.StatusPage(icon_name="drive-harddisk-symbolic",
                                     title="Storage analysis unavailable",
                                     description="No storage data is available.")
        self.status.set_vexpand(True)
        self.status.set_visible(False)
        self.append(self.status)
        self.report: StorageReport | None = None
        self.consumer_rows: list[StorageConsumer] = []

    @property
    def consumer_keys(self):
        return tuple(row.key for row in self.consumer_rows)

    def _activate_consumer(self, table, position):
        row = self.rows.get_item(position)
        if row is not None and self.on_details is not None:
            self.on_details(row.consumer.key)

    def _render_consumers(self, report: StorageReport):
        self.consumer_rows = list(report.consumers)
        self.rows.splice(0, self.rows.get_n_items(),
                         [_ConsumerRow(consumer) for consumer in report.consumers])
        has_consumers = bool(report.consumers)
        self.consumer_table.set_visible(has_consumers)
        self.consumer_scroller.set_visible(has_consumers)
        self.consumers_empty.set_visible(not has_consumers)

    def _render_breakdown(self, report: StorageReport):
        totals = report.view.totals
        self.breakdown_heading.set_text(
            f"Total attributable storage: {_bytes_text(totals.exclusive_bytes, totals.exclusive_verified_bytes, totals.exclusive_estimated_bytes)}"
            f" · Shared references: {_bytes_text(totals.shared_bytes, totals.shared_verified_bytes, totals.shared_estimated_bytes)}"
        )
        exclusive_values = {
            category: report.view.by_category[category].exclusive_bytes
            for category in (
                ResourceCategory.INSTALLED_PAYLOAD,
                ResourceCategory.DATA,
                ResourceCategory.CACHE,
                ResourceCategory.CONFIGURATION,
                ResourceCategory.SHARED_DEPENDENCY,
            )
        }
        self.breakdown_bar.set_values(exclusive_values)
        for category, row in self.legend_rows.items():
            amounts = report.view.by_category[category]
            text = _bytes_text(amounts.exclusive_bytes,
                               amounts.exclusive_verified_bytes,
                               amounts.exclusive_estimated_bytes)
            if amounts.shared_bytes:
                text += f" · shared references {_bytes_text(amounts.shared_bytes, amounts.shared_verified_bytes, amounts.shared_estimated_bytes)}"
            if amounts.unmeasured_resources:
                text += f" · {amounts.unmeasured_resources} unmeasured"
            row.set_subtitle(text)
        self.source_section.render(report.by_source)
        self.type_section.render(report.by_type)
        summary = []
        if report.unmeasured_resources:
            summary.append(f"{report.unmeasured_resources} unmeasured resources")
        if report.diagnostics:
            summary.extend(report.diagnostics)
        self.breakdown_summary.set_text(" · ".join(summary))
        self.breakdown_summary.set_visible(bool(summary))

    def render(self, report: StorageReport, *, notice: str = "",
               pending: bool = False, unavailable: bool = False):
        if not isinstance(report, StorageReport):
            raise TypeError("report must be a StorageReport")
        self.report = report
        messages = []
        if unavailable:
            messages.append("No inventory reader is configured; storage analysis is unavailable.")
        elif pending:
            messages.append("Inventory is still loading; this report may be incomplete.")
        if notice:
            messages.append(notice)
        self.notice.set_text("\n".join(messages))
        self.notice.set_visible(bool(messages))
        self.coverage.set_text(_coverage_text(report))
        self.partial.set_visible(report.partial)
        if report.partial:
            self.coverage.add_css_class("warning")
        else:
            self.coverage.remove_css_class("warning")

        totals = report.view.totals
        self.summary_cards["components"].set_content(
            str(report.component_count),
            "Matching the current search, filters and scopes",
        )
        self.summary_cards["attributable"].set_content(
            _bytes_text(totals.exclusive_bytes, totals.exclusive_verified_bytes,
                        totals.exclusive_estimated_bytes),
            "Exclusive known storage; shared references stay separate",
        )
        self.summary_cards["shared"].set_content(
            _bytes_text(totals.shared_bytes, totals.shared_verified_bytes,
                        totals.shared_estimated_bytes),
            "Referenced by more than one owner; never reclaimable from one row",
        )
        recoverable_value, recoverable_detail = _recoverable_text(report)
        self.summary_cards["recoverable"].set_content(
            recoverable_value, recoverable_detail)

        self._render_breakdown(report)
        self._render_consumers(report)

        unavailable_state = unavailable or (not report.has_scan and not report.consumers)
        if unavailable_state:
            self.status.set_title("Storage analysis unavailable")
            self.status.set_description(
                "No inventory reader is configured." if unavailable
                else "No matching installations are available.")
            self.status.set_visible(True)
            self.scroller.set_visible(False)
            return
        self.status.set_visible(False)
        self.scroller.set_visible(True)
