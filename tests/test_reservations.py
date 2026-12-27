from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from appdesk.application.operations.reservations import Decision
from appdesk.bootstrap import change_session


class ReservationTest(unittest.TestCase):
    def setUp(self):
        self.runtime = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.runtime)))

    def test_duplicate_and_conflict_never_dispatch_twice(self):
        with change_session() as gate:
            self.assertTrue(gate.try_acquire("op"))
            duplicate = gate.try_acquire("op")
            self.assertFalse(duplicate)
            self.assertEqual(duplicate.decision, Decision.DUPLICATE)
            self.assertEqual(duplicate.operation_id, "op")
            busy = gate.try_acquire("other")
            self.assertFalse(busy)
            self.assertEqual(busy.decision, Decision.BUSY)
            self.assertEqual(busy.operation_id, "op")
            with self.assertRaises(ValueError):
                gate.release("other")
            gate.release("op")
            self.assertEqual(gate.try_acquire("op").decision, Decision.DUPLICATE)
            # No queued work gets the gate on release.
            self.assertTrue(gate.try_acquire("fresh"))
            with self.assertRaises(ValueError):
                gate.release("op")
            gate.release("fresh")
            with self.assertRaises(ValueError):
                gate.release("fresh")

    def test_simultaneous_clicks_share_one_owner(self):
        with change_session() as gate, ThreadPoolExecutor(max_workers=8) as pool:
            ready = Barrier(8, timeout=5)

            def click(index):
                ready.wait()
                return gate.try_acquire(str(index % 2)).decision

            decisions = list(pool.map(click, range(8)))
            self.assertEqual(decisions.count(Decision.ACQUIRED), 1)
            self.assertEqual(decisions.count(Decision.DUPLICATE), 3)
            self.assertEqual(decisions.count(Decision.BUSY), 4)

    def test_independent_process_cannot_claim_even_between_operations(self):
        script = """
from appdesk.bootstrap import change_session
with change_session() as gate:
    print(gate.try_acquire('child').decision.value)
"""
        def child():
            return subprocess.check_output(
                [sys.executable, "-c", script], text=True, timeout=5).strip()

        with change_session() as gate:
            self.assertTrue(gate.try_acquire("first"))
            self.assertEqual(child(), "read_only")
            gate.release("first")
            self.assertEqual(child(), "read_only")
        self.assertEqual(child(), "acquired")

    def test_no_automatic_promotion_or_stale_gate(self):
        with ExitStack() as owner:
            first = owner.enter_context(change_session())
            with change_session() as second:
                self.assertEqual(second.try_acquire("op").decision, Decision.READ_ONLY)
                owner.close()
                for gate in (first, second):
                    self.assertEqual(gate.try_acquire("op").decision, Decision.READ_ONLY)
                    with self.assertRaises(ValueError):
                        gate.release("op")

    def test_replaced_lock_revokes_ownership(self):
        with change_session() as gate:
            lock = self.runtime / "appdesk-changes.lock"
            lock.rename(self.runtime / "old")
            with change_session() as replacement:
                self.assertTrue(replacement.try_acquire("new"))
                self.assertEqual(gate.try_acquire("old").decision, Decision.READ_ONLY)

    def test_invalid_ids_and_exception_cleanup(self):
        with self.assertRaisesRegex(RuntimeError, "aborted"):
            with change_session() as gate:
                for invalid in ("", " ", None):
                    with self.assertRaises(ValueError):
                        gate.try_acquire(invalid)
                self.assertTrue(gate.try_acquire("op"))
                raise RuntimeError("aborted")
        with change_session() as gate:
            self.assertTrue(gate.try_acquire("next"))

    def test_unsafe_or_missing_runtime_stays_read_only(self):
        for root in ("", "relative", str(self.runtime / "missing")):
            with patch.dict(os.environ, XDG_RUNTIME_DIR=root), change_session() as gate:
                self.assertEqual(gate.try_acquire("op").decision, Decision.READ_ONLY)
        self.runtime.chmod(0o755)
        with change_session() as gate:
            self.assertFalse(gate.try_acquire("op"))
        self.runtime.chmod(0o700)
        lock = self.runtime / "appdesk-changes.lock"
        lock.symlink_to(self.runtime / "unrelated")
        with change_session() as gate:
            self.assertFalse(gate.try_acquire("op"))
        self.assertFalse(lock.exists())
