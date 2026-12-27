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
from appdesk.application.storage import StorageJoin, StorageService, join_storage
from appdesk.domain.accounting import (
    MeasurementMethod,
    MeasurementQuality,
    ResourceCategory,
    ResourceEvidence,
)
from appdesk.domain.evidence import Coverage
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


    def test_local_data_alone_does_not_establish_savings(self):
        profile = ResourceEvidence(
            "local", "profile", ResourceCategory.DATA, frozenset({self.system.key}),
            500, MeasurementMethod.FILESYSTEM, MeasurementQuality.VERIFIED,
        )
        records = (self.system, self.snap)
        group, = self.service.compare(records, storage=StorageJoin("local", (profile,))).groups
        self.assertEqual(group.combined_bytes, 500)
        self.assertTrue(group.footprint.partial)
        self.assertTrue(all(copy.unknown_reclaimable for copy in group.copies))
        empty, = self.service.compare(records, storage=StorageJoin("empty")).groups
        self.assertIsNone(empty.footprint)

    def test_combined_footprint_uses_union_and_keeps_savings_separate(self):
        first = replace(
            item("Editor", "flatpak", "user", "Application", "flatpak"),
            app_key="org.example.Editor", installed_bytes=120 * 1024 * 1024,
        )
        second = replace(
            item("Editor", "flatpak", "system", "Application", "flatpak"),
            app_key="org.example.Editor", installed_bytes=90 * 1024 * 1024,
        )
        shared_profile = ResourceEvidence(
            "scan-41", "profile:org.example.Editor",
            ResourceCategory.DATA, frozenset({first.key, second.key}),
            50 * 1024 * 1024, MeasurementMethod.FILESYSTEM,
            MeasurementQuality.VERIFIED,
        )
        joined = join_storage((first, second), (shared_profile,), scan_id="scan-41")
        storage = StorageService()
        storage.publish(joined)
        service = DuplicateService(storage=storage)
        report = service.compare((first, second))
        group, = report.groups
        footprint = group.footprint
        self.assertIsNotNone(footprint)
        mib = 1024 * 1024
        self.assertEqual(footprint.combined_bytes, 260 * mib)
        self.assertEqual(footprint.exclusive_bytes, 210 * mib)
        self.assertEqual(footprint.shared_bytes, 50 * mib)
        self.assertFalse(footprint.partial)
        self.assertFalse(footprint.unknown_reclaimable)
        copies = {copy.item.key: copy for copy in group.copies}
        # Removing a copy does not imply the shared profile will be freed.
        self.assertEqual(copies[first.key].expected_savings_bytes, 120 * mib)
        self.assertEqual(copies[second.key].expected_savings_bytes, 90 * mib)
        self.assertTrue(copies[first.key].expected_savings_is_estimate)
        self.assertTrue(copies[first.key].storage.shared_bytes == 50 * mib)
        self.assertEqual(footprint.expected_savings_for(first.key), 120 * mib)
        self.assertEqual(report.possible_matches, ())
        self.assertEqual(group.combined_bytes, 260 * mib)

        incomplete = StorageJoin(
            "scan-41", joined.resources, joined.alternatives,
            Coverage.INCOMPLETE, ("Traversal interrupted.",))
        partial = DuplicateService().compare((first, second), storage=incomplete)
        partial_group, = partial.groups
        self.assertTrue(partial_group.footprint.partial)
        self.assertEqual(partial_group.footprint.combined_bytes, 260 * mib)
        self.assertTrue(partial_group.footprint.unknown_reclaimable)
        self.assertEqual(partial_group.footprint.diagnostics, ("Traversal interrupted.",))
        self.assertTrue(all(copy.expected_savings_bytes is None
                            for copy in partial_group.copies))

    def test_unmeasured_reclaimable_bytes_stay_unknown(self):
        known = replace(
            item("Editor", "flatpak", "user", "Application", "flatpak"),
            app_key="org.example.Editor", installed_bytes=90 * 1024 * 1024,
        )
        unknown = replace(
            item("Editor", "flatpak", "system", "Application", "flatpak"),
            app_key="org.example.Editor", installed_bytes=None,
        )
        shared_profile = ResourceEvidence(
            "scan-42", "profile:org.example.Editor",
            ResourceCategory.DATA, frozenset({known.key, unknown.key}),
            50 * 1024 * 1024, MeasurementMethod.FILESYSTEM,
            MeasurementQuality.VERIFIED,
        )
        joined = join_storage((known, unknown), (shared_profile,), scan_id="scan-42")
        group, = DuplicateService().compare((known, unknown), storage=joined).groups
        copies = {copy.item.key: copy for copy in group.copies}
        mib = 1024 * 1024
        self.assertEqual(copies[known.key].expected_savings_bytes, 90 * mib)
        self.assertIsNone(copies[unknown.key].expected_savings_bytes)
        self.assertIn("unmeasured", copies[unknown.key].expected_savings_reason)
        self.assertEqual(group.footprint.combined_bytes, 140 * mib)
        self.assertEqual(group.footprint.shared_bytes, 50 * mib)
        self.assertEqual(group.footprint.unmeasured_resources, 1)
        self.assertTrue(group.footprint.unknown_reclaimable)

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
            DuplicateCopy(self.system, expected_savings_bytes=-1)
        with self.assertRaises(TypeError):
            DuplicateCopy(self.system, expected_savings_is_estimate=1)
        with self.assertRaises(TypeError):
            DuplicateCopy(self.system, storage=object())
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
