from dataclasses import FrozenInstanceError, replace
import unittest

from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.matching import (
    IdentityEvidence,
    MappingIndex,
    MappingProvenance,
    MappingRevocation,
    MatchEvidence,
    MatchKind,
    UpstreamMapping,
)
from appdesk.domain.software import InstallationState
from test_inventory_filters import item


class MatchingTest(unittest.TestCase):
    def setUp(self):
        self.provenance = MappingProvenance("curated-upstream", "review:2026-12-27/editor")
        self.mapping = UpstreamMapping(
            "dpkg", "editor", "org.example.Editor", self.provenance, 3,
        )
        self.snap_mapping = UpstreamMapping(
            "snapd", "editor", "org.example.Editor", self.provenance, 3,
        )
        self.dpkg = item("editor")
        self.snap = replace(
            item("editor", "snapd", "system", "Application", "snap"),
            name="Editor",
        )
        other_root = Partition("host", "dpkg", "secondary-root", "system")
        self.second_dpkg = replace(
            self.dpkg, key=replace(self.dpkg.key, partition=other_root),
        )

    def test_mapping_validates_provenance_version_and_revocation_audit(self):
        self.assertTrue(self.mapping.is_active)
        self.assertEqual(self.mapping.provenance, self.provenance)
        self.assertEqual(self.mapping.review_version, 3)
        revoked = self.mapping.revoke("upstream split", 4)
        self.assertFalse(revoked.is_active)
        self.assertEqual(revoked.revocation, MappingRevocation("upstream split", 4))
        with self.assertRaises(FrozenInstanceError):
            self.mapping.upstream_id = "other"
        for change in (
            {"provider": " "}, {"native_id": ""}, {"upstream_id": "\t"},
            {"review_version": 0}, {"review_version": True},
            {"provenance": "unreviewed"}, {"revocation": "revoked"},
        ):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                replace(self.mapping, **change)
        for change in ({"source": " "}, {"reference": ""}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.provenance, **change)
        for change in ({"reason": ""}, {"review_version": 0}, {"review_version": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(revoked.revocation, **change)
        with self.assertRaises(ValueError):
            self.mapping.revoke("too old", 2)
        with self.assertRaises(ValueError):
            replace(self.mapping, revocation=MappingRevocation("too old", 2))
        with self.assertRaises(ValueError):
            revoked.revoke("again", 5)

    def test_conflicting_mapping_for_one_native_identity_is_rejected(self):
        duplicate = replace(self.mapping, upstream_id="org.example.Other")
        with self.assertRaises(ValueError):
            MappingIndex((self.mapping, duplicate))
        with self.assertRaises(TypeError):
            MappingIndex(("not a mapping",))
        with self.assertRaises(ValueError):
            MappingIndex().lookup(" ", "editor")
        with self.assertRaises(ValueError):
            MappingIndex().lookup("dpkg", "")

    def test_stable_upstream_identity_confirms_across_roots_and_providers(self):
        first = replace(self.dpkg, app_key="org.example.Editor")
        second = replace(self.snap, app_key="org.example.Editor")
        index = MappingIndex()
        evidence = index.compare(first, second)
        self.assertIsNotNone(evidence)
        self.assertEqual(evidence.kind, MatchKind.CONFIRMED)
        self.assertEqual(evidence.upstream_id, "org.example.Editor")
        self.assertEqual(evidence.reasons, ("matching stable upstream identity",))
        self.assertEqual(evidence.mappings, ())
        self.assertEqual(index.identity(first).upstream_id, "org.example.Editor")
        self.assertIsNone(index.compare(first, first))
        self.assertIsNone(index.compare(replace(first, name="Different", app_key="other"), second))
        self.assertEqual(index.identity(first), IdentityEvidence("org.example.Editor"))

    def test_reviewed_mapping_confirms_with_provenance_and_version(self):
        index = MappingIndex((self.mapping, self.snap_mapping))
        evidence = index.compare(self.dpkg, self.snap)
        self.assertIsNotNone(evidence)
        self.assertEqual(evidence.kind, MatchKind.CONFIRMED)
        self.assertEqual(evidence.upstream_id, "org.example.Editor")
        self.assertEqual(evidence.reasons, ("matching reviewed upstream mapping",))
        self.assertEqual(evidence.mappings, (self.mapping, self.snap_mapping))
        self.assertEqual(evidence.mappings[0].provenance, self.provenance)
        self.assertEqual(evidence.mappings[0].review_version, 3)
        fixed = MappingIndex((self.mapping,))
        self.assertEqual(fixed.identity(self.snap), IdentityEvidence())
        confirmed = fixed.compare(self.dpkg, self.second_dpkg)
        self.assertEqual(confirmed.kind, MatchKind.CONFIRMED)
        self.assertEqual(confirmed.mappings, (self.mapping, self.mapping))

    def test_same_name_fork_remains_possible_but_not_confirmed(self):
        fork_a = replace(self.dpkg, name="Fork Editor", app_key="org.example.ForkA")
        fork_b = replace(self.snap, name="fork editor", app_key="org.example.ForkB")
        index = MappingIndex()
        evidence = index.compare(fork_a, fork_b)
        self.assertEqual(evidence.kind, MatchKind.POSSIBLE)
        self.assertIsNone(evidence.upstream_id)
        self.assertIn("same display name", evidence.reasons)
        self.assertIn("different stable upstream identities", evidence.reasons)
        unknown = replace(self.snap, name="Fork Editor")
        evidence = index.compare(fork_a, unknown)
        self.assertEqual(evidence.kind, MatchKind.POSSIBLE)
        self.assertIn("no confirmed upstream identity", evidence.reasons)
        renamed = replace(fork_b, name="Different Editor")
        self.assertIsNone(index.compare(fork_a, renamed))

    def test_unicode_and_case_differences_only_produce_possible_match(self):
        a = replace(self.dpkg, name="Éditeur")
        b = replace(self.snap, name="  e\u0301DITEUR ")
        evidence = MappingIndex().compare(a, b)
        self.assertEqual(evidence.kind, MatchKind.POSSIBLE)
        self.assertEqual(evidence.reasons,
                         ("same display name", "no confirmed upstream identity"))

    def test_revoking_a_mapping_removes_confirmation(self):
        before = MappingIndex((self.mapping, self.snap_mapping))
        self.assertEqual(before.compare(self.dpkg, self.snap).kind, MatchKind.CONFIRMED)
        revoked = self.snap_mapping.revoke("upstream split", 4)
        after = MappingIndex((self.mapping, revoked))
        self.assertEqual(after.lookup("snapd", "editor"), revoked)
        evidence = after.compare(self.dpkg, self.snap)
        self.assertEqual(evidence.kind, MatchKind.POSSIBLE)
        self.assertIsNone(evidence.upstream_id)
        self.assertIn("revoked upstream mapping cannot confirm the copies", evidence.reasons)
        self.assertEqual(revoked.revocation, MappingRevocation("upstream split", 4))
        self.assertIn(revoked, evidence.mappings)
        renamed = replace(self.snap, name="Different name")
        self.assertIsNone(after.compare(self.dpkg, renamed))
        identity = after.identity(self.snap)
        self.assertFalse(identity.confirmed)
        self.assertEqual(identity.revoked_mapping, revoked)

    def test_inactive_and_unverified_rows_do_not_match(self):
        index = MappingIndex((self.mapping, self.snap_mapping))
        for change in (
            {"state": InstallationState.RESIDUAL},
            {"state": InstallationState.CANDIDATE, "verified": False},
            {"verified": False},
        ):
            with self.subTest(change=change):
                row = replace(self.snap, **change)
                self.assertIsNone(index.compare(self.dpkg, row))

    def test_identity_and_match_evidence_enforce_invariants(self):
        with self.assertRaises(ValueError):
            IdentityEvidence(upstream_id=" ")
        with self.assertRaises(ValueError):
            IdentityEvidence(upstream_id="org.example.Editor",
                             mapping=self.mapping, revoked_mapping=self.mapping.revoke("x", 3))
        with self.assertRaises(ValueError):
            IdentityEvidence(upstream_id="org.example.Other", mapping=self.mapping)
        with self.assertRaises(ValueError):
            IdentityEvidence(upstream_id="org.example.Editor", revoked_mapping=self.mapping.revoke("x", 3))
        with self.assertRaises(TypeError):
            MatchEvidence("confirmed", self.dpkg.key, self.snap.key, "x", ("reason",))
        with self.assertRaises(ValueError):
            MatchEvidence(MatchKind.CONFIRMED, self.dpkg.key, self.dpkg.key,
                          "org.example.Editor", ("reason",))
        with self.assertRaises(ValueError):
            MatchEvidence(MatchKind.CONFIRMED, self.dpkg.key, self.snap.key, None, ("reason",))
        with self.assertRaises(ValueError):
            MatchEvidence(MatchKind.POSSIBLE, self.dpkg.key, self.snap.key,
                          "org.example.Editor", ("reason",))
        with self.assertRaises(ValueError):
            MatchEvidence(MatchKind.POSSIBLE, self.dpkg.key, self.snap.key, None, ())
        with self.assertRaises(TypeError):
            MatchEvidence(MatchKind.POSSIBLE, self.dpkg.key, self.snap.key, None, ("reason",),
                          ["not a tuple"])
        with self.assertRaises(TypeError):
            MappingIndex().compare(self.dpkg, "not an installation")
