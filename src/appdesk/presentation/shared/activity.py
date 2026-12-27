"""Activity is a journal reader. Only an explicit retry may request reconciliation."""

from threading import Thread

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from appdesk.application.ports.persistence import Phase, Verification


_DIAGNOSTICS = {
    Phase.REVIEWED: "No submission recorded. A new review is required after restart.",
    Phase.DISPATCH_PENDING: "Delivery is unknown. Do not repeat the operation.",
    Phase.ACCEPTED: "The provider accepted the request. Waiting for a final result.",
    Phase.RECONCILING: "Checking the provider result against the installed state.",
    Phase.UNRESOLVED: "Needs verification. Changes remain paused.",
}


def describe(entry):
    lines = [f"{entry.updated.astimezone():%Y-%m-%d %H:%M:%S %Z} · "
             f"{entry.provider} · {entry.architecture}"]
    if entry.phase is not Phase.CLOSED:
        lines.append(_DIAGNOSTICS[entry.phase])
        if entry.phase is Phase.UNRESOLVED:
            lines.append("Provider receipt saved. The result is unconfirmed." if entry.has_receipt
                         else "No receipt saved. The provider must confirm what happened.")
    elif entry.verification is Verification.NOT_STARTED:
        lines.append("Not submitted. Start a new review to proceed.")
    elif entry.verification is Verification.REJECTED:
        lines.append("Rejected before any change was made.")
    elif entry.verification is Verification.VERIFIED:
        lines.append("Result verified against the installed state.")
    if entry.activation_pending:
        lines.append("Activation pending.")
    if entry.restart_required:
        lines.append("Restart required.")
    return "\n".join(lines)


class Activity:
    def __init__(self, window, overlay, read, retry):
        self.window = window
        self.overlay = overlay
        self.read = read
        self.retry = retry
        self.busy = False
        self.entries = ()
        self.toast = None
        self.dialog = Adw.Dialog(title="Activity", content_width=620, content_height=560)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=12,
                      margin_bottom=20, margin_start=20, margin_end=20)
        self.status = Gtk.Label(wrap=True, xalign=0)
        box.append(self.status)
        self.button = Gtk.Button(label="Retry verification", halign=Gtk.Align.START,
                                 visible=False)
        self.button.connect("clicked", lambda *_: self.refresh(retry=True))
        box.append(self.button)
        self.records = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.append(self.records)
        view.set_content(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.dialog.set_child(view)

    def show(self, *_):
        self.dialog.present(self.window)
        self.refresh()

    def refresh(self, *, retry=False, notify=False):
        if self.busy:
            return
        self.busy = True
        self.button.set_sensitive(False)
        self.status.set_text("Checking provider evidence…" if retry else "Loading activity…")

        def worker():
            try:
                if retry:
                    self.retry()
                entries = self.read()
            except Exception:
                # Do not expose provider exceptions or erase the last known list.
                entries = None
            GLib.idle_add(self._display, entries, retry, notify)

        Thread(target=worker, daemon=True, name="appdesk-activity").start()

    def _display(self, entries, retry, notify):
        self.busy = False
        self.button.set_sensitive(True)
        if entries is None:
            self.status.set_text("Activity unavailable. Check private state storage and reopen Activity.")
            return GLib.SOURCE_REMOVE
        self.entries = entries
        pending = any(entry.phase is not Phase.CLOSED for entry in entries)
        self.button.set_visible(pending and self.retry is not None)
        if pending:
            text = ("Verification incomplete. " if retry else "") + (
                "Changes paused. Retry checks all unfinished operations without submitting them again.")
        elif entries:
            text = "Verification complete." if retry else "Recent completed operations"
        else:
            text = "No activity recorded."
        self.status.set_text(text)
        while child := self.records.get_first_child():
            self.records.remove(child)
        current = None
        for entry in entries:
            if entry.operation_id != current:
                current = entry.operation_id
                group = Adw.PreferencesGroup(title=f"Operation {GLib.markup_escape_text(current)}")
                self.records.append(group)
            outcome = entry.outcome.value.capitalize() if entry.outcome else "Pending"
            row = Adw.ActionRow(title=f"{entry.step_no}. {entry.action.capitalize()} "
                                      f"{entry.target} · {outcome}",
                                subtitle=describe(entry), use_markup=False)
            group.add(row)
        if pending and notify:
            self.toast = Adw.Toast(title="Changes paused. Verification needed.",
                                   button_label="Activity")
            self.toast.connect("button-clicked", self.show)
            self.toast.connect("dismissed", self._dismissed)
            self.overlay.add_toast(self.toast)
        elif not pending and self.toast:
            self.toast.dismiss()
            self.toast = None
        return GLib.SOURCE_REMOVE

    def _dismissed(self, toast):
        if self.toast is toast:
            self.toast = None
