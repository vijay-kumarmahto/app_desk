from contextlib import closing
from dataclasses import replace
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.application.operations.coordinator import Coordinator
from appdesk.application.operations.reservations import ChangeGate, Decision
from appdesk.application.ports.persistence import Phase
from appdesk.bootstrap import change_session
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import (
    Block, Effect, EffectKind, Enforcement, Intent, Observation, Outcome,
    Plan, Receipt, Rejected, Terminal, Uncertain,
)
from appdesk.domain.protection import EffectEvidence, ScopeGuarantee
from appdesk.domain.software import Metadata
from appdesk.infrastructure.persistence import sqlite
from appdesk.infrastructure.persistence.journal import SQLiteJournal


class FakeWriter:
    def __init__(self, plan, reader):
        self.resolved = plan
        self.reader = reader
        self.calls = []
        self.effects = 0
        self.reply = Receipt("op", "fixture", "job-1")
        self.result = Terminal(Outcome.SUCCESS)
        self.observed = []

    def plan(self, intent):
        return self.resolved

    def apply(self, approved):
        self.calls.append(self.reader.load_unfinished())
        if isinstance(self.reply, Rejected):
            return self.reply
        self.effects += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def observe(self, receipt):
        self.observed.append(self.reader.load_unfinished())
        return Observation(receipt, self.result)


class CoordinatorTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(root / "state"),
                                     XDG_CONFIG_HOME=str(root / "config"),
                                     XDG_RUNTIME_DIR=str(root)))
        self.enterContext(patch.object(sqlite, "_filesystem", return_value="ext4"))
        self.db = self.enterContext(closing(sqlite.open_state(initialize=True)))
        self.journal = SQLiteJournal(self.db)
        reader = SQLiteJournal(self.enterContext(closing(sqlite.open_state())))
        self.gate = self.enterContext(change_session())
        key = InstallKey(Partition("host", "fixture", "local", "user"), "editor", "amd64")
        self.intent = Intent("op", "user", "update", TargetStamp(key, "1", "archive"))
        effect = Effect(EffectKind.PACKAGE, "editor", "2")
        self.plan = Plan(self.intent, "r1", "commit-2", (effect,), (),
                         Enforcement.NATIVE_GUARD, 50)
        self.writer = FakeWriter(self.plan, reader)
        self.evidence = {effect: EffectEvidence(key, Metadata(), False)}
        self.verified = []
        self.invalidated = []

        def verify(plan, result):
            self.verified.append(reader.load_unfinished())
            return self.writer.effects == 1

        self.coordinator = Coordinator(
            self.writer, self.journal, self.gate, binding="fixture",
            assess=lambda plan: (ScopeGuarantee.EXACT, self.evidence),
            authorize=lambda approval: True, verify=verify,
            invalidate=self.invalidated.append, clock=lambda: 10)

    def submit(self):
        return self.coordinator.run(self.intent, lambda plan: True)

    def stored(self):
        return self.db.execute("SELECT phase, outcome, verification FROM step "
                               "JOIN target USING(operation_id, step_no)").fetchall()

    def test_commits_visible_to_separate_connection_before_each_call(self):
        self.assertEqual(self.submit(), Terminal(Outcome.SUCCESS))
        pending, = self.writer.calls[0]
        self.assertEqual(pending.phase, Phase.DISPATCH_PENDING)
        accepted, = self.writer.observed[0]
        self.assertEqual(accepted.phase, Phase.ACCEPTED)
        self.assertEqual(accepted.receipt, self.writer.reply)
        self.assertEqual(self.verified[0][0].phase, Phase.RECONCILING)
        self.assertEqual(self.stored(), [("closed", "success", "verified")])
        self.assertEqual(self.invalidated, [self.intent])
        self.assertEqual(self.submit().decision, Decision.DUPLICATE)
        self.assertEqual(len(self.writer.calls), 1)
        self.assertTrue(self.gate.try_acquire("next"))

    def test_review_without_confirmation_creates_no_intent(self):
        self.assertEqual(self.coordinator.review(self.intent), self.plan)
        self.assertEqual(self.stored(), [])
        self.assertFalse(self.writer.calls)
        self.assertFalse(self.gate.holds("op"))

    def test_dialog_confirmation_cannot_authorize_a_replacement_plan(self):
        reviewed = self.coordinator.review(self.intent)
        self.writer.resolved = replace(self.plan, revision="r2")
        self.assertIsInstance(self.coordinator.run_reviewed(reviewed), Rejected)
        self.assertEqual(self.stored(), [])
        self.assertFalse(self.writer.calls)

    def test_dialog_confirmation_runs_exact_review(self):
        reviewed = self.coordinator.review(self.intent)
        self.assertEqual(self.coordinator.run_reviewed(reviewed), Terminal(Outcome.SUCCESS))
        self.assertEqual(len(self.writer.calls), 1)

    def test_decline_and_protection_do_not_write(self):
        self.assertIsInstance(self.coordinator.run(self.intent, lambda plan: False), Rejected)
        self.evidence.clear()
        self.assertIsInstance(self.submit(), Block)
        self.assertEqual(self.stored(), [])
        self.assertFalse(self.writer.calls)
        self.assertEqual(self.writer.effects, 0)

    def test_denied_authorization(self):
        self.coordinator.authorize = lambda approval: False
        self.assertIsInstance(self.submit(), Rejected)
        self.assertEqual(self.stored(), [("closed", "skipped", "not_started")])
        self.assertEqual(self.writer.calls, [])
        self.assertTrue(self.gate.try_acquire("next"))

    def test_change_during_authorization_requires_review(self):
        def authorize(approval):
            self.writer.resolved = replace(self.plan, revision="r2")
            return True

        self.coordinator.authorize = authorize
        self.assertIsInstance(self.submit(), Rejected)
        self.assertFalse(self.writer.calls)

    def test_expiry_during_pending_commit(self):
        self.coordinator.clock = iter((10, 15, 20, 50)).__next__
        self.assertIsInstance(self.submit(), Rejected)
        self.assertFalse(self.writer.calls)
        self.assertEqual(self.stored(), [("closed", "failed", "rejected")])

    def test_ownership_lost_during_authorization(self):
        def authorize(approval):
            self.gate.release("op")
            return True

        self.coordinator.authorize = authorize
        self.assertIsInstance(self.submit(), Rejected)
        self.assertFalse(self.writer.calls)
        self.assertEqual(self.stored(), [("closed", "skipped", "not_started")])

    def test_unfinished_work_blocks_new_session(self):
        self.writer.reply = Uncertain("reply lost")
        self.assertIsInstance(self.submit(), Uncertain)
        self.coordinator.gate = ChangeGate(lambda: True)
        self.assertIsInstance(self.submit(), Block)
        self.assertEqual(len(self.writer.calls), 1)
        self.assertEqual(self.stored(), [("unresolved", None, None)])

    def test_provider_rejection_proves_no_effects(self):
        self.writer.reply = Rejected("not permitted")
        self.assertEqual(self.submit(), self.writer.reply)
        self.assertEqual(self.writer.effects, 0)
        self.assertFalse(self.writer.observed)
        self.assertEqual(self.stored(), [("closed", "failed", "rejected")])

    def test_lost_reply_does_not_replay(self):
        self.writer.reply = TimeoutError("private details")
        self.assertIsInstance(self.submit(), Uncertain)
        self.assertEqual(self.stored(), [("unresolved", None, None)])
        self.assertEqual(self.submit().decision, Decision.DUPLICATE)
        self.assertEqual(self.gate.try_acquire("another").decision, Decision.BUSY)
        self.assertEqual(self.writer.effects, 1)
        self.assertEqual(len(self.writer.calls), 1)
        self.assertNotIn("private details", "".join(self.db.iterdump()))

    def test_running_receipt_only_polls(self):
        self.writer.result = None
        self.assertEqual(self.submit(), self.writer.reply)
        self.assertTrue(self.gate.holds("op"))
        self.writer.result = Terminal(Outcome.SUCCESS)
        self.assertEqual(self.coordinator.poll(), self.writer.result)
        self.assertEqual(len(self.writer.observed), 2)
        self.assertEqual(len(self.writer.calls), 1)
        with self.assertRaises(ValueError):
            self.coordinator.poll()

    def test_sync_result_without_postcondition_stays_unresolved(self):
        self.writer.reply = Terminal(Outcome.SUCCESS)
        self.coordinator.verify = lambda plan, terminal: False
        self.assertIsInstance(self.submit(), Uncertain)
        self.assertFalse(self.writer.observed)
        self.assertTrue(self.gate.holds("op"))
        self.assertEqual(self.stored(), [("unresolved", None, None)])

    def test_pending_storage_failure_never_submits(self):
        self.db.execute("""CREATE TEMP TRIGGER fail BEFORE UPDATE ON step
                           BEGIN SELECT RAISE(ABORT, 'failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.submit()
        self.assertFalse(self.writer.calls)
        self.assertEqual(self.stored(), [("reviewed", None, None)])

    def test_failed_receipt_commit_retains_handle_and_pauses(self):
        self.db.execute("""CREATE TEMP TRIGGER fail BEFORE UPDATE ON step
                           WHEN NEW.phase='accepted' BEGIN SELECT RAISE(ABORT, 'failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.submit()
        self.assertEqual(self.coordinator.pending_receipt, self.writer.reply)
        self.assertTrue(self.gate.holds("op"))
        self.assertEqual(self.stored(), [("dispatch_pending", None, None)])
        self.assertEqual(self.submit().decision, Decision.DUPLICATE)
        self.assertEqual(len(self.writer.calls), 1)
