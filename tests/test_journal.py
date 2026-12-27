from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.application.ports.persistence import (
    JournalConflict, Phase, ReviewStep, Transition, Verification,
)
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import (
    ApprovedPlan, Effect, EffectKind, Enforcement, Intent, Outcome, Plan, Receipt, Terminal,
)
from appdesk.infrastructure.persistence import sqlite
from appdesk.infrastructure.persistence.journal import SQLiteJournal


class JournalTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(root / "state"),
                                     XDG_CONFIG_HOME=str(root / "config")))
        self.enterContext(patch.object(sqlite, "_filesystem", return_value="ext4"))
        self.db = self.enterContext(closing(sqlite.open_state(initialize=True)))
        self.journal = SQLiteJournal(self.db)
        key = InstallKey(Partition("host", "flatpak", "local", "uid-1"), "editor", "amd64")
        self.intent = Intent("op", "uid-1", "uninstall", TargetStamp(key, "1", "archive"))
        self.effect = Effect(EffectKind.REMOVAL, "editor", "remove")
        self.plan = Plan(self.intent, "review-1", "commit-1", (self.effect,),
                         ("password=private-value",), Enforcement.NATIVE_GUARD, 50)
        self.review = self.step(self.plan)
        self.receipt = Receipt("op", "provider", "job-1")

    def step(self, plan):
        return ReviewStep(ApprovedPlan(plan, "secret-session", 10), "provider")

    def save(self, *steps):
        self.journal.save_review(steps or (self.review,), approved_utc=datetime.now(UTC))

    def advance(self, phase, **kwargs):
        current = self.journal.load_unfinished()[0]
        self.journal.advance(current, current.phase, Transition(phase, **kwargs))

    def test_ordered_manifest_and_atomic_close(self):
        data = Effect(EffectKind.DATA, "profile", "delete")
        cleanup = replace(self.plan, intent=replace(self.intent, action="cleanup"), effects=(data,))
        self.save(self.review, self.step(cleanup))
        first, second = self.journal.load_unfinished()
        self.assertEqual((first.step_no, second.step_no), (1, 2))
        self.assertEqual(first.target, self.intent.target)
        self.assertEqual(second.effects, (data,))
        with self.assertRaises(JournalConflict):
            self.journal.advance(second, Phase.REVIEWED, Transition(Phase.DISPATCH_PENDING))
        self.advance(Phase.DISPATCH_PENDING)
        self.advance(Phase.ACCEPTED, receipt=self.receipt)
        with closing(sqlite.open_state()) as reopened:
            accepted, pending = SQLiteJournal(reopened).load_unfinished()
            self.assertEqual(accepted.receipt, self.receipt)
            self.assertEqual(pending, second)
        self.advance(Phase.RECONCILING)
        self.advance(Phase.CLOSED, result=Terminal(Outcome.SUCCESS, restart_required=True),
                     verification=Verification.VERIFIED)
        self.assertEqual(self.journal.load_unfinished(), (second,))
        self.assertEqual(self.db.execute("""
            SELECT phase, outcome, result, verification, restart_required FROM step
            JOIN target USING(operation_id, step_no) WHERE step_no=1
        """).fetchone(), ("closed", "success", "success", "verified", 1))
        self.advance(Phase.DISPATCH_PENDING)

    def test_duplicate_illegal_and_stale_transitions(self):
        self.save()
        first, = self.journal.load_unfinished()
        with self.assertRaises(JournalConflict):
            self.advance(Phase.ACCEPTED, receipt=self.receipt)
        self.advance(Phase.DISPATCH_PENDING)
        with self.assertRaises(JournalConflict):
            self.journal.advance(first, Phase.REVIEWED, Transition(Phase.DISPATCH_PENDING))
        with self.assertRaises(JournalConflict):
            self.advance(Phase.ACCEPTED, receipt=replace(self.receipt, operation_id="other"))
        self.advance(Phase.UNRESOLVED)
        old, = self.journal.load_unfinished()
        with self.assertRaises(JournalConflict):
            self.advance(Phase.DISPATCH_PENDING)
        self.advance(Phase.RECONCILING)
        self.advance(Phase.UNRESOLVED)
        with self.assertRaises(JournalConflict):
            self.journal.advance(old, Phase.UNRESOLVED, Transition(Phase.RECONCILING))

    def test_disk_full_during_second_step_rolls_back_every_row(self):
        pages = self.db.execute("PRAGMA page_count").fetchone()[0]
        self.db.execute(f"PRAGMA max_page_count={pages + 1}")
        large = self.step(replace(self.plan, effects=(self.effect,) * 1000))
        trace = []
        self.db.set_trace_callback(trace.append)
        with self.assertRaises(sqlite3.OperationalError) as failure:
            self.save(self.review, large)
        self.assertEqual(failure.exception.sqlite_errorcode, sqlite3.SQLITE_FULL)
        self.assertTrue(any("INSERT INTO target" in sql for sql in trace))
        self.assertFalse(self.db.in_transaction)
        for table in ("step", "target"):
            self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table}").fetchone(), (0,))

    def test_failure_updating_target_cannot_close_step(self):
        self.save()
        self.db.execute("""CREATE TEMP TRIGGER fail BEFORE UPDATE ON target
                           BEGIN SELECT RAISE(ABORT, 'failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.advance(Phase.CLOSED, result=Terminal(Outcome.SKIPPED),
                         verification=Verification.NOT_STARTED)
        self.assertEqual(self.journal.load_unfinished()[0].phase, Phase.REVIEWED)

    def test_no_session_credentials_commands_or_diagnostics(self):
        for value in ("password=private-value", "https://user:pass@example.org", "rm -rf /"):
            with self.assertRaises(ValueError):
                self.save(self.review, self.step(replace(self.plan, content_id=value)))
        self.save()
        self.advance(Phase.DISPATCH_PENDING)
        with self.assertRaises(ValueError):
            self.advance(Phase.ACCEPTED, receipt=replace(self.receipt, handle="token=hidden"))
        raw = sqlite.state_path().read_bytes()
        for secret in (b"secret-session", b"private-value", b"user:pass", b"hidden", b"rm -rf"):
            self.assertNotIn(secret, raw)

    def test_missing_target_blocks_reopen(self):
        self.save()
        with self.db:
            self.db.execute("DELETE FROM target")
        with self.assertRaises(sqlite.StateUnavailable):
            sqlite.open_state()

    def test_duplicate_operation_and_premature_success(self):
        self.save()
        with self.assertRaises(sqlite3.IntegrityError):
            self.save()
        self.advance(Phase.DISPATCH_PENDING)
        with self.assertRaises(JournalConflict):
            self.advance(Phase.CLOSED, result=Terminal(Outcome.SUCCESS),
                         verification=Verification.VERIFIED)
        self.advance(Phase.CLOSED, result=Terminal(Outcome.FAILED),
                     verification=Verification.REJECTED)
        self.assertEqual(self.journal.load_unfinished(), ())

    def test_v1_upgrade_preserves_identity(self):
        self.db.execute("DROP TABLE target")
        self.db.execute("DROP TABLE step")
        self.db.execute("PRAGMA user_version=1")
        with closing(sqlite.open_state()) as upgraded:
            self.assertEqual(SQLiteJournal(upgraded).load_unfinished(), ())
        self.assertTrue(sqlite.state_path().with_suffix(".v1.bak").exists())
