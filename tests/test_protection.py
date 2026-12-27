from dataclasses import replace
import unittest

from appdesk.application.operations.planning import prepare_review
from appdesk.domain.identity import InstallKey, Partition, TargetStamp
from appdesk.domain.operations import Block, Effect, EffectKind, Enforcement, Intent, Plan
from appdesk.domain.protection import EffectEvidence, ScopeGuarantee
from appdesk.domain.software import Metadata


class ProtectionTest(unittest.TestCase):
    def setUp(self):
        key = InstallKey(Partition("host", "dpkg", "system", "system"), "editor", "amd64")
        self.intent = Intent("op", "user", "update", TargetStamp(key, "1", "archive"))
        self.update = Effect(EffectKind.PACKAGE, "editor", "2")
        self.dependency = Effect(EffectKind.DEPENDENCY, "library", "2")
        self.plan = Plan(self.intent, "1", "content", (self.update, self.dependency),
                         ("admin",), Enforcement.NATIVE_GUARD, 100)
        self.clear = EffectEvidence(key, Metadata(), essential=False)
        self.evidence = {
            self.update: self.clear,
            self.dependency: replace(self.clear, installation=replace(key, native_instance="library")),
        }

    def review(self, plan, scope=ScopeGuarantee.EXACT):
        return prepare_review(self.intent, plan, scope=scope, evidence=self.evidence)

    def test_exact_update_and_provider_refusal(self):
        self.assertIs(self.review(self.plan), self.plan)
        refused = Block("resolver unavailable")
        self.assertIs(self.review(refused), refused)
        changed = replace(self.intent, actor="other")
        self.assertIsInstance(self.review(replace(self.plan, intent=changed)), Block)

    def test_added_essential_and_ordinary_removals(self):
        removal = Effect(EffectKind.REMOVAL, "base", "remove")
        plan = replace(self.plan, effects=self.plan.effects + (removal,))
        self.evidence[removal] = replace(self.clear, essential=True)
        self.assertIn("Essential", self.review(plan).reason)
        self.evidence[removal] = self.clear
        self.assertIn("Unexpected removal", self.review(plan).reason)

    def test_uninstall_only_the_selected_copy(self):
        self.intent = replace(self.intent, action="uninstall")
        removal = Effect(EffectKind.REMOVAL, "editor", "remove")
        self.evidence[removal] = self.clear
        plan = replace(self.plan, intent=self.intent, effects=(removal,))
        self.assertIs(self.review(plan), plan)
        other = replace(removal, resource="other")
        self.evidence[other] = self.clear
        for effects in ((other,), (removal, other), (removal, removal)):
            self.assertIsInstance(self.review(replace(plan, effects=effects)), Block)

    def test_forced_upgrade_and_preview(self):
        for scope in (ScopeGuarantee.FULL_UPGRADE, ScopeGuarantee.UNKNOWN):
            self.assertIsInstance(self.review(self.plan, scope), Block)
        preview = replace(self.plan, enforcement=Enforcement.PREVIEW_ONLY)
        self.assertIsInstance(self.review(preview), Block)
        extra = replace(self.update, resource="other")
        self.evidence[extra] = self.clear
        self.assertIsInstance(self.review(replace(
            self.plan, effects=self.plan.effects + (extra,))), Block)

    def test_protection_checks_every_effect(self):
        for effect in self.plan.effects:
            self.evidence[effect] = replace(self.clear, metadata=Metadata(protection="held"))
            self.assertIn("held", self.review(self.plan).reason)
            self.evidence[effect] = replace(self.clear, essential=None)
            self.assertIsInstance(self.review(self.plan), Block)
            del self.evidence[effect]
            self.assertIsInstance(self.review(self.plan), Block)
            self.evidence[effect] = self.clear

    def test_unrelated_dependency_evidence(self):
        self.evidence[self.dependency] = self.clear
        self.assertIn("Unmatched dependency", self.review(self.plan).reason)

    def test_same_name_different_architecture(self):
        other = replace(self.intent.target.key, architecture="arm64")
        self.evidence[self.update] = replace(self.clear, installation=other)
        self.assertIn("Different installation", self.review(self.plan).reason)

    def test_optional_cleanup_requires_exclusive_ownership(self):
        data = Effect(EffectKind.DATA, "profile", "delete")
        plan = replace(self.plan, optional_data=(data,))
        for owner in (False, None):
            self.evidence[data] = replace(self.clear, exclusive_owner=owner)
            self.assertIsInstance(self.review(plan), Block)
        self.evidence[data] = replace(self.clear, exclusive_owner=True)
        self.assertIs(self.review(plan), plan)
