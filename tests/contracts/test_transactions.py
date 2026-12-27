from dataclasses import FrozenInstanceError, replace
import unittest

from appdesk.application.ports.transactions import CancellationPort, TransactionPort
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import (
    ApprovedPlan, CancelRequestResult, Effect, EffectKind, Enforcement, Intent,
    Observation, Outcome, Plan, Receipt, Rejected, Terminal, Uncertain,
)


class TransactionTest(unittest.TestCase):
    def setUp(self):
        self.root = Partition("host", "flatpak", "user", "uid-1")
        self.target = TargetStamp(InstallKey(self.root, "editor", "amd64"), "1", "remote")
        self.intent = Intent("op", "uid-1", "update", self.target)
        self.effect = Effect(EffectKind.PACKAGE, "editor", "2")
        self.plan = Plan(self.intent, "review-1", "commit-2", (self.effect,),
                         ("update",), Enforcement.NATIVE_GUARD, 50)
        self.approval = ApprovedPlan(self.plan, "session", 10)

    def valid(self, plan):
        return self.approval.valid_for(plan, session_id="session", now=20)

    def test_exact_target_including_owner_and_environment(self):
        self.assertTrue(self.valid(replace(self.plan)))
        self.assertEqual(self.intent.environment, "host")
        for target in (
            replace(self.target, origin="other"),
            replace(self.target, revision="2"),
            replace(self.target, incarnation=2),
            replace(self.target, lifecycle_token="new"),
            *(replace(self.target, key=replace(self.target.key, partition=root))
              for root in (replace(self.root, scope_owner="uid-2"),
                           replace(self.root, environment="guest"))),
        ):
            with self.subTest(target=target):
                self.assertFalse(self.valid(replace(self.plan, intent=replace(
                    self.intent, target=target))))

    def test_material_changes_require_new_review(self):
        for change in (
            dict(revision="review-2"), dict(content_id="other"), dict(expires_at=60),
            dict(expires_at=40), dict(authorization=()),
            dict(enforcement=Enforcement.PREVIEW_ONLY),
            dict(intent=replace(self.intent, actor="uid-2")),
            dict(intent=replace(self.intent, action="remove")),
            dict(intent=replace(self.intent, operation_id="other")),
            dict(optional_data=(Effect(EffectKind.DATA, "profile", "delete"),)),
            *(dict(effects=(self.effect, Effect(kind, "runtime", "change")))
              for kind in EffectKind),
        ):
            with self.subTest(change=change):
                self.assertFalse(self.valid(replace(self.plan, **change)))

    def test_live_monotonic_window_and_restart(self):
        for now, expected in ((9, False), (10, True), (49, True), (50, False), (51, False)):
            self.assertEqual(self.approval.valid_for(
                self.plan, session_id="session", now=now), expected)
        self.assertFalse(self.approval.valid_for(self.plan, session_id="restart", now=20))
        with self.assertRaises(ValueError):
            ApprovedPlan(self.plan, "session", 50)
        with self.assertRaises(ValueError):
            ApprovedPlan(replace(self.plan, enforcement=Enforcement.PREVIEW_ONLY), "session", 10)
        for invalid in (True, float("inf"), float("nan"), -1):
            with self.assertRaises(ValueError):
                replace(self.plan, expires_at=invalid)

    def test_frozen_single_target_review(self):
        with self.assertRaises(FrozenInstanceError):
            self.approval.plan.effects[0].change = "3"
        with self.assertRaises(TypeError):
            replace(self.plan, effects=[self.effect])
        with self.assertRaises(TypeError):
            replace(self.intent, target=(self.target,))
        with self.assertRaises(ValueError):
            replace(self.plan, optional_data=(self.effect,))

    def test_receipt_and_outcomes_are_distinct(self):
        receipt = Receipt("op", "flatpak", "native-1")
        self.assertIsNone(Observation(receipt).result)
        lost = Uncertain("lost reply")
        self.assertNotIsInstance(lost, Rejected)
        self.assertEqual(Observation(receipt, lost).result, lost)
        staged = Terminal(Outcome.SUCCESS, activation_pending=True, restart_required=True)
        self.assertTrue(Observation(receipt, staged).result.activation_pending)
        self.assertFalse(hasattr(TransactionPort, "cancel"))
        self.assertTrue(hasattr(CancellationPort, "cancel"))
        with self.assertRaises(TypeError):
            Observation(receipt, CancelRequestResult.REQUESTED)
        with self.assertRaises(ValueError):
            replace(receipt, handle="")
