"""One-shot GTK review of an immutable, policy-checked plan."""

from collections.abc import Callable
from time import monotonic

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk, Pango

from appdesk.domain.operations import Block, Effect, EffectKind, Enforcement, Intent, Plan


Rebuild = Callable[[Intent, tuple[Effect, ...], Callable[[Plan | Block], None]], None]


def _label(text="", *, heading=False):
    label = Gtk.Label(label=text, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, xalign=0)
    if heading:
        label.add_css_class("heading")
    return label


def _summary(plan: Plan) -> str:
    target = plan.intent.target
    key = target.key
    root = key.partition
    lines = [
        f"Source: {root.provider} · {target.origin or 'Unknown origin'}",
        f"Scope: {root.environment} · {root.root_id} · {root.scope_owner}",
        f"Architecture: {key.architecture}",
    ]
    if key.parallel_slot:
        lines.append(f"Parallel slot: {key.parallel_slot}")
    lines.extend((f"Current revision: {target.revision}", f"Reviewed content: {plan.content_id}"))
    for kind, title in (
        (EffectKind.PACKAGE, "Package changes"),
        (EffectKind.REMOVAL, "Removals"),
        (EffectKind.DEPENDENCY, "Dependencies"),
        (EffectKind.PERMISSION, "Permission changes"),
        (EffectKind.DATA, "Local data"),
    ):
        effects = [f"• {effect.resource} — {effect.change}"
                   for effect in plan.effects + plan.optional_data if effect.kind is kind]
        if effects:
            lines.extend(("", title, *effects))
        elif kind in (EffectKind.DEPENDENCY, EffectKind.DATA):
            lines.extend(("", f"{title}: no planned changes"))
    return "\n".join(lines)


class ReviewDialog(Adw.Dialog):
    """Present a prepared plan. Only the explicit action delivers a plan to on_confirm.

    rebuild schedules a fresh policy review and calls done with its result.
    on_confirm should enqueue work on the coordinator's serialized worker.
    """

    def __init__(self, plan: Plan, on_confirm: Callable[[Plan], None], *,
                 cleanup: tuple[Effect, ...] = (), exclusive_owner: bool = False,
                 rebuild: Rebuild | None = None, clock=monotonic):
        if plan.optional_data:
            raise ValueError("Initial review must have optional cleanup unchecked")
        if cleanup and (plan.intent.action != "uninstall" or not isinstance(cleanup, tuple)
                        or any(item.kind is not EffectKind.DATA for item in cleanup)):
            raise ValueError("Cleanup options must be uninstall data effects")
        action = plan.intent.action.capitalize()
        super().__init__(title=f"Review {plan.intent.action}", content_width=480, content_height=560)
        self._intent = plan.intent
        self._cleanup = cleanup
        self._rebuild = rebuild
        self._on_confirm = on_confirm
        self._clock = clock
        self._finished = False
        self._generation = 0
        self._timer = None
        self.plan = None

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar(show_end_title_buttons=False))
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_start=20,
                       margin_end=20, margin_top=12, margin_bottom=16)
        body.append(_label(plan.intent.target.key.native_instance, heading=True))
        self.summary = _label()
        body.append(self.summary)
        self.option = Gtk.CheckButton(label="Also remove local data", active=False,
                                      visible=bool(cleanup))
        if cleanup:
            enabled = exclusive_owner is True and rebuild is not None
            self.option.set_sensitive(enabled)
            body.append(self.option)
            if not enabled:
                body.append(_label("Cleanup unavailable. Exclusive ownership and a fresh review are required."))
            self.option.connect("toggled", self._changed)
        self.warning = _label()
        self.warning.add_css_class("error")
        body.append(self.warning)
        view.set_content(Gtk.ScrolledWindow(child=body, hscrollbar_policy=Gtk.PolicyType.NEVER))

        buttons = Gtk.Box(spacing=12, homogeneous=True, margin_start=20, margin_end=20,
                          margin_top=12, margin_bottom=16)
        self.cancel = Gtk.Button(label="Cancel")
        self.confirm = Gtk.Button(label=action, sensitive=False)
        buttons.append(self.cancel)
        buttons.append(self.confirm)
        view.add_bottom_bar(buttons)
        self.set_child(view)
        self.set_default_widget(self.cancel)
        self.set_focus(self.cancel)
        self.cancel.connect("clicked", self._cancel)
        self.confirm.connect("clicked", self._confirm)
        self.connect("closed", self._finish)
        self._render(0, plan)

    def _clear(self):
        self.plan = None
        self.confirm.set_sensitive(False)
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def _changed(self, *_):
        if self._finished:
            return
        self._generation += 1
        generation = self._generation
        self._clear()
        self.summary.set_text("Rechecking the affected installation and data…")
        self.warning.set_text("")
        if not self.option.get_sensitive():
            self.warning.set_text("Cleanup unavailable.")
            return
        selected = self._cleanup if self.option.get_active() else ()

        def done(result):
            GLib.idle_add(self._render, generation, result)

        try:
            self._rebuild(self._intent, selected, done)
        except Exception:
            done(Block("Could not refresh this review."))

    def _render(self, generation, result):
        if self._finished or generation != self._generation:
            return GLib.SOURCE_REMOVE
        # Consume each generation once, even if a resolver replies twice.
        self._generation += 1
        self._clear()
        selected = self._cleanup if self.option.get_active() else ()
        if (not isinstance(result, Plan) or result.intent != self._intent
                or result.optional_data != selected):
            self.summary.set_text("")
            self.warning.set_text(result.reason if isinstance(result, Block)
                                  else "The target or options changed. Start a new review.")
            return GLib.SOURCE_REMOVE
        self.summary.set_text(_summary(result))
        destructive = result.intent.action in ("uninstall", "reset", "clear cache", "force stop")
        destructive |= bool(selected) or any(
            effect.kind in (EffectKind.DATA, EffectKind.REMOVAL) for effect in result.effects)
        self.confirm.remove_css_class("suggested-action")
        self.confirm.remove_css_class("destructive-action")
        self.confirm.add_css_class("destructive-action" if destructive else "suggested-action")
        if result.enforcement is not Enforcement.NATIVE_GUARD:
            self.warning.set_text("Preview only. The provider cannot enforce these changes.")
            return GLib.SOURCE_REMOVE
        if result.expires_at <= self._clock():
            self.warning.set_text("Review expired. Start a new review.")
            return GLib.SOURCE_REMOVE
        if selected:
            warning = "The selected local data will be permanently deleted. This cannot be undone."
        elif result.intent.action == "uninstall":
            warning = "This removes the installation shown above. This action cannot be undone."
        elif destructive:
            warning = "This action cannot be undone. Review the effects carefully."
        else:
            warning = ""
        self.warning.set_text(warning)
        self.plan = result
        self.confirm.set_sensitive(True)
        self._timer = GLib.timeout_add_seconds(1, self._check_expiry)
        return GLib.SOURCE_REMOVE

    def _check_expiry(self):
        if self.plan is not None and self._clock() < self.plan.expires_at:
            return GLib.SOURCE_CONTINUE
        self._timer = None
        self._clear()
        self.warning.set_text("Review expired. Start a new review.")
        return GLib.SOURCE_REMOVE

    def _finish(self, *_):
        self._finished = True
        self._clear()

    def _cancel(self, *_):
        self._finish()
        self.close()

    def _confirm(self, *_):
        plan = self.plan
        if self._finished or plan is None:
            return
        if self._clock() >= plan.expires_at:
            self._clear()
            self.warning.set_text("Review expired. Start a new review.")
            return
        self._finish()
        self.close()
        self._on_confirm(plan)
