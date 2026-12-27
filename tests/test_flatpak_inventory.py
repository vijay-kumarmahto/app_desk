import os
import unittest
from unittest.mock import Mock, patch

from appdesk.application.inventory import read_inventory
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage
from appdesk.infrastructure.providers.flatpak import probe
from appdesk.infrastructure.providers.flatpak.inventory import FlatpakReader


def deployment(native="app/org.example.Editor/x86_64/stable", origin="removed-remote"):
    ref = Mock(spec=["format_ref", "get_appdata_name", "get_appdata_version",
                     "get_commit", "get_origin"])
    ref.format_ref.return_value = native
    ref.get_appdata_name.return_value = None
    ref.get_appdata_version.return_value = "1.2"
    ref.get_commit.return_value = "a" * 64
    ref.get_origin.return_value = origin
    return ref


def installation(name, *refs):
    # No remote lookup API. Only local deployments are available.
    root = Mock(spec=["get_id", "list_installed_refs"])
    root.get_id.return_value = name
    root.list_installed_refs.return_value = refs
    return root


class FlatpakInventoryTest(unittest.TestCase):
    def setUp(self):
        self.binding = self.enterContext(patch.object(probe, "_binding"))
        self.api = self.binding.return_value
        self.user = installation("user", deployment())
        self.system = installation("default", deployment())
        self.named = installation("work", deployment())
        self.api.Installation.new_user.return_value = self.user
        self.api.get_system_installations.return_value = [self.system, self.named]

    def read(self, root):
        return read_inventory(FlatpakReader(root), InventoryScope(root.partition, 7))

    def test_same_ref_in_three_roots(self):
        result = probe.probe_flatpak("fixture")
        self.assertFalse(result.diagnostics)
        items = [self.read(root).records[0] for root in result.roots]
        self.assertEqual(len({item.key for item in items}), 3)
        self.assertEqual({item.key.partition.root_id for item in items},
                         {"user", "system", "named-system:work"})
        self.assertEqual(items[0].key.partition.scope_owner, f"uid:{os.geteuid()}")
        self.assertEqual([i.scope for i in items], ["user", "system", "system"])
        for item in items:
            self.assertEqual(item.key.native_instance, "app/org.example.Editor/x86_64/stable")
            self.assertEqual(item.revision, "a" * 64)
            self.assertEqual(item.origin, "removed-remote")
            self.assertEqual(item.generation, 7)

    def test_branches_and_runtime_survive_missing_origin(self):
        self.user.list_installed_refs.return_value = [
            deployment(), deployment("app/org.example.Editor/x86_64/beta", None),
            deployment("runtime/org.example.Platform/aarch64/24.08", None),
        ]
        page = self.read(probe.probe_flatpak("fixture").roots[0])
        self.assertTrue(page.complete)
        stable, beta, runtime = page.records
        self.assertNotEqual(stable.key, beta.key)
        self.assertIsNone(beta.origin)
        self.assertEqual(beta.name, "org.example.Editor")
        self.assertEqual(runtime.software_type, "Runtime")
        self.assertEqual(runtime.key.architecture, "aarch64")

    def test_missing_binding_and_inaccessible_user(self):
        self.binding.side_effect = ValueError("missing typelib")
        result = probe.probe_flatpak("fixture")
        self.assertFalse(result.roots)
        self.assertTrue(result.diagnostics)
        self.binding.side_effect = None
        self.api.Installation.new_user.side_effect = PermissionError
        result = probe.probe_flatpak("fixture")
        self.assertEqual(len(result.roots), 2)
        self.assertTrue(result.diagnostics)
        self.assertTrue(self.read(result.roots[0]).complete)

    def test_root_failure_is_not_empty_or_cross_root_success(self):
        self.system.list_installed_refs.side_effect = PermissionError
        self.named.list_installed_refs.return_value = []
        user, system, named = probe.probe_flatpak("fixture").roots
        self.assertEqual(self.read(system).coverage, Coverage.INACCESSIBLE)
        self.assertTrue(self.read(named).complete)
        self.assertEqual(self.read(named).records, ())
        page = FlatpakReader(user).inventory(InventoryScope(system.partition, 1), None)
        self.assertEqual(page.coverage, Coverage.INACCESSIBLE)
        self.user.list_installed_refs.assert_not_called()

    def test_invalid_ref_preserves_valid_deployments(self):
        self.user.list_installed_refs.return_value = [deployment(), deployment("app/bad")]
        page = self.read(probe.probe_flatpak("fixture").roots[0])
        self.assertEqual(page.coverage, Coverage.INCOMPLETE)
        self.assertEqual(len(page.records), 1)

    def test_system_discovery_failure_preserves_user_installation(self):
        self.api.get_system_installations.side_effect = OSError
        result = probe.probe_flatpak("fixture")
        self.assertTrue(result.diagnostics)
        self.assertEqual(len(result.roots), 1)
        self.assertEqual(self.read(result.roots[0]).records[0].scope, "user")

    def test_cancelled_scan_is_not_a_successful_empty_read(self):
        from gi.repository import Gio

        token = Gio.Cancellable()
        token.cancel()
        root = probe.probe_flatpak("fixture").roots[0]
        page = FlatpakReader(root, token).inventory(InventoryScope(root.partition, 1), None)
        self.assertEqual(page.coverage, Coverage.INCOMPLETE)
        self.user.list_installed_refs.assert_not_called()

    def test_cancel_during_empty_listing_or_final_conversion(self):
        from gi.repository import Gio

        root = probe.probe_flatpak("fixture").roots[0]
        for empty in (True, False):
            with self.subTest(empty=empty):
                token = Gio.Cancellable()
                ref = deployment()
                ref.get_origin.side_effect = token.cancel
                def listing(cancellable):
                    if empty:
                        cancellable.cancel()
                        return []
                    return [ref]
                self.user.list_installed_refs.side_effect = listing
                page = FlatpakReader(root, token).inventory(InventoryScope(root.partition, 1), None)
                self.assertEqual(page.coverage, Coverage.INCOMPLETE)
                self.assertIn("cancelled", page.reason)

    def test_details_from_local_deployment(self):
        ref = deployment()
        ref.get_appdata_summary = Mock(return_value="Local editor")
        ref.get_appdata_license = Mock(return_value="MIT")
        self.user.list_installed_refs.return_value = [ref]
        root = probe.probe_flatpak("host", None).roots
        user = next(r for r in root if r.partition.root_id == "user")
        metadata = self.read(user).records[0].metadata
        self.assertEqual(metadata.description, "Local editor")
        self.assertEqual(metadata.license, "MIT")
