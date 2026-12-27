from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.application.ports.persistence import Phase, ReviewStep, Transition, Verification
from appdesk.application.ports.transactions import Correlation
from appdesk.bootstrap import change_session, load_activity, recover_state
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import (
    ApprovedPlan, Effect, EffectKind, Enforcement, Intent, Outcome, Plan, Terminal,
)
from appdesk.infrastructure.persistence import sqlite
from appdesk.infrastructure.persistence.journal import SQLiteJournal


class ActivityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("APPDESK_GUI_TESTS") == "1":
            # Connect before redirecting the runtime directory for lock isolation.
            from appdesk.presentation.main_window import Adw
            cls.app = Adw.Application(application_id="org.appdesk.ActivityTest")
            cls.app.register()

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(root / "state"),
                                     XDG_CONFIG_HOME=str(root / "config"),
                                     XDG_RUNTIME_DIR=str(root)))
        self.enterContext(patch.object(sqlite, "_filesystem", return_value="ext4"))
        key = InstallKey(Partition("host", "fixture", "local", "user"), "editor", "amd64")
        intent = Intent("op", "user", "update", TargetStamp(key, "1", "archive"))
        effect = Effect(EffectKind.PACKAGE, "editor", "2")
        self.plan = Plan(intent, "review", "commit-2", (effect,), (),
                         Enforcement.NATIVE_GUARD, 100)
        self.review = ReviewStep(ApprovedPlan(self.plan, "private-session", 10), "fixture")

    def interrupt(self):
        with closing(sqlite.open_state(initialize=True)) as db:
            journal = SQLiteJournal(db)
            journal.save_review((self.review,), approved_utc=datetime.now(UTC))
            step, = journal.load_unfinished()
            journal.advance(step, Phase.REVIEWED, Transition(Phase.DISPATCH_PENDING))
        self.assertFalse(recover_state({}))

    def test_read_is_private_and_cannot_modify_state(self):
        self.assertEqual(load_activity(), ())
        self.assertFalse(sqlite.state_path().exists())
        self.interrupt()
        entry, = load_activity()
        self.assertEqual(entry.phase, Phase.UNRESOLVED)
        self.assertEqual(entry.target, "editor")
        self.assertNotIn("private-session", repr(entry))
        with closing(sqlite.open_state(read_only=True)) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM target")
        self.assertEqual(load_activity(), (entry,))
        sqlite.state_path().unlink()
        with self.assertRaises(sqlite.StateUnavailable):
            load_activity()

    def test_pending_operation_survives_history_limit(self):
        self.interrupt()
        with closing(sqlite.open_state()) as db:
            journal = SQLiteJournal(db)
            for index in range(51):
                intent = replace(self.plan.intent, operation_id=f"closed-{index}")
                plan = replace(self.plan, intent=intent)
                review = ReviewStep(ApprovedPlan(plan, "session", 10), "fixture")
                journal.save_review((review,), approved_utc=datetime.now(UTC))
                step = next(row for row in journal.load_unfinished() if row.phase is Phase.REVIEWED)
                journal.advance(step, step.phase, Transition(
                    Phase.CLOSED, result=Terminal(Outcome.SKIPPED),
                    verification=Verification.NOT_STARTED))
        entries = load_activity()
        self.assertEqual(len(entries), 51)
        self.assertEqual(entries[0].phase, Phase.UNRESOLVED)
        self.assertTrue(all(item.outcome is Outcome.SKIPPED for item in entries[1:]))

    @unittest.skipUnless(os.getenv("APPDESK_GUI_TESTS") == "1", "requires GTK")
    def test_dismiss_reopen_and_retry(self):
        from appdesk.presentation.main_window import GLib, MainWindow
        from appdesk.infrastructure.persistence.preferences import Preferences

        class Reader:
            def correlate(self, step):
                return Correlation(step.operation_id, step.step_no, step.binding,
                                   step.target, Terminal(Outcome.SUCCESS, restart_required=True))

            def verify(self, step, result):
                return True

        self.interrupt()
        window = MainWindow(self.app, Preferences(), activity_read=load_activity,
                            activity_retry=lambda: recover_state({"fixture": Reader()}))
        self.addCleanup(window.destroy)
        window.present()
        activity = window.activity

        def wait():
            loop = GLib.MainLoop()
            def check():
                if not activity.busy:
                    loop.quit()
                    return False
                return True
            tick = GLib.timeout_add(10, check)
            timer = GLib.timeout_add(3000, loop.quit)
            loop.run()
            for source in (tick, timer):
                if GLib.MainContext.default().find_source_by_id(source):
                    GLib.source_remove(source)
            self.assertFalse(activity.busy)

        wait()
        self.assertIsNotNone(activity.toast)
        with change_session() as gate:
            self.assertTrue(gate.try_acquire("held"))
            activity.toast.dismiss()
            window.activity_action.activate(None)
            wait()
            self.assertTrue(gate.holds("held"))
            self.assertTrue(activity.button.get_visible())
            self.assertEqual(activity.entries[0].phase, Phase.UNRESOLVED)
            activity.button.emit("clicked")
            wait()
            self.assertIn("incomplete", activity.status.get_text())
            self.assertTrue(gate.holds("held"))
        activity.button.emit("clicked")
        wait()
        self.assertEqual(activity.entries[0].outcome, Outcome.SUCCESS)
        self.assertTrue(activity.entries[0].restart_required)
        self.assertFalse(activity.button.get_visible())
        self.assertEqual(load_activity(), activity.entries)
        activity.dialog.force_close()
