from datetime import datetime, timezone
import unittest

from appdesk.application.inventory import InventoryCriteria
from appdesk.application.storage import (
    StorageGroup,
    StorageJoin,
    StorageReport,
    StorageService,
    analyze,
    join_storage,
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

MIB = 1024 * 1024


def item(name, provider, fmt, kind="Application", scope="user", size=None):
    partition = Partition(
        "host", provider, "user" if scope == "user" else f"{provider}-system",
        "uid:1000" if scope == "user" else "system")
    return Installation(
        key=InstallKey(partition, name, "amd64"),
        name=name,
        version="1",
        revision="1",
        origin="origin",
        input_format=fmt,
        software_type=kind,
        scope=scope,
        state=InstallationState.INSTALLED,
        verified=True,
        generation=1,
        installed_bytes=size,
    )


def evidence(scan_id, resource_id, category, owners, amount, *, quality=MeasurementQuality.VERIFIED):
    return ResourceEvidence(
        scan_id, resource_id, category, frozenset(owners), amount,
        MeasurementMethod.FILESYSTEM, quality)


class StorageReportTest(unittest.TestCase):
    def test_filtered_breakdown_reconciles_and_keeps_shared_separate(self):
        first = item("alpha", "flatpak", "flatpak", size=120 * MIB)
        second = item("beta", "dpkg", "deb", kind="System package",
                      scope="system", size=90 * MIB)
        # The runtime is referenced by both installations and remains shared.
        shared_runtime = evidence(
            "scan-40", "runtime:shared", ResourceCategory.SHARED_DEPENDENCY,
            (first.key, second.key), 50 * MIB)
        joined = join_storage((first, second), (shared_runtime,), scan_id="scan-40")

        report = analyze((first, second), InventoryCriteria(), joined,
                         measured_at=datetime(2026, 12, 27, tzinfo=timezone.utc))
        self.assertTrue(report.complete)
        self.assertFalse(report.partial)
        self.assertEqual(report.component_count, 2)
        self.assertEqual(report.exclusive_bytes, 210 * MIB)
        self.assertEqual(report.shared_bytes, 50 * MIB)
        self.assertEqual(report.total_bytes, 260 * MIB)
        self.assertEqual(report.by_category[ResourceCategory.INSTALLED_PAYLOAD]
                         .exclusive_bytes, 210 * MIB)
        self.assertEqual(report.by_category[ResourceCategory.SHARED_DEPENDENCY]
                         .shared_bytes, 50 * MIB)

        for groups in (report.by_source, report.by_type):
            self.assertEqual(sum(group.total_bytes for group in groups),
                             report.total_bytes)
            self.assertEqual(sum(group.exclusive_bytes for group in groups),
                             report.exclusive_bytes)
            self.assertEqual(sum(group.shared_bytes for group in groups),
                             report.shared_bytes)
        self.assertEqual(
            sum(group.by_category[ResourceCategory.INSTALLED_PAYLOAD].total_bytes
                for group in report.by_source),
            report.by_category[ResourceCategory.INSTALLED_PAYLOAD].total_bytes,
        )
        source_labels = [group.label for group in report.by_source]
        self.assertEqual(source_labels, ["deb", "flatpak", "Shared (cross-source)"])
        self.assertEqual(report.by_source[-1].shared, True)
        self.assertEqual(set(group.label for group in report.by_type),
                         {"Application", "System package", "Shared (cross-type)"})
        # Largest consumer first, and each row carries its own evidence for details.
        self.assertEqual([row.key for row in report.consumers],
                         [first.key, second.key])
        self.assertEqual(report.consumers[0].attributable_bytes, 120 * MIB)
        self.assertEqual(report.consumers[0].shared_bytes, 50 * MIB)
        self.assertEqual(report.recoverable_cache_bytes, 0)
        self.assertTrue(report.recoverable_cache_is_estimate)

        filtered = analyze((first, second), InventoryCriteria(sources={"flatpak"}),
                           joined)
        self.assertEqual(filtered.component_count, 1)
        self.assertEqual(filtered.exclusive_bytes, 120 * MIB)
        self.assertEqual(filtered.shared_bytes, 50 * MIB)
        self.assertEqual(filtered.consumers[0].attributable_bytes, 120 * MIB)
        self.assertEqual(filtered.by_source[0].label, "flatpak")
        self.assertEqual(filtered.by_source[1].label, "Shared (cross-source)")
        self.assertEqual(filtered.by_source[1].shared_bytes, 50 * MIB)
        self.assertNotIn(second.key, filtered.by_source[0].keys)

    def test_cache_estimate_excludes_shared_cache_and_is_unknown_when_partial(self):
        first = item("alpha", "flatpak", "flatpak", size=10 * MIB)
        second = item("beta", "flatpak", "flatpak", size=20 * MIB)
        exclusive_cache = evidence(
            "scan-41", "cache:alpha", ResourceCategory.CACHE,
            (first.key,), 4 * MIB)
        shared_cache = evidence(
            "scan-41", "cache:shared", ResourceCategory.CACHE,
            (first.key, second.key), 6 * MIB)
        joined = join_storage((first, second),
                              (exclusive_cache, shared_cache), scan_id="scan-41")
        report = analyze((first, second), InventoryCriteria(), joined)
        self.assertEqual(report.recoverable_cache_bytes, 4 * MIB)
        self.assertTrue(report.recoverable_cache_is_estimate)
        self.assertIn("not verified", report.recoverable_cache_reason)

        interrupted = StorageJoin(
            "scan-41", joined.resources, joined.alternatives,
            Coverage.INCOMPLETE, ("Traversal interrupted.",))
        partial = analyze((first, second), InventoryCriteria(), interrupted)
        self.assertTrue(partial.partial)
        self.assertFalse(partial.complete)
        self.assertIsNone(partial.recoverable_cache_bytes)
        self.assertFalse(partial.recoverable_cache_is_estimate)
        self.assertIn("no exact", partial.recoverable_cache_reason)
        self.assertEqual(partial.diagnostics, ("Traversal interrupted.",))
        self.assertEqual(partial.exclusive_bytes, report.exclusive_bytes)
        self.assertEqual(partial.shared_bytes, report.shared_bytes)

    def test_no_scan_validation_and_service_analysis(self):
        alpha = item("alpha", "flatpak", "flatpak", size=1 * MIB)
        unknown = item("unknown", "flatpak", "flatpak")
        service = StorageService()
        empty = service.analyze((alpha, unknown), InventoryCriteria())
        self.assertFalse(empty.has_scan)
        self.assertFalse(empty.complete)
        self.assertFalse(empty.partial)
        self.assertEqual(empty.component_count, 2)
        self.assertIsNone(empty.recoverable_cache_bytes)
        self.assertIsNone(empty.consumers[0].attributable_bytes)
        self.assertEqual(empty.exclusive_bytes, 0)

        joined = join_storage((alpha, unknown), scan_id="scan-42")
        stamp = datetime(2026, 12, 27, 12, 30, tzinfo=timezone.utc)
        service.publish(joined, measured_at=stamp)
        self.assertEqual(service.measured_at, stamp)
        report = service.analyze((alpha, unknown))
        self.assertEqual(report.scan_id, "scan-42")
        self.assertEqual(report.measured_at, stamp)
        # Known exclusive sizes sort ahead of unknown ones.
        self.assertEqual([row.key for row in report.consumers],
                         [alpha.key, unknown.key])
        self.assertIsNone(report.consumers[1].attributable_bytes)
        # Unmeasured payload counts still reconcile in groups.
        self.assertEqual(sum(group.total_bytes for group in report.by_source),
                         report.total_bytes)
        self.assertEqual(report.unmeasured_resources, 1)
        with self.assertRaises(ValueError):
            service.analyze((alpha,), InventoryCriteria(), scan_id="other-scan")
        service.clear()
        self.assertIsNone(service.measured_at)

        with self.assertRaises(TypeError):
            analyze((alpha,), InventoryCriteria(), "not-a-join")
        with self.assertRaises(TypeError):
            service.publish(joined, measured_at="now")
        with self.assertRaises(TypeError):
            StorageGroup("bad", (), "view")
        with self.assertRaises(TypeError):
            StorageReport("criteria")
        with self.assertRaises(ValueError):
            StorageReport(InventoryCriteria(), recoverable_cache_bytes=-1)


if __name__ == "__main__":
    unittest.main()
