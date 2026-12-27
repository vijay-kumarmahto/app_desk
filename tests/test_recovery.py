from contextlib import closing
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.application.operations.coordinator import Coordinator
from appdesk.application.ports.transactions import Correlation
from appdesk.bootstrap import change_session, recover_state
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import (
    Effect, EffectKind, Enforcement, Intent, Observation, Outcome, Plan,
    Receipt, Rejected, Terminal,
)
from appdesk.domain.protection import EffectEvidence, ScopeGuarantee
from appdesk.domain.software import Metadata
from appdesk.infrastructure.linux.authorization import (
    Peer, PolicyDecision, Resolution, SimulatedAuthorizationService,
)
from appdesk.infrastructure.persistence import sqlite
from appdesk.infrastructure.persistence.journal import SQLiteJournal


KEY = InstallKey(Partition("host", "fixture", "local", "user"), "editor", "amd64")
INTENT = Intent("op", "user", "update", TargetStamp(KEY, "1", "archive"))
EFFECT = Effect(EffectKind.PACKAGE, "editor", "2")
RECEIPT = Receipt("op", "fixture", "job-1")
SUCCESS = Terminal(Outcome.SUCCESS, restart_required=True)


def interrupt(point, calls):
    """Child process. Exit without cleanup at a real durable boundary."""
    def checkpoint(name):
        if point == name:
            os._exit(42)
        return True

    class Writer:
        def plan(self, intent):
            return Plan(intent, "review", "commit-2", (EFFECT,), (),
                        Enforcement.NATIVE_GUARD, 100)

        def apply(self, approved):
            checkpoint("before")
            with calls.open("a") as stream:
                stream.write("op\n")
            checkpoint("after")
            return RECEIPT

        def observe(self, receipt):
            checkpoint("accepted")
            return Observation(receipt, SUCCESS)

    with patch.object(sqlite, "_filesystem", return_value="ext4"), change_session() as gate:
        with closing(sqlite.open_state()) as db:
            writer = Writer()
            service = SimulatedAuthorizationService(
                writer, binding="fixture", peer=lambda: Peer("user", "host", "connection"),
                resolve=lambda op: Resolution(writer.plan(INTENT), ScopeGuarantee.EXACT,
                                              {EFFECT: EffectEvidence(KEY, Metadata(), False)}),
                policy=lambda peer, plan: PolicyDecision.ALLOW, owns=gate.holds, clock=lambda: 10)
            coordinator = Coordinator(
                service, SQLiteJournal(db), gate,
                assess=lambda plan: (ScopeGuarantee.EXACT, {EFFECT: EffectEvidence(KEY, Metadata(), False)}),
                preflight=lambda approved: checkpoint("reviewed"),
                verify=lambda plan, result: checkpoint("reconciling"),
                invalidate=lambda intent: None, clock=lambda: 10)
            coordinator.run(INTENT, lambda plan: True)


class Reader:
    def __init__(self):
        self.match = None
        self.observation = Observation(RECEIPT, SUCCESS)
        self.receipts = []
        self.checks = []
        self.matches = True

    def correlate(self, step):
        return self.match

    def observe(self, receipt):
        self.receipts.append(receipt)
        return self.observation

    def verify(self, step, result):
        self.checks.append((step.target, result))
        return self.matches


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.calls = root / "calls"
        self.calls.touch()
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(root / "state"),
                                     XDG_CONFIG_HOME=str(root / "config"),
                                     XDG_RUNTIME_DIR=str(root)))
        self.enterContext(patch.object(sqlite, "_filesystem", return_value="ext4"))
        sqlite.open_state(initialize=True).close()
        self.reader = Reader()

    def crash(self, point):
        child = subprocess.run(
            [sys.executable, "-c", "from test_recovery import interrupt, Path; "
             "import sys; interrupt(sys.argv[1], Path(sys.argv[2]))", point, self.calls],
            cwd=Path(__file__).parent, timeout=10,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")})
        self.assertEqual(child.returncode, 42)

    def restart(self):
        return recover_state({"fixture": self.reader})

    def stored(self):
        with closing(sqlite.open_state()) as db:
            return db.execute("""
                SELECT phase, outcome, verification, restart_required FROM step
                JOIN target USING(operation_id, step_no)
            """).fetchone()

    def test_reviewed_work_is_skipped_without_reusing_consent(self):
        self.crash("reviewed")
        self.assertTrue(recover_state({}))
        self.assertTrue(self.restart())
        self.assertEqual(self.stored(), ("closed", "skipped", "not_started", 0))
        self.assertEqual(self.calls.read_text(), "")

    def test_crash_before_submission_is_ambiguous_until_proven_rejected(self):
        self.crash("before")
        self.assertFalse(self.restart())
        self.assertEqual(self.stored()[0], "unresolved")
        self.reader.match = Correlation("op", 1, "fixture", INTENT.target, Rejected("not sent"))
        self.assertTrue(self.restart())
        self.assertEqual(self.stored(), ("closed", "failed", "rejected", 0))
        self.assertEqual(self.calls.read_text(), "")

    def test_after_submission_matching_version_alone_cannot_close(self):
        self.crash("after")
        self.assertEqual(self.stored()[0], "dispatch_pending")
        # Current state matches, but the native service has no correlation yet.
        self.assertFalse(self.restart())
        self.assertFalse(self.reader.checks)
        proof = Correlation("op", 1, "fixture", INTENT.target, SUCCESS)
        for wrong in (replace(proof, operation_id="other"), replace(proof, step_no=2),
                      replace(proof, binding="other"),
                      replace(proof, target=replace(INTENT.target, incarnation=2))):
            self.reader.match = wrong
            self.assertFalse(self.restart())
        self.assertFalse(self.reader.checks)
        self.reader.match = proof
        self.assertTrue(self.restart())
        self.assertTrue(self.restart())
        self.assertEqual(self.reader.checks, [(INTENT.target, SUCCESS)])
        self.assertEqual(self.stored(), ("closed", "success", "verified", 1))
        self.assertEqual(self.calls.read_text(), "op\n")

    def test_accepted_reconnects_only_to_original_binding_and_handle(self):
        self.crash("accepted")
        self.assertEqual(self.stored()[0], "accepted")
        self.assertFalse(recover_state({"other": self.reader}))
        self.assertFalse(self.reader.receipts)
        self.reader.observation = Observation(replace(RECEIPT, handle="wrong"), SUCCESS)
        self.assertFalse(self.restart())
        self.assertFalse(self.reader.checks)
        self.reader.observation = Observation(RECEIPT, SUCCESS)
        self.assertTrue(self.restart())
        self.assertEqual(self.reader.receipts, [RECEIPT, RECEIPT])
        self.assertEqual(self.calls.read_text(), "op\n")

    def test_running_job_and_provider_outage_keep_changes_paused(self):
        self.crash("accepted")
        self.reader.observation = Observation(RECEIPT)
        self.assertFalse(self.restart())
        self.assertEqual(self.stored()[0], "accepted")
        with patch.object(self.reader, "observe", side_effect=TimeoutError):
            self.assertFalse(self.restart())
        self.assertEqual(self.stored()[0], "unresolved")
        self.reader.observation = Observation(RECEIPT, Terminal(Outcome.PARTIAL))
        self.assertTrue(self.restart())
        self.assertEqual(self.stored(), ("closed", "partial", "verified", 0))
        self.assertEqual(self.calls.read_text(), "op\n")

    def test_reconciling_requires_independent_evidence(self):
        self.crash("reconciling")
        self.assertEqual(self.stored()[0], "reconciling")
        self.reader.matches = False
        self.assertFalse(self.restart())
        self.assertEqual(self.stored()[0], "unresolved")
        self.reader.matches = True
        self.assertTrue(self.restart())
        self.assertEqual(self.calls.read_text(), "op\n")

    def test_other_owner_cannot_reconcile_live_review(self):
        self.crash("reviewed")
        with change_session():
            self.assertFalse(self.restart())
            self.assertEqual(self.stored()[0], "reviewed")
        self.assertTrue(self.restart())

    def test_missing_database_is_not_reinitialized(self):
        sqlite.state_path().unlink()
        self.assertFalse(self.restart())
        self.assertFalse(sqlite.state_path().exists())
