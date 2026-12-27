from dataclasses import FrozenInstanceError, replace
import unittest

from appdesk.domain.accounting import (
    MeasurementMethod,
    MeasurementQuality,
    ResourceCategory,
    ResourceEvidence,
    StorageAmounts,
    StorageView,
    account_resources,
)
from appdesk.domain.identity import InstallKey, Partition

MIB = 1024 * 1024


def key(name, *, root="system-root", provider="dpkg", environment="host",
        scope="system", architecture="amd64"):
    return InstallKey(
        Partition(environment, provider, root, scope),
        name,
        architecture,
    )


def resource(resource_id, *, owners=(), mib=None, category=ResourceCategory.INSTALLED_PAYLOAD,
             scan_id="scan-1", method=MeasurementMethod.FILESYSTEM,
             quality=None):
    if mib is None:
        allocated_bytes = None
        quality = MeasurementQuality.UNKNOWN if quality is None else quality
    else:
        allocated_bytes = int(mib * MIB)
        quality = MeasurementQuality.VERIFIED if quality is None else quality
    owner_set = None if owners is None else frozenset(owners)
    return ResourceEvidence(
        scan_id, resource_id, category, owner_set, allocated_bytes, method, quality,
    )


class AccountingTest(unittest.TestCase):
    def setUp(self):
        self.first = key("editor")
        self.second = key("editor", root="user-root", provider="flatpak", scope="user")
        self.runtime = key("runtime", root="system-root", provider="flatpak")

    def test_shared_runtime_counts_once_with_exclusive_payloads(self):
        account = account_resources([
            resource("payload-first", owners={self.first}, mib=120),
            resource("payload-second", owners={self.second}, mib=90),
            resource("runtime", owners={self.first, self.second, self.runtime},
                     category=ResourceCategory.SHARED_DEPENDENCY, mib=50),
        ])
        self.assertEqual(account.totals.exclusive_bytes, 210 * MIB)
        self.assertEqual(account.totals.shared_bytes, 50 * MIB)
        self.assertEqual(account.totals.total_bytes, 260 * MIB)
        self.assertNotEqual(account.totals.total_bytes, 310 * MIB)
        self.assertEqual(account.totals.verified_bytes, 260 * MIB)
        self.assertEqual(account.totals.estimated_bytes, 0)
        self.assertEqual(account.totals.unmeasured_resources, 0)
        self.assertEqual(account.exclusive_bytes, 210 * MIB)
        self.assertEqual(account.shared_bytes, 50 * MIB)

    def test_runtime_listed_as_an_installation_stays_one_resource(self):
        account = account_resources([
            resource("payload-first", owners={self.first}, mib=120),
            resource("payload-second", owners={self.second}, mib=90),
            resource("runtime", owners={self.first, self.second}, mib=50,
                     category=ResourceCategory.SHARED_DEPENDENCY),
            resource("runtime", owners={self.runtime}, mib=50,
                     category=ResourceCategory.SHARED_DEPENDENCY),
        ])
        self.assertEqual(len(account.resources), 3)
        runtime, = [item for item in account.resources if item.resource_id == "runtime"]
        self.assertEqual(runtime.owners, frozenset({self.first, self.second, self.runtime}))
        self.assertEqual(account.total_bytes, 260 * MIB)
        runtime_view = account.for_owner(self.runtime)
        self.assertEqual(runtime_view.exclusive_bytes, 0)
        self.assertEqual(runtime_view.shared_bytes, 50 * MIB)

    def test_filtered_first_copy_keeps_shared_reference_separate(self):
        account = account_resources([
            resource("payload-first", owners={self.first}, mib=120),
            resource("payload-second", owners={self.second}, mib=90),
            resource("runtime", owners={self.first, self.second}, mib=50,
                     category=ResourceCategory.SHARED_DEPENDENCY),
        ])
        filtered = account.for_owner(self.first)
        self.assertEqual(filtered.exclusive_bytes, 120 * MIB)
        self.assertEqual(filtered.shared_bytes, 50 * MIB)
        self.assertEqual(filtered.total_bytes, 170 * MIB)
        self.assertEqual(
            filtered.by_category[ResourceCategory.INSTALLED_PAYLOAD].exclusive_bytes,
            120 * MIB,
        )
        self.assertEqual(
            filtered.by_category[ResourceCategory.SHARED_DEPENDENCY].shared_bytes,
            50 * MIB,
        )
        combined = account.for_keys((self.first, self.second))
        self.assertEqual(combined.exclusive_bytes, 210 * MIB)
        self.assertEqual(combined.shared_bytes, 50 * MIB)
        self.assertEqual(combined.total_bytes, 260 * MIB)

    def test_verified_and_estimated_amounts_are_separate_buckets(self):
        account = account_resources([
            resource("payload", owners={self.first}, mib=120),
            resource("data", owners={self.first}, mib=30,
                     category=ResourceCategory.DATA, quality=MeasurementQuality.ESTIMATED),
            resource("cache", owners={self.first, self.second}, mib=20,
                     category=ResourceCategory.CACHE, quality=MeasurementQuality.ESTIMATED),
            resource("config", owners={self.second}, mib=5,
                     category=ResourceCategory.CONFIGURATION),
            resource("runtime", owners={self.first, self.second}, mib=50,
                     category=ResourceCategory.SHARED_DEPENDENCY),
        ])
        totals = account.totals
        self.assertEqual(totals.exclusive_verified_bytes, 125 * MIB)
        self.assertEqual(totals.exclusive_estimated_bytes, 30 * MIB)
        self.assertEqual(totals.shared_verified_bytes, 50 * MIB)
        self.assertEqual(totals.shared_estimated_bytes, 20 * MIB)
        self.assertEqual(totals.exclusive_bytes, 155 * MIB)
        self.assertEqual(totals.shared_bytes, 70 * MIB)
        self.assertEqual(totals.verified_bytes, 175 * MIB)
        self.assertEqual(totals.estimated_bytes, 50 * MIB)
        self.assertEqual(totals.total_bytes, 225 * MIB)
        self.assertEqual(sum(amount.total_bytes for amount in account.by_category.values()),
                         225 * MIB)
        self.assertEqual(account.by_category[ResourceCategory.DATA].exclusive_estimated_bytes,
                         30 * MIB)
        self.assertEqual(account.by_category[ResourceCategory.CACHE].shared_estimated_bytes,
                         20 * MIB)
        self.assertEqual(account.for_owner(self.first).estimated_bytes, 50 * MIB)
        self.assertEqual(account.for_owner(self.first).verified_bytes, 170 * MIB)

    def test_duplicate_scan_evidence_unions_owners_before_summing(self):
        account = account_resources([
            resource("shared", owners={self.first}, mib=50),
            resource("shared", owners={self.second}, mib=50),
            resource("exclusive", owners={self.first}, mib=10),
            resource("exclusive", owners={self.first}, mib=10),
        ])
        self.assertEqual(len(account.resources), 2)
        by_id = {item.resource_id: item for item in account.resources}
        self.assertEqual(by_id["shared"].owners, frozenset({self.first, self.second}))
        self.assertEqual(by_id["exclusive"].owners, frozenset({self.first}))
        self.assertEqual(account.exclusive_bytes, 10 * MIB)
        self.assertEqual(account.shared_bytes, 50 * MIB)
        self.assertEqual(account.total_bytes, 60 * MIB)

    def test_scan_local_identity_is_not_union_across_scans(self):
        account = account_resources([
            resource("same-id", owners={self.first}, mib=10, scan_id="scan-1"),
            resource("same-id", owners={self.first}, mib=10, scan_id="scan-2"),
        ])
        self.assertEqual(len(account.resources), 2)
        self.assertEqual(account.exclusive_bytes, 20 * MIB)

    def test_unknown_or_unattributed_ownership_is_not_exclusive(self):
        account = account_resources([
            resource("unknown", owners=None, mib=40),
            resource("unowned", owners=frozenset(), mib=10),
            resource("unknown", owners={self.first}, mib=40),
        ])
        self.assertEqual(len(account.resources), 2)
        by_id = {item.resource_id: item for item in account.resources}
        self.assertIsNone(by_id["unknown"].owners)
        self.assertFalse(by_id["unknown"].is_exclusive)
        self.assertEqual(account.exclusive_bytes, 0)
        self.assertEqual(account.shared_bytes, 50 * MIB)
        self.assertEqual(account.for_owner(self.first).total_bytes, 0)

    def test_unmeasured_resources_are_counted_without_bytes(self):
        account = account_resources([
            resource("measured", owners={self.first}, mib=10),
            resource("missing", owners={self.first}, mib=None),
            resource("orphan-missing", owners=None, mib=None),
        ])
        self.assertEqual(account.total_bytes, 10 * MIB)
        self.assertEqual(account.unmeasured_resources, 2)
        self.assertEqual(account.by_category[ResourceCategory.INSTALLED_PAYLOAD]
                         .unmeasured_resources, 2)
        first_view = account.for_owner(self.first)
        self.assertEqual(first_view.total_bytes, 10 * MIB)
        self.assertEqual(first_view.unmeasured_resources, 1)

    def test_conflicting_and_invalid_evidence_is_rejected(self):
        base = resource("same", owners={self.first}, mib=10)
        conflicts = [
            replace(base, allocated_bytes=11 * MIB),
            replace(base, category=ResourceCategory.DATA),
            replace(base, method=MeasurementMethod.NATIVE),
            replace(base, quality=MeasurementQuality.ESTIMATED),
        ]
        for conflicting in conflicts:
            with self.subTest(conflicting=conflicting), self.assertRaises(ValueError):
                account_resources((base, conflicting))

        invalid_resource = [
            {"allocated_bytes": None, "quality": MeasurementQuality.VERIFIED},
            {"allocated_bytes": 10, "quality": MeasurementQuality.UNKNOWN},
            {"allocated_bytes": -1, "quality": MeasurementQuality.VERIFIED},
            {"allocated_bytes": True, "quality": MeasurementQuality.VERIFIED},
            {"owners": {self.first}},
            {"owners": frozenset({"not-a-key"})},
            {"scan_id": " "},
            {"resource_id": ""},
            {"category": "data"},
            {"method": "filesystem"},
            {"quality": "verified"},
        ]
        for change in invalid_resource:
            with self.subTest(change=change), self.assertRaises((TypeError, ValueError)):
                replace(base, **change)

        with self.assertRaises(TypeError):
            account_resources(("not evidence",))
        account = account_resources((base,))
        with self.assertRaises(TypeError):
            account.for_owner("not-a-key")
        with self.assertRaises(TypeError):
            account.for_keys(("not-a-key",))
        with self.assertRaises(FrozenInstanceError):
            base.allocated_bytes = 0
        with self.assertRaises(ValueError):
            StorageAmounts(exclusive_verified_bytes=-1)
        with self.assertRaises(ValueError):
            StorageAmounts(unmeasured_resources=True)
        with self.assertRaises(ValueError):
            StorageView(StorageAmounts(), {
                category: StorageAmounts() for category in ResourceCategory
            } | {ResourceCategory.DATA: StorageAmounts(1)})
        self.assertEqual(account.totals.total_bytes, 10 * MIB)


if __name__ == "__main__":
    unittest.main()
