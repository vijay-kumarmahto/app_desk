from dataclasses import FrozenInstanceError, replace
import unittest

from appdesk.domain.identity import InstallKey, Partition, TargetStamp


class IdentityTest(unittest.TestCase):
    def setUp(self):
        self.root = Partition("host", "dpkg", "system-root", "system")
        self.key = InstallKey(self.root, "editor", "amd64")
        self.stamp = TargetStamp(self.key, "1.0", "archive")

    def test_every_slot_dimension_matters(self):
        variants = [
            replace(self.key, partition=replace(self.root, **change))
            for change in ({"environment": "sandbox"}, {"provider": "other"},
                           {"root_id": "secondary"}, {"scope_owner": "uid:1000"})
        ]
        variants.extend([replace(self.key, architecture="i386"),
                         replace(self.key, native_instance="viewer"),
                         replace(self.key, parallel_slot="beta")])
        self.assertEqual(len({self.key, *variants}), 1 + len(variants))
        with self.assertRaises(FrozenInstanceError):
            self.key.architecture = "i386"

    def test_rescan_and_upgrade(self):
        rescan = TargetStamp(replace(self.key), "1.0", "archive")
        self.assertEqual(rescan, self.stamp)
        upgrade = replace(rescan, revision="2.0")
        self.assertEqual(upgrade.key, self.key)
        self.assertEqual(upgrade.incarnation, self.stamp.incarnation)
        self.assertNotEqual(upgrade, self.stamp)

    def test_same_version_reinstall_without_provider_token(self):
        current = self.stamp.after_reinstall(revision="1.0", origin="archive")
        self.assertEqual(current.key, self.key)
        self.assertNotIn(current, {self.stamp})
        self.assertEqual(current.incarnation, 2)
        self.assertEqual(current.after_reinstall(revision="1.0", origin=None).incarnation, 3)

    def test_provenance_and_lifecycle_changes_invalidate_stamp(self):
        bound = replace(self.stamp, lifecycle_token="first")
        self.assertNotEqual(bound, replace(bound, origin="mirror"))
        self.assertNotEqual(bound, replace(bound, lifecycle_token="second"))
        self.assertIsNone(bound.after_reinstall(revision="1.0", origin=None).lifecycle_token)

    def test_invalid_identity(self):
        for value, change in [(self.root, {"root_id": " "}), (self.key, {"architecture": ""}),
                              (self.stamp, {"incarnation": 0}), (self.stamp, {"incarnation": True}),
                              (self.stamp, {"revision": ""})]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(value, **change)
