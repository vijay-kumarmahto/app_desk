from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from appdesk.application.details import QuickAction, actions_for
from appdesk.application.inventory import InventoryCriteria, filter_inventory, link_launchers
from appdesk.application.ports.discovery import InventoryScope
from appdesk.bootstrap import build_sources
from appdesk.domain.identity import Partition
from appdesk.domain.software import InstallationState
from appdesk.infrastructure.providers.debian.dpkg_inventory import DpkgReader
from appdesk.infrastructure.providers.local import desktop_entries as desktop
from test_inventory_filters import item


class DesktopEntryTest(TestCase):
    def setUp(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        self.user = base / "user/applications"
        self.system = base / "system/applications"
        self.snap = base / "snap/applications"
        for directory in (self.user, self.system, self.snap):
            directory.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, XDG_DATA_HOME=str(self.user.parent),
                                    XDG_DATA_DIRS=f"{self.system.parent}:{self.snap.parent}"))
        self.enterContext(patch.object(desktop, "SYSTEM", self.system))
        self.enterContext(patch.object(desktop, "SNAP", self.snap))
        self.enterContext(patch.object(desktop, "_system_file", return_value=True))
        self.owners = self.enterContext(patch.object(DpkgReader, "_run", return_value=""))
        self.package = item("editor")

    def write(self, directory, filename, name, extra=""):
        path = directory / filename
        path.write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=editor %U\n{extra}")
        return path

    def entries(self):
        source = build_sources()[-1]
        report = source.scan(InventoryScope(source.partition, 1), lambda: False, None, None)
        self.assertTrue(report.complete, report.reason)
        return [row for page in report.records for row in page.records]

    def test_two_verified_aliases_leave_three_native_installations(self):
        a = self.write(self.system, "one.desktop", "Document Editor")
        b = self.write(self.system, "two.desktop", "Edit Documents")
        self.owners.return_value = f"editor:amd64: {a}\neditor: {b}\n"
        copies = [item("editor", "flatpak", scope, "Application", "flatpak")
                  for scope in ("user", "system")]
        launchers = self.entries()
        rows = link_launchers([self.package, *copies, *launchers], set())
        self.assertEqual([r.key for r in rows], [self.package.key, *(r.key for r in copies)])
        self.assertTrue(all(row.verified for row in rows))
        for text in ("document editor", "EDIT DOCUMENTS", "one.desktop", "two.desktop"):
            self.assertEqual(filter_inventory(rows, InventoryCriteria(text)), [rows[0]])
        self.assertFalse(self.package.verified_aliases)

    def test_shared_or_ambiguous_owner_cannot_grant_rights(self):
        a = self.write(self.system, "shared.desktop", "Editor")
        b = self.write(self.system, "ambiguous.desktop", "Editor")
        self.owners.return_value = f"editor, second: {a}\neditor: {b}\n"
        other = replace(self.package, key=replace(self.package.key, architecture="i386"))
        entries = self.entries()
        rows = link_launchers([self.package, other, *entries], set())
        self.assertEqual(len(rows), 4)
        for candidate in rows[2:]:
            self.assertFalse(candidate.verified)
            self.assertFalse(candidate.is_installed)
            self.assertEqual(candidate.state, InstallationState.CANDIDATE)
            self.assertEqual(actions_for(candidate.key, {candidate.key: candidate}), (QuickAction.DETAILS,))
        self.assertNotEqual(entries[0].key, entries[1].key)

    def test_hidden_and_untrusted_user_overrides_shadow_system_entries(self):
        a = self.write(self.system, "editor.desktop", "System Editor")
        b = self.write(self.system, "hidden.desktop", "Hidden")
        self.owners.return_value = f"editor: {a}\neditor: {b}\n"
        self.write(self.user, a.name, "Personal Editor", "X-SnapInstanceName=editor\n")
        (self.user / b.name).write_text("[Desktop Entry]\nHidden=true\n")
        (self.user / "link.desktop").symlink_to(a)
        entries = self.entries()
        self.assertEqual([r.name for r in entries], ["Personal Editor"])
        self.assertIsNone(entries[0].owner)
        self.assertEqual(entries[0].scope, "user")

    def test_snap_alias_is_specific_to_parallel_instance(self):
        self.write(self.snap, "editor_beta_edit.desktop", "Beta", "X-SnapInstanceName=editor_beta\n")
        entry, = self.entries()
        snap = item("editor_beta", "snapd", fmt="snap")
        root = Partition("host", "snapd", "snap-host", "system")
        snap = replace(snap, key=replace(snap.key, partition=root))
        rows = link_launchers([self.package, snap, entry], set())
        self.assertEqual(len(rows), 2)
        self.assertIn("Beta", rows[1].verified_aliases)
        self.assertFalse(rows[0].verified_aliases)
        for stale in ({snap.key}, {entry.key}):
            self.assertEqual(link_launchers([snap, entry], stale), [snap, entry])

    def test_failed_ownership_lookup_retains_candidate(self):
        self.write(self.system, "editor.desktop", "Local editor")
        self.owners.side_effect = PermissionError
        candidate, = self.entries()
        self.assertIsNone(candidate.owner)
        self.assertFalse(candidate.verified)

    def test_unreadable_directory_does_not_hide_other_roots(self):
        self.write(self.user, "personal.desktop", "Personal")
        scandir = os.scandir

        def scan(directory):
            if directory == self.system:
                raise PermissionError
            return scandir(directory)

        source = build_sources()[-1]
        with patch.object(desktop.os, "scandir", side_effect=scan):
            report = source.scan(InventoryScope(source.partition, 1), lambda: False, None, None)
        self.assertFalse(report.complete)
        self.assertIn("inaccessible", report.reason)
        self.assertEqual([r.name for p in report.records for r in p.records], ["Personal"])

    def test_launcher_command_is_never_executed(self):
        marker = self.user / "marker"
        path = self.user / "local.desktop"
        path.write_text(f"[Desktop Entry]\nType=Application\nName=Éditeur\nExec=touch {marker}\n")
        (self.user / "bad.desktop").write_bytes(b"\xff")
        candidate, = self.entries()
        self.assertEqual(candidate.name, "Éditeur")
        self.assertFalse(marker.exists())
