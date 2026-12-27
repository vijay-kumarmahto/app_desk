"""Read-only duplicate comparison subview for Installed."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from appdesk.application.duplicates import DuplicateCopy, DuplicateGroup, DuplicateReport, PossibleMatch
from appdesk.application.inventory import source_label
from appdesk.domain.matching import UpstreamMapping
from appdesk.domain.software import Installation


def _storage_text(item: Installation) -> str:
    if item.installed_bytes is None:
        return "Unknown"
    return f"≈ {GLib.format_size(item.installed_bytes)} (estimated)"


def _amount_text(total: int, verified: int, estimated: int) -> str:
    if estimated:
        if verified:
            return (f"≈ {GLib.format_size(total)} (estimated; includes "
                    f"{GLib.format_size(verified)} verified)")
        return f"≈ {GLib.format_size(total)} (estimated)"
    return f"{GLib.format_size(total)} (verified)"


def _copy_storage_text(copy: DuplicateCopy) -> str:
    storage = copy.storage
    if storage is None:
        return _storage_text(copy.item)
    totals = storage.view.totals
    parts = []
    if totals.exclusive_verified_bytes or totals.exclusive_estimated_bytes:
        parts.append("attributable "
                     + _amount_text(totals.exclusive_bytes,
                                    totals.exclusive_verified_bytes,
                                    totals.exclusive_estimated_bytes))
    else:
        parts.append("attributable Unknown")
    if totals.shared_verified_bytes or totals.shared_estimated_bytes:
        parts.append("shared references "
                     + _amount_text(totals.shared_bytes,
                                    totals.shared_verified_bytes,
                                    totals.shared_estimated_bytes))
    if storage.unmeasured_resources:
        parts.append(f"{storage.unmeasured_resources} unmeasured")
    return " · ".join(parts)


def _expected_savings_text(copy: DuplicateCopy) -> str:
    if copy.expected_savings_bytes is None:
        return f"Unknown — {copy.expected_savings_reason}"
    amount = (f"≈ {GLib.format_size(copy.expected_savings_bytes)} (estimated)"
              if copy.expected_savings_is_estimate
              else GLib.format_size(copy.expected_savings_bytes))
    return f"{amount} — {copy.expected_savings_reason}"


def _running_text(running: bool | None) -> str:
    if running is None:
        return "Unknown (no independent process evidence)"
    return "Yes" if running else "No"


def _mapping_text(mapping: UpstreamMapping) -> str:
    text = (f"{mapping.provider}:{mapping.native_id} → {mapping.upstream_id}"
            f" · {mapping.provenance.source} ({mapping.provenance.reference})"
            f" · review v{mapping.review_version}")
    if mapping.revocation is not None:
        text += (f" · revoked: {mapping.revocation.reason}"
                 f" (review v{mapping.revocation.review_version})")
    return text


def _copy_lines(copy: DuplicateCopy, subject: int | None) -> str:
    item = copy.item
    root = item.key.partition
    lines = [
        f"Version: {item.version or 'Unknown'} · Status: {item.state.value.title()}",
        f"Source: {source_label(item)} · Provider: {root.provider} · Scope: {item.scope}",
        f"Root: {root.root_id} · Environment: {root.environment}"
        f" · Architecture: {item.key.architecture}",
        f"Native ID: {item.key.native_instance}"
        + (f" · Parallel slot: {item.key.parallel_slot}" if item.key.parallel_slot else ""),
        f"Storage: {_copy_storage_text(copy)}",
        f"Expected savings if removed: {_expected_savings_text(copy)}",
        f"Running: {_running_text(copy.running)}",
        f"Filter: {'Outside current filters' if copy.out_of_filter else 'Matches current filters'}",
    ]
    if subject is not None:
        lines.insert(0, f"Possible-match subject: {subject}")
    return "\n".join(lines)


def _display_name(copies: tuple[DuplicateCopy, ...]) -> str:
    names = []
    seen = set()
    for copy in copies:
        normalized = copy.item.name.strip().casefold()
        if normalized not in seen:
            seen.add(normalized)
            names.append(copy.item.name.strip())
    return " / ".join(names) or "Unnamed application"


class CopyRow(Adw.ActionRow):
    """One read-only copy with version, root, storage and uncertainty facts."""

    def __init__(self, copy: DuplicateCopy, *, subject: int | None = None,
                 subject_size: int = 1, on_details=None):
        super().__init__(use_markup=False)
        self.copy = copy
        self.item = copy.item
        self.key = copy.item.key
        self.in_filter = copy.in_filter
        self.subject = subject
        self.expected_savings_bytes = copy.expected_savings_bytes
        prefix = ""
        if subject is not None:
            prefix = f"Subject {subject}"
            if subject_size > 1:
                prefix += " (confirmed group)"
            prefix += " · "
        title = (f"{prefix}{copy.item.name} · "
                 f"{copy.item.version or 'Version unknown'}")
        if copy.out_of_filter:
            title += " · Outside current filters"
        self.set_title(title)
        self.set_subtitle(_copy_lines(copy, subject))
        self.set_subtitle_selectable(True)
        self.set_activatable(on_details is not None)
        if on_details is not None:
            self.connect("activated", lambda *_: on_details(copy.item.key))

    @property
    def out_of_filter(self) -> bool:
        return not self.in_filter


class DuplicateGroupCard(Adw.PreferencesGroup):
    """A confirmed upstream identity group and all of its active copies."""

    def __init__(self, group: DuplicateGroup, on_details=None):
        super().__init__()
        self.group = group
        self.set_title(_display_name(group.copies))
        lines = [
            f"Confirmed match · {len(group.copies)} installations"
            f" · Upstream: {group.upstream_id}",
        ]
        lines.extend(f"Reason: {reason}" for reason in group.reasons)
        lines.extend(f"Mapping: {_mapping_text(mapping)}" for mapping in group.mappings)
        self.footprint = group.footprint
        if group.footprint is not None:
            footprint = group.footprint
            lines.append(
                "Combined footprint (resource union): "
                + _amount_text(footprint.combined_bytes,
                               footprint.verified_bytes,
                               footprint.estimated_bytes)
                + f" · exclusive {GLib.format_size(footprint.exclusive_bytes)}"
                + f" · shared references {GLib.format_size(footprint.shared_bytes)}"
                + " counted once"
            )
            if footprint.unmeasured_resources:
                lines.append(
                    f"{footprint.unmeasured_resources} unmeasured resources keep "
                    "reclaimable bytes unknown.")
            if footprint.partial:
                lines.append(
                    "Partial storage coverage: known bytes are shown, but "
                    "expected savings remain unknown where coverage is incomplete.")
        else:
            lines.append("Combined footprint: Unknown (no joined storage evidence).")
        lines.append(
            "Expected savings are separate from the combined footprint and "
            "shown per copy; no copy is preselected. Actual recovery is "
            "reported only after remeasurement.")
        if any(copy.out_of_filter for copy in group.copies):
            lines.append("Includes installations outside the current filters. "
                         "The full group remains visible for comparison.")
        self.set_description("\n".join(lines))
        self.copy_rows = []
        for copy in group.copies:
            row = CopyRow(copy, on_details=on_details)
            self.copy_rows.append(row)
            self.add(row)


class PossibleMatchCard(Adw.PreferencesGroup):
    """An advisory weak match whose subjects are never merged as confirmed."""

    def __init__(self, match: PossibleMatch, on_details=None):
        super().__init__()
        self.match = match
        self.set_title(match.name)
        lines = [
            f"Possible match · not confirmed · {len(match.copies)} installations",
        ]
        lines.extend(f"Reason: {reason}" for reason in match.reasons)
        lines.extend(f"Mapping: {_mapping_text(mapping)}" for mapping in match.mappings)
        if len(match.subjects) > 1:
            lines.append("Subjects remain separate; this possible match does not "
                         "confirm or merge them.")
        self.set_description("\n".join(lines))
        copies = {copy.item.key: copy for copy in match.copies}
        self.copy_rows = []
        for index, subject in enumerate(match.subjects, 1):
            for key in subject:
                row = CopyRow(copies[key], subject=index,
                              subject_size=len(subject), on_details=on_details)
                self.copy_rows.append(row)
                self.add(row)


class DuplicatesView(Gtk.Box):
    """Installed subview comparing confirmed duplicates and possible matches."""

    def __init__(self, *, on_back=None, on_refresh=None, on_details=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, vexpand=True)
        self.on_details = on_details
        header = Gtk.Box(spacing=10)
        self.back = Gtk.Button(label="← Installed", valign=Gtk.Align.CENTER)
        self.back.set_tooltip_text("Back to Installed inventory")
        self.back_button = self.back
        if on_back is not None:
            self.back.connect("clicked", lambda *_: on_back())
        self.title = Gtk.Label(label="Duplicate applications", xalign=0, hexpand=True)
        self.title.add_css_class("title-2")
        self.refresh = Gtk.Button(label="Refresh", valign=Gtk.Align.CENTER)
        self.refresh.set_tooltip_text("Refresh inventory")
        if on_refresh is not None:
            self.refresh.connect("clicked", lambda *_: on_refresh())
        header.append(self.back)
        header.append(self.title)
        header.append(self.refresh)
        self.append(header)

        self.summary = Gtk.Label(xalign=0, wrap=True)
        self.append(self.summary)
        self.removal_disabled = Gtk.Label(
            label="Read-only comparison. Removal actions are disabled; "
                  "inspect one copy before choosing any change.",
            xalign=0, wrap=True, css_classes=["dim-label"])
        self.append(self.removal_disabled)
        self.notice = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"])
        self.notice.set_visible(False)
        self.append(self.notice)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                            margin_bottom=24)
        self.scroller = Gtk.ScrolledWindow(child=self.body, vexpand=True,
                                           hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.append(self.scroller)
        self.status = Adw.StatusPage(icon_name="edit-find-symbolic",
                                     title="No duplicate applications",
                                     description="No confirmed duplicates or "
                                                 "possible matches match the current filters.")
        self.status.set_vexpand(True)
        self.append(self.status)
        self.group_cards: list[DuplicateGroupCard] = []
        self.possible_cards: list[PossibleMatchCard] = []
        self.copy_rows: list[CopyRow] = []
        self.report = DuplicateReport()

    def _clear(self):
        child = self.body.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self.body.remove(child)
            child = following
        self.group_cards = []
        self.possible_cards = []
        self.copy_rows = []

    def render(self, report: DuplicateReport, *, notice: str = "",
               pending: bool = False, unavailable: bool = False):
        if not isinstance(report, DuplicateReport):
            raise TypeError("report must be a DuplicateReport")
        self.report = report
        self._clear()
        messages = []
        if unavailable:
            messages.append("No inventory reader is configured; no comparison is available.")
        elif pending:
            messages.append("Inventory is still loading; comparison may be incomplete.")
        if notice:
            messages.append(notice)
        self.notice.set_text("\n".join(messages))
        self.notice.set_visible(bool(messages))
        self.summary.set_text(
            f"Confirmed matches: {len(report.groups)} · "
            f"Possible matches: {len(report.possible_matches)} · "
            "Nothing is removed automatically.")

        if report.groups:
            heading = Gtk.Label(label="Confirmed duplicates", xalign=0)
            heading.add_css_class("title-4")
            self.body.append(heading)
            for group in report.groups:
                card = DuplicateGroupCard(group, self.on_details)
                self.group_cards.append(card)
                self.copy_rows.extend(card.copy_rows)
                self.body.append(card)
        if report.possible_matches:
            heading = Gtk.Label(label="Possible matches — not confirmed", xalign=0)
            heading.add_css_class("title-4")
            self.body.append(heading)
            for match in report.possible_matches:
                card = PossibleMatchCard(match, self.on_details)
                self.possible_cards.append(card)
                self.copy_rows.extend(card.copy_rows)
                self.body.append(card)

        has_results = bool(report.groups or report.possible_matches)
        if has_results:
            self.scroller.set_visible(True)
            self.status.set_visible(False)
            return
        if unavailable:
            title = "Duplicate comparison unavailable"
            description = "No inventory reader is configured."
        elif pending:
            title = "Reading inventory…"
            description = "Waiting for software providers."
        else:
            title = "No duplicate applications"
            description = "No confirmed duplicates or possible matches match the current filters."
        if messages:
            description += "\n" + "\n".join(messages)
        self.status.set_title(title)
        self.status.set_description(description)
        self.scroller.set_visible(False)
        self.status.set_visible(True)
