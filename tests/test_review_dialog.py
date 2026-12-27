from dataclasses import replace
import os
import unittest
from unittest.mock import Mock

from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import Block, Effect, EffectKind, Enforcement, Intent, Plan


@unittest.skipUnless(os.getenv("APPDESK_GUI_TESTS") == "1", "requires GTK")
class ReviewDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from appdesk.presentation.shared.review_dialog import Adw
        cls.app = Adw.Application(application_id="org.appdesk.ReviewTest")
        cls.app.register()

    def setUp(self):
        from appdesk.presentation.shared.review_dialog import Adw
        self.window = Adw.ApplicationWindow(application=self.app)
        self.window.set_default_size(800, 700)
        self.window.present()
        self.addCleanup(self.window.destroy)
        key = InstallKey(Partition("host", "flatpak", "local", "uid-1"), "editor", "amd64", "beta")
        intent = Intent("op", "user", "uninstall", TargetStamp(key, "1.0", "archive"))
        self.plan = Plan(intent, "r1", "commit-1", (
            Effect(EffectKind.REMOVAL, "editor", "remove"),
            Effect(EffectKind.DEPENDENCY, "runtime", "retain"),
            Effect(EffectKind.PERMISSION, "camera", "revoke"),
        ), (), Enforcement.NATIVE_GUARD, 50)
        self.cleanup = (Effect(EffectKind.DATA, "local profile", "delete"),)
        self.pending = []
        self.confirmed = Mock()
        self.now = 10

    def present(self, **kwargs):
        from appdesk.presentation.shared.review_dialog import ReviewDialog
        dialog = ReviewDialog(kwargs.pop("plan", self.plan), self.confirmed,
                              clock=lambda: self.now, **kwargs)
        dialog.present(self.window)
        self.addCleanup(dialog.force_close)
        self.drain()
        return dialog

    def drain(self):
        from gi.repository import GLib
        context = GLib.MainContext.default()
        while context.pending():
            context.iteration(False)

    def request(self, intent, choices, done):
        self.assertEqual(intent, self.plan.intent)
        self.pending.append((choices, done))

    def test_target_scope_and_safe_default(self):
        dialog = self.present(cleanup=self.cleanup, rebuild=self.request)
        self.assertIs(dialog.get_default_widget(), dialog.cancel)
        self.assertIs(dialog.get_focus(), dialog.cancel)
        self.assertEqual(dialog.confirm.get_label(), "Uninstall")
        self.assertTrue(dialog.confirm.has_css_class("destructive-action"))
        self.assertIn("cannot be undone", dialog.warning.get_text())
        for field in ("host", "flatpak", "uid-1", "local", "beta", "amd64", "1.0",
                      "archive", "editor", "runtime", "retain", "camera", "revoke"):
            self.assertIn(field, dialog.summary.get_text())
        self.assertFalse(dialog.option.get_active())
        self.assertFalse(dialog.option.get_sensitive())
        dialog.cancel.emit("clicked")
        self.confirmed.assert_not_called()

    def test_only_latest_rebuild_can_confirm_once(self):
        dialog = self.present(cleanup=self.cleanup, exclusive_owner=True, rebuild=self.request)
        for enabled in (True, False, True):
            dialog.option.set_active(enabled)
            self.assertIsNone(dialog.plan)
            self.assertFalse(dialog.confirm.get_sensitive())
        self.assertEqual([items for items, _ in self.pending], [self.cleanup, (), self.cleanup])
        self.pending[0][1](replace(self.plan, optional_data=self.cleanup))
        self.drain()
        self.assertFalse(dialog.confirm.get_sensitive())
        fresh = replace(self.plan, revision="r4", optional_data=self.cleanup)
        self.pending[2][1](fresh)
        self.pending[1][1](self.plan)
        self.drain()
        self.assertIn("local profile", dialog.summary.get_text())
        self.assertTrue(dialog.confirm.get_sensitive())
        dialog.confirm.emit("clicked")
        dialog.confirm.emit("clicked")
        self.confirmed.assert_called_once_with(fresh)

    def test_deselect_rebuilds_without_data_removal(self):
        dialog = self.present(cleanup=self.cleanup, exclusive_owner=True, rebuild=self.request)
        dialog.option.set_active(True)
        self.pending[0][1](replace(self.plan, revision="r2", optional_data=self.cleanup))
        self.drain()
        self.assertIn("permanently deleted", dialog.warning.get_text())
        dialog.option.set_active(False)
        self.assertFalse(dialog.confirm.get_sensitive())
        fresh = replace(self.plan, revision="r3")
        self.pending[1][1](fresh)
        self.drain()
        self.assertNotIn("local profile", dialog.summary.get_text())
        self.assertNotIn("permanently deleted", dialog.warning.get_text())
        dialog.confirm.emit("clicked")
        self.confirmed.assert_called_once_with(fresh)

    def test_cancel_ignores_late_reply(self):
        dialog = self.present(cleanup=self.cleanup, exclusive_owner=True, rebuild=self.request)
        dialog.option.set_active(True)
        dialog.cancel.emit("clicked")
        self.pending[0][1](replace(self.plan, optional_data=self.cleanup))
        self.drain()
        self.assertIsNone(dialog.plan)
        self.confirmed.assert_not_called()

    def test_changed_target_or_block_cannot_confirm(self):
        dialog = self.present(cleanup=self.cleanup, exclusive_owner=True, rebuild=self.request)
        dialog.option.set_active(True)
        other = replace(self.plan.intent, target=replace(self.plan.intent.target, origin="other"))
        self.pending[0][1](replace(self.plan, intent=other, optional_data=self.cleanup))
        self.drain()
        self.assertFalse(dialog.confirm.get_sensitive())
        dialog.option.set_active(False)
        self.pending[1][1](Block("Protected package"))
        self.drain()
        self.assertIn("Protected", dialog.warning.get_text())
        self.assertIsNone(dialog.plan)
        self.confirmed.assert_not_called()

    def test_preview_only(self):
        dialog = self.present(plan=replace(self.plan, enforcement=Enforcement.PREVIEW_ONLY))
        self.assertFalse(dialog.confirm.get_sensitive())
        self.assertIn("Preview only", dialog.warning.get_text())

    def test_expired_at_click(self):
        dialog = self.present()
        self.now = 50
        dialog.confirm.emit("clicked")
        self.assertFalse(dialog.confirm.get_sensitive())
        self.confirmed.assert_not_called()
