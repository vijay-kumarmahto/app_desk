from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from appdesk.application.ports.desktop import LaunchRoute, LaunchStatus
from appdesk.domain.identity import Partition
from appdesk.domain.software import InstallationState, Metadata
from appdesk.infrastructure.linux import launcher
from test_inventory_filters import item


class LauncherTest(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.user = root / "user"
        self.binary = root / "bin/gnome-text-editor"
        self.desktop = root / "share/applications/org.gnome.TextEditor.desktop"
        self.binary.parent.mkdir()
        self.desktop.parent.mkdir(parents=True)
        self.binary.write_bytes(b"native editor fixture")
        self.binary.chmod(0o755)
        self.desktop.write_text("[Desktop Entry]\nDBusActivatable=true\nExec=gnome-text-editor %U\n")
        self.desktop.chmod(0o644)
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(self.user),
                                    XDG_DATA_DIRS=str(root / "share")))
        self.enterContext(patch.multiple(
            launcher, _SYSTEM=root, _BINARY=self.binary, _DESKTOP=self.desktop,
            _BINARY_SHA256=sha256(self.binary.read_bytes()).hexdigest(),
            _DESKTOP_SHA256=sha256(self.desktop.read_bytes()).hexdigest()))
        self.env = self.enterContext(patch.object(launcher, "probe_environment"))
        self.env.return_value = Mock(uid=1000, environment="host")
        self.uid = self.enterContext(patch.object(launcher.os, "getresuid", return_value=(1000,) * 3))
        self.reader = self.enterContext(patch.object(launcher, "DpkgReader")).return_value
        self.reader.query.return_value = (
            f"gnome-text-editor\tamd64\tinstall ok installed\t{launcher._VERSION}\tno\tno\n")
        self.reader.unique_owners.return_value = {
            str(path): ("dpkg", "gnome-text-editor", None) for path in (self.binary, self.desktop)}
        self.spawn = self.enterContext(patch.object(launcher.Gio, "SubprocessLauncher")).new.return_value
        # The real Gio launcher takes ownership of this duplicate descriptor.
        self.spawn.take_fd.side_effect = lambda fd, target: os.close(fd)
        self.item = replace(item("gnome-text-editor"), version=launcher._VERSION,
                            revision=launcher._VERSION, verified_aliases=(self.desktop.name,))
        self.adapter = launcher.LinuxLauncher()

    def route(self):
        result = self.adapter.resolve(self.item, stale=False)
        self.assertIsInstance(result, LaunchRoute)
        self.spawn.spawnv.assert_not_called()
        return result

    def test_standalone_dispatch_has_no_shell_or_generic_activation(self):
        route = self.route()
        result = self.adapter.launch(self.item, route, stale=False)
        self.assertEqual(result.status, LaunchStatus.ACCEPTED)
        self.assertIsNone(result.running)
        self.assertEqual(result.key, self.item.key)
        self.spawn.spawnv.assert_called_once_with(["/proc/self/fd/3", "--standalone"])
        self.assertEqual(self.reader.query.call_count, 2)
        self.assertEqual(self.reader.unique_owners.call_count, 2)

    def test_wrong_root_stale_protected_or_unverified_never_launch(self):
        route = self.route()
        other = Partition("host", "flatpak", "user", "uid:1000")
        for change in (dict(key=replace(self.item.key, partition=other)), dict(generation=2),
                       dict(verified=False), dict(verified_aliases=()), dict(revision="new"),
                       dict(state=InstallationState.RESIDUAL), dict(metadata=Metadata(protection="Essential"))):
            with self.subTest(change=change):
                result = self.adapter.launch(replace(self.item, **change), route, stale=False)
                self.assertEqual(result.status, LaunchStatus.BLOCKED)
        self.assertEqual(self.adapter.launch(self.item, route, stale=True).status, LaunchStatus.BLOCKED)
        self.spawn.spawnv.assert_not_called()

    def test_higher_precedence_desktop_forwards_to_different_copy(self):
        route = self.route()
        override = self.user / "applications" / self.desktop.name
        override.parent.mkdir(parents=True)
        override.write_text("[Desktop Entry]\nExec=flatpak run org.gnome.TextEditor\n")
        self.assertEqual(self.adapter.launch(self.item, route, stale=False).status, LaunchStatus.BLOCKED)
        self.assertEqual(self.adapter.resolve(self.item, stale=False).status, LaunchStatus.BLOCKED)
        self.spawn.spawnv.assert_not_called()

    def test_identical_replacement_changed_contents_and_symlink_are_blocked(self):
        route = self.route()
        replacement = self.binary.with_name("copy")
        replacement.write_bytes(self.binary.read_bytes())
        replacement.chmod(0o755)
        replacement.replace(self.binary)
        self.assertEqual(self.adapter.launch(self.item, route, stale=False).status, LaunchStatus.BLOCKED)
        self.binary.write_bytes(b"wrong application")
        self.assertEqual(self.adapter.resolve(self.item, stale=False).status, LaunchStatus.BLOCKED)
        self.binary.rename(replacement)
        self.binary.symlink_to(replacement)
        self.assertEqual(self.adapter.resolve(self.item, stale=False).status, LaunchStatus.BLOCKED)
        self.spawn.spawnv.assert_not_called()

    def test_owner_or_account_change_is_rechecked(self):
        route = self.route()
        self.uid.return_value = (1000, 0, 0)
        self.assertEqual(self.adapter.launch(self.item, route, stale=False).status, LaunchStatus.BLOCKED)
        self.uid.return_value = (1000,) * 3
        self.reader.unique_owners.return_value.pop(str(self.binary))
        self.assertEqual(self.adapter.launch(self.item, route, stale=False).status, LaunchStatus.BLOCKED)
        self.spawn.spawnv.assert_not_called()

    def test_cancellation_timeout_and_rejection_are_distinct(self):
        route = self.route()
        result = self.adapter.launch(self.item, route, stale=False, cancelled=lambda: True)
        self.assertEqual(result.status, LaunchStatus.CANCELLED)
        self.reader.query.side_effect = TimeoutError
        self.assertEqual(self.adapter.launch(self.item, route, stale=False).status, LaunchStatus.TIMED_OUT)
        self.spawn.spawnv.assert_not_called()
        self.reader.query.side_effect = None
        self.spawn.spawnv.side_effect = PermissionError("private error")
        result = self.adapter.launch(self.item, route, stale=False)
        self.assertEqual(result.status, LaunchStatus.REJECTED)
        self.assertNotIn("private error", result.reason)
        self.assertIsNone(result.running)
