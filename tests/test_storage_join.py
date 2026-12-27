from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from appdesk.application.details import DetailsModel, DetailsService
from appdesk.application.inventory import InventoryCriteria, InventoryView, SortOrder
from appdesk.application.storage import (
    InstallationStorage,
    StorageJoin,
    StorageService,
    join_storage,
    payload_evidence,
)
from appdesk.domain.accounting import (
    MeasurementMethod,
    MeasurementQuality,
    ResourceCategory,
    ResourceEvidence,
)
from appdesk.domain.evidence import Coverage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState
from appdesk.infrastructure.linux import storage
from appdesk.infrastructure.providers.flatpak.data import map_profiles


def flatpak_item(app_id, *, branch="stable", architecture="amd64",
                 root="user", scope="user", installed_bytes=None,
                 state=InstallationState.INSTALLED, verified=True):
    native = f"app/{app_id}/{architecture}/{branch}"
    partition = Partition("host", "flatpak", root,
                          "uid:1000" if scope == "user" else "system")
    return Installation(
        key=InstallKey(partition, native, architecture),
        name=app_id,
        version="1",
        revision="1",
        origin="flathub",
        input_format="flatpak",
        software_type="Application",
        scope=scope,
        state=state,
        verified=verified,
        generation=1,
        installed_bytes=installed_bytes,
    )


class StorageJoinTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.scan_id = "scan-39"

    def make_profile(self, app_id, files):
        profile = self.base / ".var" / "app" / app_id
        paths = {}
        for category, relative, size in files:
            path = profile / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            content = b"x" * size
            path.write_bytes(content)
            paths[category] = (path, path.stat().st_blocks * 512)
        return paths

    def test_overlapping_payload_estimates_stay_separate_details_and_sorting(self):
        first = flatpak_item("org.example.First", installed_bytes=100_000)
        second = flatpak_item("org.example.Second", installed_bytes=500_000)
        first_files = self.make_profile("org.example.First", [
            (ResourceCategory.DATA, "data/first.bin", 900_000),
            (ResourceCategory.CACHE, "cache/items.bin", 300_000),
            (ResourceCategory.CONFIGURATION, "config/settings.ini", 50_000),
        ])
        second_files = self.make_profile("org.example.Second", [
            (ResourceCategory.DATA, "data/second.bin", 50_000),
            (ResourceCategory.CACHE, "cache/items.bin", 20_000),
            (ResourceCategory.CONFIGURATION, "config/settings.ini", 10_000),
        ])
        mapped = map_profiles((first, second), home=self.base)
        measurements = storage.measure_roots(mapped.roots, scan_id=self.scan_id)

        joined = join_storage((first, second), measurements, scan_id=self.scan_id)
        self.assertTrue(joined.complete)
        self.assertEqual(joined.alternatives, ())
        self.assertEqual(len(joined.resources), 8)
        expected_first = (100_000 + first_files[ResourceCategory.DATA][1]
                          + first_files[ResourceCategory.CACHE][1]
                          + first_files[ResourceCategory.CONFIGURATION][1])
        expected_second = (500_000 + second_files[ResourceCategory.DATA][1]
                           + second_files[ResourceCategory.CACHE][1]
                           + second_files[ResourceCategory.CONFIGURATION][1])
        self.assertGreater(expected_first, expected_second)
        self.assertEqual(joined.account.total_bytes,
                         expected_first + expected_second)
        self.assertEqual(joined.comparable_sizes[first.key], expected_first)
        self.assertEqual(joined.comparable_sizes[second.key], expected_second)

        service = StorageService()
        self.assertIsNone(service.for_key(first.key))
        self.assertEqual(dict(service.comparable_sizes), {})
        service.publish(joined)
        self.assertIsNone(service.for_key(
            flatpak_item("org.example.Missing").key))
        summary = service.for_key(first.key)
        self.assertIsInstance(summary, InstallationStorage)
        self.assertEqual(summary.installed_payload_bytes, 100_000)
        self.assertEqual(summary.data_bytes, first_files[ResourceCategory.DATA][1])
        self.assertEqual(summary.cache_bytes, first_files[ResourceCategory.CACHE][1])
        self.assertEqual(summary.configuration_bytes,
                         first_files[ResourceCategory.CONFIGURATION][1])
        self.assertEqual(summary.attributable_bytes, expected_first)
        self.assertIsNone(summary.shared_bytes)
        self.assertEqual(summary.quality, MeasurementQuality.ESTIMATED)
        self.assertEqual(summary.estimated_bytes, 100_000)
        self.assertEqual(summary.verified_bytes,
                         expected_first - 100_000)

        details = DetailsService({"flatpak": lambda item, stopped: item.metadata},
                                 storage=service)
        model = details.load(first, 7)
        self.assertTrue(model.matches(first, 7))
        self.assertEqual(model.storage.key, first.key)
        self.assertEqual(model.storage.installed_payload_bytes, 100_000)
        self.assertEqual(model.storage.attributable_bytes, expected_first)
        self.assertIsNone(details.load(first, 8, lambda: True).storage)

        default_view = InventoryView((first, second),
                                     InventoryCriteria(sort=SortOrder.LARGEST), 1)
        joined_view = InventoryView((first, second),
                                    InventoryCriteria(sort=SortOrder.LARGEST), 1,
                                    comparable_sizes=joined.comparable_sizes)
        self.assertEqual(default_view.query().records[0].key, second.key)
        self.assertEqual(joined_view.query().records[0].key, first.key)
        self.assertEqual(
            [row.key for row in joined_view.query().records],
            [first.key, second.key],
        )
        with self.assertRaises(ValueError):
            InventoryView((first,), InventoryCriteria(), 1,
                          comparable_sizes={first.key: -1})
        with self.assertRaises(TypeError):
            InventoryView((first,), InventoryCriteria(), 1,
                          comparable_sizes={str(first.key): 1})

        overlap_root = self.base / "overlap-payload"
        overlap_root.mkdir()
        overlap_file = overlap_root / "payload.bin"
        overlap_file.write_bytes(b"p" * 700_000)
        overlap_bytes = overlap_file.stat().st_blocks * 512
        overlap = storage.measure_root(
            overlap_root, scan_id=self.scan_id,
            category=ResourceCategory.INSTALLED_PAYLOAD,
            owners=frozenset({first.key}),
        )
        with_overlap = join_storage((first, second), (*measurements, overlap),
                                    scan_id=self.scan_id)
        self.assertEqual(with_overlap.alternatives, (overlap.evidence,))
        self.assertEqual(with_overlap.account.total_bytes,
                         joined.account.total_bytes)
        self.assertNotIn(overlap.evidence.resource_id,
                         [item.resource_id for item in with_overlap.resources])
        overlap_summary = with_overlap.for_key(first.key)
        self.assertEqual(overlap_summary.installed_payload_bytes, 100_000)
        self.assertEqual(overlap_summary.attributable_bytes, expected_first)
        self.assertEqual(overlap_summary.alternatives, (overlap.evidence,))
        self.assertEqual(overlap.evidence.allocated_bytes, overlap_bytes)
        self.assertEqual(with_overlap.comparable_sizes[first.key],
                         expected_first)

    def test_nested_cache_and_config_are_counted_once_and_missing_root_is_zero(self):
        app_id = "org.example.Nested"
        row = flatpak_item(app_id, installed_bytes=10_000)
        data_root = self.base / "app-tree"
        visible = data_root / "visible.bin"
        nested_cache = data_root / "cache" / "cached.bin"
        nested_config = data_root / "config" / "settings.ini"
        for path, size in ((visible, 400_000), (nested_cache, 700_000),
                           (nested_config, 20_000)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"n" * size)
        targets = (
            storage.RootTarget(data_root, ResourceCategory.DATA, frozenset({row.key})),
            storage.RootTarget(nested_cache.parent, ResourceCategory.CACHE,
                               frozenset({row.key})),
            storage.RootTarget(nested_config.parent, ResourceCategory.CONFIGURATION,
                               frozenset({row.key})),
        )

        measurements = storage.measure_roots(targets, scan_id=self.scan_id)
        data_measure, cache_measure, config_measure = measurements
        self.assertTrue(all(item.complete for item in measurements))
        self.assertEqual(data_measure.allocated_bytes,
                         visible.stat().st_blocks * 512)
        self.assertEqual(cache_measure.allocated_bytes,
                         nested_cache.stat().st_blocks * 512)
        self.assertEqual(config_measure.allocated_bytes,
                         nested_config.stat().st_blocks * 512)

        joined = join_storage((row,), measurements, scan_id=self.scan_id)
        summary = joined.for_key(row.key)
        self.assertEqual(summary.data_bytes, data_measure.allocated_bytes)
        self.assertEqual(summary.cache_bytes, cache_measure.allocated_bytes)
        self.assertEqual(summary.configuration_bytes,
                         config_measure.allocated_bytes)
        self.assertEqual(joined.account.by_category[ResourceCategory.DATA].total_bytes,
                         data_measure.allocated_bytes)
        self.assertEqual(joined.account.by_category[ResourceCategory.CACHE].total_bytes,
                         cache_measure.allocated_bytes)
        self.assertEqual(joined.account.by_category[ResourceCategory.CONFIGURATION]
                         .total_bytes, config_measure.allocated_bytes)
        self.assertEqual(joined.account.total_bytes,
                         10_000 + data_measure.allocated_bytes
                         + cache_measure.allocated_bytes
                         + config_measure.allocated_bytes)
        self.assertEqual(summary.attributable_bytes, joined.account.total_bytes)

        missing = self.base / "missing-cache"
        absent = storage.measure_roots((
            storage.RootTarget(missing, ResourceCategory.CACHE,
                               frozenset({row.key})),
        ), scan_id=self.scan_id)
        self.assertEqual(len(absent), 1)
        self.assertTrue(absent[0].complete)
        self.assertTrue(absent[0].missing)
        self.assertEqual(absent[0].allocated_bytes, 0)
        self.assertEqual(absent[0].evidence.quality, MeasurementQuality.VERIFIED)
        absent_join = join_storage((row,), absent, scan_id=self.scan_id)
        self.assertEqual(absent_join.for_key(row.key).cache_bytes, 0)

        for bad_exclude in ("cache", ("/absolute",), ("../outside",), ("",)):
            with self.subTest(bad_exclude=bad_exclude), self.assertRaises(
                    (TypeError, ValueError)):
                storage.measure_root(data_root, scan_id=self.scan_id,
                                     category=ResourceCategory.DATA,
                                     owners=frozenset({row.key}),
                                     exclude=bad_exclude)
        with self.assertRaises(TypeError):
            storage.measure_roots((object(),), scan_id=self.scan_id)

    def test_partial_measurement_join_preserves_coverage_and_diagnostics(self):
        row = flatpak_item("org.example.Partial", installed_bytes=1_000)
        root = self.base / "partial"
        root.mkdir()
        for index in range(2):
            (root / f"{index}.bin").write_bytes(b"x" * 100_000)
        partial = storage.measure_root(
            root, scan_id=self.scan_id, category=ResourceCategory.DATA,
            owners=frozenset({row.key}), max_entries=1,
        )
        self.assertEqual(partial.coverage, Coverage.INCOMPLETE)
        joined = join_storage((row,), (partial,), scan_id=self.scan_id)
        self.assertEqual(joined.coverage, Coverage.INCOMPLETE)
        self.assertFalse(joined.complete)
        self.assertIn("The entry limit stopped traversal.", joined.diagnostics)
        summary = joined.for_key(row.key)
        self.assertEqual(summary.unmeasured_resources, 0)
        self.assertEqual(summary.estimated_bytes,
                         1_000 + partial.allocated_bytes)
        self.assertEqual(summary.verified_bytes, 0)
        self.assertEqual(summary.comparable_bytes,
                         1_000 + partial.allocated_bytes)

    def test_join_validation_and_payload_projection(self):
        active = flatpak_item("org.example.Active", installed_bytes=2_000)
        unknown = flatpak_item("org.example.Unknown", installed_bytes=None)
        residual = flatpak_item("org.example.Residual",
                                state=InstallationState.RESIDUAL,
                                installed_bytes=5_000)
        unverified = flatpak_item("org.example.Unverified",
                                  installed_bytes=6_000, verified=False)
        evidence = payload_evidence((active, unknown, residual, unverified),
                                    scan_id=self.scan_id)
        self.assertEqual(len(evidence), 2)
        by_owner = {next(iter(item.owners)): item for item in evidence}
        self.assertEqual(by_owner[active.key].allocated_bytes, 2_000)
        self.assertEqual(by_owner[active.key].method,
                         MeasurementMethod.PROVIDER_REPORTED)
        self.assertEqual(by_owner[active.key].quality,
                         MeasurementQuality.ESTIMATED)
        self.assertEqual(by_owner[active.key].category,
                         ResourceCategory.INSTALLED_PAYLOAD)
        self.assertIsNone(by_owner[unknown.key].allocated_bytes)
        self.assertEqual(by_owner[unknown.key].quality,
                         MeasurementQuality.UNKNOWN)
        self.assertEqual(by_owner[unknown.key].category,
                         ResourceCategory.INSTALLED_PAYLOAD)

        other = flatpak_item("org.example.Other", installed_bytes=1_000)
        conflicting = replace(active, installed_bytes=3_000)
        with self.assertRaises(ValueError):
            join_storage((active, conflicting), scan_id=self.scan_id)
        wrong_scan = ResourceEvidence(
            "other-scan", "filesystem:/tmp/example", ResourceCategory.DATA,
            frozenset({active.key}), 10, MeasurementMethod.FILESYSTEM,
            MeasurementQuality.VERIFIED,
        )
        with self.assertRaises(ValueError):
            join_storage((active,), (wrong_scan,), scan_id=self.scan_id)
        with self.assertRaises(TypeError):
            join_storage(("not-a-row",), scan_id=self.scan_id)
        with self.assertRaises(TypeError):
            join_storage((active,), ("not-measurement",), scan_id=self.scan_id)

        joined = join_storage((active, unknown), scan_id=self.scan_id)
        self.assertEqual(joined.coverage, Coverage.COMPLETE)
        self.assertEqual(joined.comparable_sizes[active.key], 2_000)
        self.assertIsNone(joined.comparable_sizes[unknown.key])
        unknown_summary = joined.for_key(unknown.key)
        self.assertIsNone(unknown_summary.attributable_bytes)
        self.assertEqual(unknown_summary.quality, MeasurementQuality.UNKNOWN)
        self.assertEqual(unknown_summary.unmeasured_resources, 1)

        with self.assertRaises(ValueError):
            DetailsModel(active.key, 1, 1, active.metadata,
                         joined.for_key(other.key))
        with self.assertRaises(TypeError):
            StorageJoin("scan-39", (ResourceEvidence(
                "scan-39", "bad", ResourceCategory.DATA, None, 1,
                MeasurementMethod.FILESYSTEM, MeasurementQuality.VERIFIED,
            ),), coverage="complete")
        service = StorageService()
        with self.assertRaises(TypeError):
            service.publish("not-a-join")
        service.publish(joined)
        self.assertIs(service.current, joined)
        service.clear()
        self.assertIsNone(service.current)


if __name__ == "__main__":
    unittest.main()
