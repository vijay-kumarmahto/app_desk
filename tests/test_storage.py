from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from appdesk.domain.accounting import (
    MeasurementMethod,
    MeasurementQuality,
    ResourceCategory,
    account_resources,
)
from appdesk.domain.evidence import Coverage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.infrastructure.linux import storage


def key(name, *, root="user", provider="flatpak", environment="host"):
    return InstallKey(Partition(environment, provider, root, "uid:1000"),
                      name, "amd64")


class StorageTest(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.base / "data"
        self.root.mkdir()
        self.owner = key("org.example.First")
        self.other = key("org.example.Second")
        self.owners = frozenset({self.owner, self.other})

    def measure(self, root=None, **options):
        defaults = dict(scan_id="scan-1", category=ResourceCategory.DATA,
                        owners=self.owners)
        defaults.update(options)
        return storage.measure_root(root or self.root, **defaults)

    def file(self, relative, data=b"x" * 200_000):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    @staticmethod
    def blocks(path):
        return path.lstat().st_blocks * 512

    def test_hard_links_count_once_and_measurement_is_read_only(self):
        first = self.file("nested/a.bin")
        duplicate = self.root / "nested/b.bin"
        os.link(first, duplicate)
        sparse = self.root / "sparse.bin"
        with sparse.open("wb") as stream:
            stream.truncate(4 * 1024 * 1024)
        symlink = self.root / "link"
        symlink.symlink_to("nested")
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "ignored.bin").write_bytes(b"y" * 500_000)

        before = {
            path: (path.lstat().st_ino, path.lstat().st_mtime_ns,
                   path.read_bytes() if path.is_file() and not path.is_symlink() else None)
            for path in (first, duplicate, sparse)
        }
        result = self.measure()

        self.assertTrue(result.complete)
        self.assertEqual(result.coverage, Coverage.COMPLETE)
        self.assertIsNone(result.reason)
        self.assertEqual(result.diagnostics, ())
        self.assertEqual(result.evidence.scan_id, "scan-1")
        self.assertEqual(result.evidence.resource_id,
                         f"filesystem:{os.path.normpath(self.root)}")
        self.assertEqual(result.evidence.category, ResourceCategory.DATA)
        self.assertEqual(result.evidence.owners, self.owners)
        self.assertEqual(result.evidence.method, MeasurementMethod.FILESYSTEM)
        self.assertEqual(result.evidence.quality, MeasurementQuality.VERIFIED)
        self.assertEqual(result.allocated_bytes,
                         self.blocks(first) + self.blocks(sparse) + self.blocks(symlink))
        self.assertEqual(result.files, 3)
        self.assertEqual(result.directories, 2)
        self.assertEqual(result.hard_links, 1)
        self.assertEqual(result.skipped_mounts, 0)
        self.assertGreaterEqual(result.elapsed_seconds, 0)
        for path, state in before.items():
            self.assertEqual(
                (path.lstat().st_ino, path.lstat().st_mtime_ns,
                 path.read_bytes() if not path.is_symlink() else None),
                state,
            )

    def test_denied_subtree_marks_partial_and_keeps_known_bytes(self):
        visible = self.file("visible.bin")
        self.file("private/secret.bin")
        real_open = os.open

        def denied(path, flags, *args, **kwargs):
            if path == "private" and kwargs.get("dir_fd") is not None:
                raise PermissionError("denied marker")
            return real_open(path, flags, *args, **kwargs)

        with patch.object(storage.os, "open", side_effect=denied):
            result = self.measure()

        self.assertEqual(result.coverage, Coverage.INCOMPLETE)
        self.assertFalse(result.complete)
        self.assertEqual(result.reason, "Some entries could not be inspected.")
        self.assertEqual(result.diagnostics,
                         ("An inaccessible directory was skipped.",))
        self.assertEqual(result.allocated_bytes, self.blocks(visible))
        self.assertEqual(result.evidence.quality, MeasurementQuality.ESTIMATED)
        self.assertEqual(result.files, 1)
        self.assertEqual(result.directories, 1)
        self.assertNotIn("denied marker", result.reason)

    def test_unavailable_root_is_inaccessible_with_unknown_bytes(self):
        missing = self.base / "missing"
        result = self.measure(missing)
        self.assertEqual(result.coverage, Coverage.INACCESSIBLE)
        self.assertIsNone(result.allocated_bytes)
        self.assertEqual(result.evidence.quality, MeasurementQuality.UNKNOWN)
        self.assertEqual(result.reason, "Root directory is inaccessible.")
        self.assertEqual(result.files, 0)

        with patch.object(storage.os, "open", side_effect=PermissionError):
            result = self.measure()
        self.assertEqual(result.coverage, Coverage.INACCESSIBLE)
        self.assertIsNone(result.allocated_bytes)
        self.assertEqual(result.reason, "Root directory is inaccessible.")

        target = self.file("target.bin")
        link = self.base / "root-link"
        link.symlink_to(self.root, target_is_directory=True)
        result = self.measure(link)
        self.assertEqual(result.coverage, Coverage.INACCESSIBLE)
        self.assertIsNone(result.allocated_bytes)
        self.assertTrue(target.exists())

    def test_links_and_unexpected_mounts_are_not_traversed(self):
        visible = self.file("visible.bin")
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "outside.bin").write_bytes(b"z" * 300_000)
        link = self.root / "outside-link"
        link.symlink_to(outside, target_is_directory=True)
        mount = self.root / "mount"
        mount.mkdir()
        (mount / "hidden.bin").write_bytes(b"m" * 300_000)
        real_stat = os.stat

        def mounted(path, *args, **kwargs):
            info = real_stat(path, *args, **kwargs)
            if path == "mount":
                return SimpleNamespace(
                    st_mode=info.st_mode, st_ino=info.st_ino,
                    st_dev=info.st_dev + 1, st_blocks=info.st_blocks,
                )
            return info

        with patch.object(storage.os, "stat", side_effect=mounted):
            result = self.measure()

        self.assertEqual(result.coverage, Coverage.INCOMPLETE)
        self.assertEqual(result.reason, "An unexpected mount was skipped.")
        self.assertIn("Skipped an unexpected mount.", result.diagnostics)
        self.assertEqual(result.skipped_mounts, 1)
        self.assertEqual(result.allocated_bytes,
                         self.blocks(visible) + self.blocks(link))
        self.assertEqual(result.evidence.quality, MeasurementQuality.ESTIMATED)
        self.assertEqual(result.files, 2)
        self.assertEqual(result.directories, 1)

    def test_same_device_mount_id_is_not_traversed(self):
        visible = self.file("visible.bin")
        mount = self.root / "bind"
        mount.mkdir()
        (mount / "hidden.bin").write_bytes(b"b" * 300_000)
        root_inode = self.root.stat().st_ino
        mount_inode = mount.stat().st_ino

        def mount_ids(fd):
            inode = os.fstat(fd).st_ino
            return 2 if inode == mount_inode else (1 if inode == root_inode else None)

        with patch.object(storage, "_mount_id", side_effect=mount_ids):
            result = self.measure()

        self.assertEqual(result.coverage, Coverage.INCOMPLETE)
        self.assertEqual(result.reason, "An unexpected mount was skipped.")
        self.assertEqual(result.skipped_mounts, 1)
        self.assertEqual(result.allocated_bytes, self.blocks(visible))
        self.assertEqual(result.files, 1)

    def test_entry_depth_deadline_and_cancellation_bounds(self):
        files = [self.file(f"file-{index}.bin", b"a" * 100_000)
                 for index in range(3)]
        same_size = {self.blocks(path) for path in files}

        limited = self.measure(max_entries=1)
        self.assertEqual(limited.coverage, Coverage.INCOMPLETE)
        self.assertEqual(limited.reason, "Measurement limit reached.")
        self.assertIn("The entry limit stopped traversal.", limited.diagnostics)
        self.assertEqual(limited.files, 1)
        self.assertIn(limited.allocated_bytes, same_size)

        exact = self.measure(max_entries=3)
        self.assertTrue(exact.complete)
        self.assertEqual(exact.files, 3)
        self.assertEqual(exact.allocated_bytes, self.blocks(files[0]) * 3)

        self.file("nested/deep.bin")
        shallow = self.measure(max_depth=0)
        self.assertEqual(shallow.coverage, Coverage.INCOMPLETE)
        self.assertEqual(shallow.reason, "Measurement limit reached.")
        self.assertIn("The depth limit stopped traversal.", shallow.diagnostics)
        self.assertEqual(shallow.directories, 1)

        cancel_root = self.base / "cancel"
        cancel_root.mkdir()
        cancel_files = [cancel_root / f"cancel-{index}.bin" for index in range(2)]
        for path in cancel_files:
            path.write_bytes(b"c" * 100_000)
        calls = 0

        def cancel_after_two():
            nonlocal calls
            calls += 1
            return calls > 2

        partial = self.measure(cancel_root, max_entries=100, max_depth=64,
                               cancelled=cancel_after_two)
        self.assertEqual(partial.coverage, Coverage.INCOMPLETE)
        self.assertEqual(partial.reason, "Measurement cancelled.")
        self.assertEqual(partial.evidence.quality, MeasurementQuality.ESTIMATED)
        self.assertEqual(partial.files, 1)
        self.assertEqual(partial.allocated_bytes, self.blocks(cancel_files[0]))

        cancelled = self.measure(cancelled=lambda: True)
        self.assertEqual(cancelled.coverage, Coverage.INCOMPLETE)
        self.assertEqual(cancelled.reason, "Measurement cancelled.")
        self.assertIsNone(cancelled.allocated_bytes)
        self.assertEqual(cancelled.evidence.quality, MeasurementQuality.UNKNOWN)
        self.assertEqual(cancelled.files, 0)

        expired = self.measure(deadline=monotonic() - 1)
        self.assertEqual(expired.coverage, Coverage.INCOMPLETE)
        self.assertEqual(expired.reason, "Measurement deadline exceeded.")
        self.assertIsNone(expired.allocated_bytes)

    def test_resource_evidence_joins_accounting(self):
        self.file("shared.bin", b"s" * 120_000)
        first = self.measure(category=ResourceCategory.DATA)
        second = self.measure(root=os.path.normpath(self.root) + "/",
                              category=ResourceCategory.DATA)
        self.assertEqual(first.evidence.resource_id, second.evidence.resource_id)
        account = account_resources((first.evidence, second.evidence))
        self.assertEqual(len(account.resources), 1)
        self.assertEqual(account.resources[0].owners, self.owners)
        self.assertEqual(account.totals.shared_verified_bytes,
                         first.allocated_bytes)
        self.assertEqual(account.exclusive_bytes, 0)
        filtered = account.for_owner(self.owner)
        self.assertEqual(filtered.shared_bytes, first.allocated_bytes)

    def test_invalid_inputs_are_rejected(self):
        cases = [
            (("relative/path",), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                     owners=None)),
            ((self.root,), dict(scan_id=" ", category=ResourceCategory.DATA,
                                owners=None)),
            ((self.root,), dict(scan_id="scan-1", category="data", owners=None)),
            ((self.root,), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                owners={self.owner})),
            ((self.root,), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                owners=None, max_entries=0)),
            ((self.root,), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                owners=None, max_entries=True)),
            ((self.root,), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                owners=None, max_depth=-1)),
            ((self.root,), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                owners=None, deadline=float("inf"))),
            ((self.root,), dict(scan_id="scan-1", category=ResourceCategory.DATA,
                                owners=None, cancelled=True)),
        ]
        for args, options in cases:
            with self.subTest(args=args, options=options):
                with self.assertRaises((TypeError, ValueError)):
                    storage.measure_root(*args, **options)
        with self.assertRaises((TypeError, ValueError)):
            storage.measure_root(b"/tmp", scan_id="scan-1",
                                 category=ResourceCategory.DATA, owners=None)
        with self.assertRaises(ValueError):
            storage.measure_root(str(self.root) + "\0", scan_id="scan-1",
                                 category=ResourceCategory.DATA, owners=None)
        result = self.measure()
        with self.assertRaises(ValueError):
            replace(result, reason="unexpected reason")
        with self.assertRaises(ValueError):
            replace(result, files=-1)
        with self.assertRaises(ValueError):
            replace(result, diagnostics=("",))


if __name__ == "__main__":
    unittest.main()
