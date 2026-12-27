from dataclasses import replace
import unittest

from appdesk.application.duplicates import (
    DuplicateCopy,
    DuplicateGroup,
    DuplicateReport,
    DuplicateService,
    PossibleMatch,
)
from appdesk.application.inventory import InventoryCriteria
from appdesk.domain.identity import InstallKey
from appdesk.domain.matching import MappingIndex, MappingProvenance, MatchKind, UpstreamMapping
from appdesk.domain.software import Installation, InstallationState
from test_inventory_filters import item


class DuplicatesTest(unittest.TestCase):
    def setUp(self):
        self.provenance = MappingProvenance("curated-upstream", "review:2026-12-27/editor")
        self.editor_mapping = UpstreamMapping(
            "dpkg", "editor", "org.example.Editor", self.provenance, 3,
        )
        self.snap_mapping = UpstreamMapping(
            "snapd", "editor", "org.example.Editor", self.provenance, 3,
        )
        self.service = DuplicateService(MappingIndex((self.editor_mapping, self.snap_mapping)))
        self.system = item("editor")
        self.user = replace(
            item("editor", "flatpak", "user", "Application", "flatpak"),
            app_key="org.example.Editor",
        )
        self.snap = replace(
            item("editor", "snapd", "system", "Application", "snap"),
            name="Editor",
        )

    def test_confirmed_group_includes_labeled_out_of_filter_copies(self):
        report = self.service.compare(
            [self.snap, self.user, self.system],
            InventoryCriteria(scopes={"system"}),
        )
        self.assertEqual(len(report.groups), 1)
        group = report.groups[0]
        self.assertEqual(group.kind, MatchKind.CONFIRMED)
        self.assertEqual(group.upstream_id, "org.example.Editor")
        self.assertEqual([copy.item.key for copy in group.copies],
                         sorted((self.system.key, self.user.key, self.snap.key)))
        self.assertEqual({copy.item.key: copy.in_filter for copy in group.copies}, {
            self.system.key: True, self.user.key: False, self.snap.key: True,
        })
        self.assertTrue(all(copy.running is None for copy in group.copies))
        self.assertEqual([copy.out_of_filter for copy in group.copies],
                         [False, True, False])
        self.assertEqual(group.mappings, (self.editor_mapping, self.snap_mapping))
        self.assertEqual(group.reasons, ("matching reviewed upstream mapping",))
        self.assertEqual(report.possible_matches, ())

    def test_parallel_branches_compare_as_distinct_keys(self):
        user_root = self.user.key.partition
        stable = replace(
            self.user,
            key=InstallKey(user_root, "app/org.example.Editor/x86_64/stable", "x86_64"),
            name="Editor Stable", version="1.0", app_key=None,
        )
        beta = replace(
            self.user,
            key=InstallKey(user_root, "app/org.example.Editor/x86_64/beta", "x86_64",
                           parallel_slot="beta"),
            name="Editor Beta", version="2.0", app_key=None,
        )
        mappings = MappingIndex((
            UpstreamMapping("flatpak", stable.key.native_instance,
                            "org.example.Editor", self.provenance, 2),
            UpstreamMapping("flatpak", beta.key.native_instance,
                            "org.example.Editor", self.provenance, 2),
        ))
        report = DuplicateService(mappings).compare([beta, stable])
        group, = report.groups
        self.assertEqual([copy.item.key for copy in group.copies],
                         sorted((stable.key, beta.key)))
        self.assertEqual({copy.item.version for copy in group.copies}, {"1.0", "2.0"})
        self.assertNotEqual(group.copies[0].item.key, group.copies[1].item.key)
        self.assertEqual(group.reasons, ("matching reviewed upstream mapping",))

    def test_same_name_fork_remains_possible_not_confirmed(self):
        fork_a = replace(self.system, name="Fork Editor", app_key="org.example.ForkA")
        fork_b = replace(self.snap, name="fork editor", app_key="org.example.ForkB")
        report = DuplicateService().compare(
            [fork_a, fork_b], InventoryCriteria(scopes={"system"})
        )
        self.assertEqual(report.groups, ())
        match, = report.possible_matches
        self.assertEqual(match.kind, MatchKind.POSSIBLE)
        self.assertEqual(match.name.casefold(), "fork editor")
        self.assertEqual(match.subjects, ((fork_a.key,), (fork_b.key,)))
        self.assertIn("same display name", match.reasons)
        self.assertIn("different stable upstream identities", match.reasons)
        self.assertEqual(len(match.copies), 2)
        self.assertTrue(all(copy.in_filter for copy in match.copies))

    def test_fork_possible_match_labels_out_of_filter_copy(self):
        fork_a = replace(self.system, name="Fork Editor", app_key="org.example.ForkA")
        fork_b = replace(
            item("fork-editor", "snapd", "system", "Application", "snap"),
            name="Fork Editor", app_key="org.example.ForkB",
        )
        report = DuplicateService().compare(
            [fork_a, fork_b], InventoryCriteria(text="fork-editor")
        )
        match, = report.possible_matches
        labels = {copy.item.key: copy.in_filter for copy in match.copies}
        self.assertEqual(labels, {fork_a.key: False, fork_b.key: True})
        self.assertTrue(any(copy.out_of_filter for copy in match.copies))

    def test_weak_link_never_merges_two_confirmed_groups(self):
        a1 = replace(self.system, name="Shared Editor", app_key="org.example.ForkA")
        a2 = replace(
            item("fork-a", "snapd", "system", "Application", "snap"),
            name="Shared Editor", app_key="org.example.ForkA",
        )
        b1 = replace(
            item("fork-b", "flatpak", "user", "Application", "flatpak"),
            name="Shared Editor", app_key="org.example.ForkB",
        )
        b2 = replace(
            item("fork-b-system", "flatpak", "system", "Application", "flatpak"),
            name="Shared Editor", app_key="org.example.ForkB",
        )
        report = DuplicateService().compare([b2, a2, b1, a1])
        self.assertEqual(len(report.groups), 2)
        by_id = {group.upstream_id: group for group in report.groups}
        self.assertEqual(set(by_id), {"org.example.ForkA", "org.example.ForkB"})
        self.assertEqual({copy.item.key for copy in by_id["org.example.ForkA"].copies},
                         {a1.key, a2.key})
        self.assertEqual({copy.item.key for copy in by_id["org.example.ForkB"].copies},
                         {b1.key, b2.key})
        self.assertTrue(all(group.reasons == ("matching stable upstream identity",)
                            for group in report.groups))
        match, = report.possible_matches
        self.assertEqual({frozenset(subject) for subject in match.subjects}, {
            frozenset((a1.key, a2.key)), frozenset((b1.key, b2.key)),
        })
        self.assertEqual(len(match.subjects), 2)
        self.assertEqual({key for subject in match.subjects for key in subject},
                         {a1.key, a2.key, b1.key, b2.key})
        self.assertIn("different stable upstream identities", match.reasons)

    def test_group_and_possible_match_need_filtered_entry(self):
        fork_a = replace(self.system, name="Unmatched", app_key="org.example.ForkA")
        fork_b = replace(
            item("other", "snapd", "system", "Application", "snap"),
            name="Unmatched", app_key="org.example.ForkB",
        )
        report = DuplicateService().compare([fork_a, fork_b], InventoryCriteria(text="missing"))
        self.assertEqual(report, DuplicateReport())

    def test_revoking_mapping_removes_group_and_explains_possible_match(self):
        before = self.service.compare([self.system, self.snap])
        self.assertEqual(len(before.groups), 1)
        revoked = self.snap_mapping.revoke("upstream split", 4)
        service = DuplicateService((self.editor_mapping, revoked))
        after = service.compare([self.system, self.snap])
        self.assertEqual(after.groups, ())
        match, = after.possible_matches
        self.assertIn("revoked upstream mapping cannot confirm the copies", match.reasons)
        self.assertEqual(match.mappings, (self.editor_mapping, revoked))

    def test_inactive_rows_are_ignored_and_duplicate_keys_must_agree(self):
        residual = replace(self.system, state=InstallationState.RESIDUAL)
        candidate = replace(
            self.snap, state=InstallationState.CANDIDATE, verified=False
        )
        unverified = replace(
            item("other", "flatpak", "user", "Application", "flatpak"),
            verified=False,
        )
        report = self.service.compare([residual, candidate, unverified])
        self.assertEqual(report, DuplicateReport())
        conflicting = replace(self.system, name="Changed editor")
        with self.assertRaises(ValueError):
            self.service.compare([self.system, conflicting])
        with self.assertRaises(TypeError):
            self.service.compare([self.system, "not an installation"])
        with self.assertRaises(TypeError):
            self.service.compare([self.system], criteria="system")

    def test_results_are_deterministic_and_write_nothing(self):
        copies = [self.snap, self.user, self.system]
        forward = self.service.compare(copies)
        reverse = self.service.compare(reversed(copies))
        self.assertEqual(forward, reverse)
        self.assertEqual(self.service.compare(copies), forward)

    def test_evidence_objects_enforce_invariants(self):
        copy = DuplicateCopy(self.system)
        other = DuplicateCopy(self.snap, in_filter=False)
        self.assertTrue(other.out_of_filter)
        for change in ({"in_filter": 1}, {"running": "yes"}):
            with self.subTest(change=change), self.assertRaises(TypeError):
                replace(copy, **change)
        with self.assertRaises(ValueError):
            DuplicateCopy(replace(self.system, state=InstallationState.RESIDUAL))
        with self.assertRaises(ValueError):
            DuplicateGroup("org.example.Editor", (copy, copy), ("same",))
        with self.assertRaises(ValueError):
            DuplicateGroup("", (copy, other), ("same",))
        with self.assertRaises(ValueError):
            DuplicateGroup("org.example.Editor", (copy, other), ())
        with self.assertRaises(ValueError):
            PossibleMatch("Editor", ((self.system.key,),), (copy,), ("same",))
        with self.assertRaises(ValueError):
            PossibleMatch("Editor", ((self.system.key,), (self.system.key,)),
                          (copy,), ("same",))
        with self.assertRaises(ValueError):
            PossibleMatch("Editor", ((self.system.key,), (self.snap.key,)),
                          (other,), ("same",))
        with self.assertRaises(ValueError):
            PossibleMatch(" ", ((self.system.key,), (self.snap.key,)),
                          (copy, other), ("same",))
        with self.assertRaises(ValueError):
            PossibleMatch("Editor", ((self.system.key,), (self.snap.key,)),
                          (copy, other), ())
        with self.assertRaises(TypeError):
            DuplicateReport(groups=[], possible_matches=())
        with self.assertRaises(TypeError):
            DuplicateReport(groups=(), possible_matches=[object()])
