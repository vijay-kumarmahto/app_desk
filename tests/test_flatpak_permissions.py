from dataclasses import replace
import os
from unittest import TestCase
from unittest.mock import Mock, patch

from gi.repository import GLib

from appdesk.application.details import DetailsService
from appdesk.domain.identity import InstallKey, Partition
from appdesk.infrastructure.providers.flatpak import permissions
from appdesk.infrastructure.providers.flatpak.probe import FlatpakRoot
from test_inventory_filters import item


REF = "app/org.example.Editor/x86_64/stable"
COMMIT = "a" * 64


class FlatpakPermissionsTest(TestCase):
    def setUp(self):
        root = Partition("host", "flatpak", "user", f"uid:{os.geteuid()}")
        self.item = replace(item("Editor", "flatpak", "user", "Application", "flatpak"),
                            key=InstallKey(root, REF, "x86_64"), revision=COMMIT)
        self.ref = Mock()
        self.ref.format_ref.return_value = REF
        self.ref.get_commit.return_value = COMMIT
        self.ref.load_metadata.return_value = GLib.Bytes.new(
            b"[Context]\nshared=network;\nfilesystems=home:ro;\n[Environment]\nPRIVATE=secret\n")
        self.installation = Mock()
        self.installation.list_installed_refs.return_value = [self.ref]
        self.probe = self.enterContext(patch.object(permissions, "probe_flatpak"))
        self.probe.return_value.roots = (FlatpakRoot(root, self.installation),)
        self.query = self.enterContext(patch.object(permissions, "_query"))
        self.service = DetailsService({"flatpak": permissions.read_permissions})

    def read(self):
        return self.service.load(self.item, 12).metadata.permissions

    def test_conflicting_override_and_bus_policy_have_distinct_sources(self):
        self.query.side_effect = [
            f"{REF} {COMMIT}\n[Context]\nfilesystems=home;\n[Session Bus Policy]\norg.test=talk\n",
            None, "[Context]\nshared=!network;\nfilesystems=home;\n",
        ]
        evidence = self.read()
        self.assertIn("network", evidence.declared)
        self.assertIn("home:ro", evidence.declared)
        self.assertNotIn("secret", evidence.declared)
        self.assertNotIn("network", evidence.effective)
        self.assertIn("Session Bus Policy · org.test: talk", evidence.effective)
        self.assertIn("!network", dict(evidence.overrides)["User app"])
        self.assertNotIn("System app", dict(evidence.overrides))
        self.assertIsNone(dict(evidence.overrides)["User global"])
        self.assertEqual(self.query.call_args.args[1],
                         ("override", "--user", "--show", "--", "org.example.Editor"))

    def test_missing_effective_preserves_request_and_unknown(self):
        self.query.return_value = None
        evidence = self.read()
        self.assertIn("network", evidence.declared)
        self.assertIsNone(evidence.effective)
        self.assertTrue(all(policy is None for _, policy in evidence.overrides))
        self.ref.load_metadata.side_effect = PermissionError
        self.assertIsNone(self.read().declared)

    def test_effective_without_declaration_and_malformed_input(self):
        self.ref.load_metadata.return_value = GLib.Bytes.new(b"invalid")
        self.query.side_effect = [f"{REF} {COMMIT}\n[Context]\ndevices=dri;\n", "", ""]
        evidence = self.read()
        self.assertIsNone(evidence.declared)
        self.assertIn("dri", evidence.effective)
        self.assertIsNone(permissions._policy("[Context]\nshared=network\nshared=!network"))

    def test_wrong_commit_or_root_does_not_attach(self):
        self.query.return_value = f"{REF} other\n[Context]\nshared=network;\n"
        with self.assertRaises(ValueError):
            self.read()
        self.ref.get_commit.return_value = "new"
        with self.assertRaises(ValueError):
            self.read()
        self.probe.return_value.roots = ()
        with self.assertRaises(ValueError):
            self.read()

    def test_named_installation_and_cancellation(self):
        root = Partition("host", "flatpak", "named-system:work", "system")
        self.item = replace(self.item, key=replace(self.item.key, partition=root), scope="system")
        self.probe.return_value.roots = (FlatpakRoot(root, self.installation),)
        self.query.return_value = None
        self.read()
        self.assertEqual(self.query.call_args_list[0].args[1][1], "--installation=work")
        self.assertEqual(self.query.call_args_list[1].args[1], ("override", "--system", "--show"))
        self.assertEqual(self.query.call_args_list[-1].args[1][1], "--user")
        self.query.reset_mock()
        self.service.load(self.item, 13, lambda: True)
        self.query.assert_not_called()
