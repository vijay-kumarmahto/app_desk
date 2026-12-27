"""Installation drawer. Native reads never own GTK widgets."""

from gi.repository import Adw, Gdk, GLib, Gtk

from appdesk.application.details import DetailsService
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.accounting import MeasurementQuality, ResourceCategory
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.software import InstallationState


def _bytes_text(total, verified, estimated):
    if estimated:
        if verified:
            return (f"≈ {GLib.format_size(total)} (estimated; includes "
                    f"{GLib.format_size(verified)} verified)")
        return f"≈ {GLib.format_size(total)} (estimated)"
    return f"{GLib.format_size(total)} (verified)"


def _category_text(storage, category):
    if storage.category_bytes(category) is None:
        return None
    amounts = storage.category_amounts(category)
    text = _bytes_text(amounts.total_bytes, amounts.verified_bytes,
                       amounts.estimated_bytes)
    if amounts.shared_bytes and not amounts.exclusive_bytes:
        text += " · shared"
    return text


def _attributable_text(storage):
    if storage.attributable_bytes is None:
        return None
    totals = storage.view.totals
    text = _bytes_text(totals.exclusive_bytes, totals.exclusive_verified_bytes,
                       totals.exclusive_estimated_bytes)
    if totals.unmeasured_resources:
        text += " · some values unknown"
    return text


def _shared_text(storage):
    if storage.shared_bytes is not None:
        totals = storage.view.totals
        return _bytes_text(totals.shared_bytes, totals.shared_verified_bytes,
                           totals.shared_estimated_bytes)
    if storage.has_shared_resources:
        return None
    return "None"


def _alternatives_text(storage):
    lines = []
    for resource in storage.alternatives:
        if resource.allocated_bytes is None:
            amount = "Unknown"
        else:
            quality = ("estimated" if resource.quality is MeasurementQuality.ESTIMATED
                       else "verified" if resource.quality is MeasurementQuality.VERIFIED
                       else "unknown")
            amount = f"≈ {GLib.format_size(resource.allocated_bytes)} ({quality})"
        lines.append(f"Filesystem payload alternative (separate, not added): {amount}")
    return "\n".join(lines)


class DetailsDrawer:
    def __init__(self, content, jobs, service, refresh):
        self.split = Adw.OverlaySplitView(
            content=content, collapsed=True, show_sidebar=False,
            sidebar_position=Gtk.PackType.END, max_sidebar_width=600,
            min_sidebar_width=320, sidebar_width_fraction=0.55,
        )
        self.jobs = jobs
        self.service = service or DetailsService()
        self.item = None
        self.request = None
        self.fields = {}
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        header.set_title_widget(Gtk.Label(label="Installation details"))
        self.close_button = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Close details")
        self.close_button.connect("clicked", lambda *_: self.split.set_show_sidebar(False))
        header.pack_end(self.close_button)
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=20,
                       margin_start=26, margin_end=26, margin_bottom=26)
        self.title = Gtk.Label(wrap=True, selectable=True, xalign=0)
        self.title.add_css_class("title-1")
        body.append(self.title)
        self.open_button = Gtk.Button(label="Open", visible=False, halign=Gtk.Align.START)
        self.open_button.add_css_class("suggested-action")
        body.append(self.open_button)
        self.open_reason = Gtk.Label(label="No verified launch route for this installation.",
                                     xalign=0, wrap=True, css_classes=["dim-label"])
        body.append(self.open_reason)
        self.notice = Gtk.Label(wrap=True, xalign=0)
        body.append(self.notice)
        self.retry = Gtk.Button(label="Refresh inventory", halign=Gtk.Align.START)
        self.retry.connect("clicked", lambda *_: refresh())
        body.append(self.retry)
        groups = (
            ("Installation", ("Native ID", "Version", "Revision", "Provider", "Format", "Origin",
                              "Environment", "Scope", "Root", "Owner", "Architecture",
                              "Parallel slot", "Type", "Status",
                              "Verification", "Launcher aliases", "Installed on")),
            ("About", ("Description", "Category", "Publisher", "Maintainer", "License", "Website")),
            ("Relationships", ("Dependencies", "Pre-dependencies", "Dependency status",
                               "System protection", "Running")),
            ("Storage", ("Installed payload", "Data", "Cache", "Configuration",
                         "Attributable total", "Shared dependencies")),
            ("Locations", ("Installation path", "Executable", "Data path", "Cache path",
                           "Configuration path")),
            ("Access", ("Permissions", "Declared access", "Effective access", "Overrides",
                        "Camera", "Microphone", "Location", "Elevated privileges")),
        )
        for title, names in groups:
            group = Adw.PreferencesGroup(title=title)
            for name in names:
                row = Adw.ActionRow(title=name, use_markup=False, subtitle_selectable=True)
                self.fields[name] = row
                group.add(row)
            body.append(group)
        self.scroll = Gtk.ScrolledWindow(child=body, hscrollbar_policy=Gtk.PolicyType.NEVER)
        toolbar.set_content(self.scroll)
        self.split.set_sidebar(toolbar)
        self.split.connect("notify::show-sidebar", self._visibility)
        self.split.connect("unmap", lambda *_: self.split.set_show_sidebar(False))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.split.add_controller(keys)

    def _key(self, controller, key, code, modifiers):
        if self.split.get_show_sidebar() and key == Gdk.KEY_Escape:
            self.split.set_show_sidebar(False)
            return True
        return False

    def _visibility(self, *_):
        if not self.split.get_show_sidebar():
            self.jobs.detach("details")
            self.item = self.request = None

    def _set(self, values):
        for name, value in values.items():
            self.fields[name].set_subtitle(value or "Unknown")

    def _message(self, message="", retry=False):
        self.notice.set_text(message)
        self.notice.set_visible(bool(message))
        self.retry.set_visible(retry)

    def open(self, item, stale=False):
        self.jobs.detach("details")
        self.item = item
        self.stale = stale
        self.request = None
        self.title.set_text(item.name)
        self.scroll.get_vadjustment().set_value(0)
        self._set(dict.fromkeys(self.fields))
        root = item.key.partition
        flatpak = root.provider == "flatpak" and item.key.native_instance.startswith("app/")
        for name in ("Declared access", "Effective access", "Overrides", "Camera", "Microphone",
                     "Location", "Elevated privileges"):
            self.fields[name].set_visible(flatpak)
        self.fields["Launcher aliases"].set_visible(bool(item.verified_aliases))
        self.fields["Parallel slot"].set_visible(bool(item.key.parallel_slot))
        self._set({
            "Launcher aliases": "\n".join(item.verified_aliases),
            "Environment": root.environment, "Parallel slot": item.key.parallel_slot,
            "Native ID": item.key.native_instance, "Version": item.version,
            "Revision": item.revision, "Provider": root.provider, "Format": item.input_format,
            "Origin": item.origin, "Scope": item.scope, "Root": root.root_id,
            "Owner": root.scope_owner, "Architecture": item.key.architecture,
            "Type": item.software_type, "Status": item.state.value.title(),
            "Verification": "Stale" if stale else "Verified" if item.verified else "Not verified",
            "Installed payload": (f"≈ {GLib.format_size(item.installed_bytes)}"
                                  if item.installed_bytes is not None else None),
        })
        self.split.set_show_sidebar(True)
        self.close_button.grab_focus()
        if item.state is InstallationState.CANDIDATE:
            self._message("Launcher only. Its installation could not be verified. No files can be removed.")
            return
        if stale or not item.verified:
            self._message("This observation needs verification.", True)
            return
        self._message("Reading details…")
        scope = InventoryScope(root, item.generation, "details")
        service = self.service

        def read(req):
            model = service.load(item, req.request_id, req.cancelled)
            return ReadPage(root, item.generation, scope.predicate, Coverage.COMPLETE, (model,))

        self.request = self.jobs.submit("details", scope, read, self._receive, timeout_ms=4000)

    def _receive(self, request, page):
        if request is not self.request or self.item is None:
            return
        if not page.complete or len(page.records) != 1:
            self._message("Details unavailable. The installation may have changed.", True)
            return
        model = page.records[0]
        if not model.matches(self.item, request.request_id):
            self._message("The details do not match this installation.", True)
            return
        data = model.metadata
        self._set({"Description": data.description, "Category": data.category,
                   "Publisher": data.publisher, "Maintainer": data.maintainer,
                   "License": data.license, "Website": data.website,
                   "Dependencies": data.dependencies, "Pre-dependencies": data.pre_dependencies,
                   "System protection": data.protection})
        if model.storage is not None:
            storage = model.storage
            payload = _category_text(storage, ResourceCategory.INSTALLED_PAYLOAD)
            alternatives = _alternatives_text(storage)
            if alternatives:
                payload = f"{payload or 'Unknown'}\n{alternatives}"
            self._set({
                "Installed payload": payload,
                "Data": _category_text(storage, ResourceCategory.DATA),
                "Cache": _category_text(storage, ResourceCategory.CACHE),
                "Configuration": _category_text(storage, ResourceCategory.CONFIGURATION),
                "Attributable total": _attributable_text(storage),
                "Shared dependencies": _shared_text(storage),
            })
        evidence = data.permissions
        if evidence:
            overrides = "\n\n".join(f"{label} · {policy or 'Unknown'}"
                                      for label, policy in evidence.overrides)
            self._set({
                "Permissions": ("Static Flatpak policy. Portal grants and runtime access are unknown. "
                                "A ! prefix removes access. Omitted entries do not prove denial."),
                "Declared access": "Deployment metadata · requested\n" + (evidence.declared or "Unknown"),
                "Effective access": "Flatpak info · merged policy\n" + (evidence.effective or "Unknown"),
                "Overrides": "Flatpak override --show\n" + (overrides or "Unknown"),
            })
        self._message()

    def reconcile(self, items, stale):
        if self.item is None:
            return
        current = next((row for row in items if row.key == self.item.key), None)
        if current is None:
            self.open(self.item, stale=True)
            self._message("This installation is no longer in the inventory.", True)
        elif current != self.item or (current.key in stale) != self.stale:
            self.open(current, current.key in stale)
