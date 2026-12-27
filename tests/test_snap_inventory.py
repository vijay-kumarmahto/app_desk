from dataclasses import replace
import os
import unittest
from unittest.mock import Mock, patch

from appdesk.application.inventory import read_inventory
from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage
from appdesk.domain.software import InstallationState
from appdesk.infrastructure.providers.snap.client import SnapdClient, SnapdResponseError
from appdesk.infrastructure.providers.snap.inventory import SNAP_HOST, SnapReader


def snap(name="editor", revision="7", status="active", **extra):
    return dict(name=name, revision=revision, status=status, version="1.0", **extra)


class SnapInventoryTest(unittest.TestCase):
    def setUp(self):
        self.client = Mock(spec=SnapdClient)
        self.reader = SnapReader(self.client)
        self.scope = InventoryScope(SNAP_HOST, 4)

    def read(self, *rows):
        self.client.list_snaps.return_value = list(rows)
        return read_inventory(self.reader, self.scope)

    def test_parallel_instances_and_tracking_channel(self):
        row = snap("editor_beta", channel="stable", **{"tracking-channel": "2/beta"})
        page = self.read(snap(), row)
        self.assertTrue(page.complete)
        by_name = {r.key.native_instance: r for r in page.records}
        self.assertEqual(set(by_name), {"editor", "editor_beta"})
        item = by_name["editor_beta"]
        self.assertEqual(item.channel, "2/beta")
        self.assertEqual(item.revision_channel, "stable")
        self.assertEqual(item.generation, 4)
        self.assertTrue(item.active)
        self.assertEqual(item.key.architecture, "unknown")
        updated = self.read(dict(row, revision=8)).records[0]
        self.assertEqual(updated.key, item.key)
        self.assertEqual(updated.revision, "8")

    def test_history_never_becomes_an_extra_installation(self):
        old = snap(revision="99", status="installed")
        for rows in ((old, snap()), (snap(), old), (snap(), snap(), old)):
            page = self.read(*rows)
            self.assertTrue(page.complete)
            self.assertEqual([r.revision for r in page.records], ["7"])

    def test_disabled_local_revision_is_still_installed(self):
        item, = self.read(snap(revision="x1", status="installed")).records
        self.assertFalse(item.active)
        self.assertTrue(item.is_installed)
        self.assertIsNone(item.channel)
        self.assertEqual(item.revision, "x1")
        broken, = self.read(snap(broken="unavailable")).records
        self.assertEqual(broken.state, InstallationState.BROKEN)

    def test_conflicting_revisions_are_incomplete(self):
        for status in ("active", "installed"):
            page = self.read(snap(status=status), snap(revision="8", status=status),
                             snap("viewer"))
            self.assertEqual(page.coverage, Coverage.INCOMPLETE)
            self.assertEqual([r.key.native_instance for r in page.records], ["viewer"])

    def test_malformed_rows_do_not_erase_valid_instances(self):
        for change in (dict(name=""), dict(name="bad/name"), dict(revision=True),
                       dict(revision="0"), dict(revision=None), dict(channel=[]),
                       dict(status="available"), dict(status=None)):
            with self.subTest(change=change):
                page = self.read(snap("viewer"), dict(snap(), **change))
                self.assertEqual(page.coverage, Coverage.INCOMPLETE)
                self.assertEqual(len(page.records), 1)

    def test_empty_and_failures(self):
        self.assertTrue(self.read().complete)
        for error, coverage in ((PermissionError, Coverage.INACCESSIBLE),
                                (FileNotFoundError, Coverage.INACCESSIBLE),
                                (TimeoutError, Coverage.INCOMPLETE),
                                (OSError, Coverage.INCOMPLETE),
                                (SnapdResponseError, Coverage.INCOMPLETE)):
            self.client.list_snaps.side_effect = error("/private/detail")
            page = self.read()
            self.assertEqual(page.coverage, coverage)
            self.assertNotIn("/private", page.reason)

    def test_scope_and_cancellation(self):
        for field in ("provider", "environment", "root_id", "scope_owner"):
            other = replace(SNAP_HOST, **{field: "other"})
            page = self.reader.inventory(InventoryScope(other, 1), None)
            self.assertEqual(page.coverage, Coverage.INACCESSIBLE)
        self.assertFalse(self.reader.inventory(self.scope, "next").complete)
        self.assertFalse(self.reader.inventory(replace(self.scope, predicate="query"), None).complete)
        self.assertFalse(read_inventory(self.reader, self.scope, cancelled=lambda: True).complete)
        self.client.list_snaps.assert_not_called()
        self.client.list_snaps.return_value = []
        scope = replace(self.scope, cancelled=lambda: self.client.list_snaps.called)
        self.assertEqual(self.reader.inventory(scope, None).coverage, Coverage.INCOMPLETE)

    @unittest.skipUnless(os.getenv("APPDESK_NATIVE_TESTS") == "1", "requires local snapd")
    def test_native_current_instances_without_cli(self):
        with patch.dict(os.environ, PATH=""):
            rows = SnapdClient().list_snaps()
            page = read_inventory(SnapReader(), self.scope)
        self.assertTrue(page.complete, page.reason)
        self.assertEqual(len(page.records), len(rows))
        self.assertEqual({(r.key.native_instance, r.revision, r.active) for r in page.records},
                         {(r["name"], str(r["revision"]), r["status"] == "active") for r in rows})

    def test_details_from_snap_metadata(self):
        row = snap(summary="Local editor", publisher={"display-name": "Editor Team"},
                   license="MIT", website="https://example.org")
        metadata = self.read(row).records[0].metadata
        self.assertEqual(metadata.description, "Local editor")
        self.assertEqual(metadata.publisher, "Editor Team")
        self.assertEqual(metadata.license, "MIT")
        self.assertIsNone(metadata.protection)
