from dataclasses import replace
import unittest

from appdesk.application.inventory import InventoryCriteria, InventoryView, SortOrder
from test_inventory_filters import item


class InventoryPagingTest(unittest.TestCase):
    def setUp(self):
        self.rows = [replace(item(name), installed_bytes=size)
                     for name, size in (("z", None), ("d", 1025), ("c", 1024),
                                        ("b", 1024), ("a", None), ("e", 0))]

    def test_storage_unknown_last_zero_and_ties(self):
        for order, expected in ((SortOrder.SMALLEST, "ebcdaz"), (SortOrder.LARGEST, "dbceaz")):
            view = InventoryView(self.rows, InventoryCriteria(sort=order), 1)
            self.assertEqual("".join(r.name for r in view.query().records), expected)

    def test_name_and_source_ties_keep_ascending_keys(self):
        rows = [replace(item(key), name=name, input_format=fmt)
                for key, name, fmt in (("c", "Zulu", "snap"), ("b", "alpha", "deb"),
                                       ("a", "ALPHA", "DEB"))]
        for order, expected in ((SortOrder.NAME_ASC, "abc"), (SortOrder.NAME_DESC, "cab"),
                                (SortOrder.SOURCE_ASC, "abc"), (SortOrder.SOURCE_DESC, "cab")):
            view = InventoryView(rows, InventoryCriteria(sort=order), 1)
            self.assertEqual("".join(r.key.native_instance for r in view.query().records), expected)

    def test_pages_match_single_sorted_result(self):
        for order in SortOrder:
            view = InventoryView(self.rows, InventoryCriteria(sort=order), 3)
            for size in (1, 2, 5, 6, 7):
                with self.subTest(order=order, size=size):
                    cursor = None
                    results = []
                    for _ in range(len(self.rows)):
                        page = view.query(cursor, limit=size)
                        self.assertEqual(page.start, len(results))
                        self.assertEqual(page.total, 6)
                        self.assertLessEqual(len(page.records), size)
                        results.extend(page.records)
                        cursor = page.next_cursor
                        if cursor is None:
                            break
                    self.assertIsNone(cursor)
                    self.assertEqual(tuple(results), view.query().records)

    def test_cursor_rejects_changed_view(self):
        criteria = InventoryCriteria(sort=SortOrder.LARGEST)
        view = InventoryView(self.rows, criteria, 4)
        cursor = view.query(limit=1).next_cursor
        self.assertEqual(cursor.value, 1025)
        self.assertFalse(cursor.unknown)
        self.assertTrue(view.query(limit=5).next_cursor.unknown)
        for changed in (replace(cursor, generation=3), replace(cursor, unknown=True),
                        replace(cursor, value=5), replace(cursor, key=item("missing").key),
                        replace(cursor, criteria=InventoryCriteria("d", sort=SortOrder.LARGEST))):
            with self.assertRaises(ValueError):
                view.query(changed)

    def test_empty_filtered_and_invalid_boundaries(self):
        view = InventoryView(self.rows, InventoryCriteria("no-match"), 2)
        self.assertEqual(view.query().records, ())
        self.assertIsNone(view.query().next_cursor)
        for invalid in (True, 1.5, -1, 0):
            with self.assertRaises(ValueError):
                view.query(limit=invalid)
        for invalid in (True, 0.0, -1, "1", 2**64):
            with self.assertRaises(ValueError):
                replace(self.rows[0], installed_bytes=invalid)

    def test_native_size_metadata_is_optional(self):
        from appdesk.application.ports.discovery import InventoryScope
        from appdesk.infrastructure.providers.debian.dpkg_inventory import parse_record
        from appdesk.infrastructure.providers.flatpak.inventory import _record as flatpak_record
        from appdesk.infrastructure.providers.snap.inventory import SNAP_HOST, _record as snap_record
        from test_flatpak_inventory import deployment
        from test_snap_inventory import snap

        scope = InventoryScope(self.rows[0].key.partition, 1)
        record = "editor\tamd64\tinstall ok installed\t1\tmisc\t"
        self.assertEqual(parse_record(record + "2", scope).installed_bytes, 2048)
        self.assertIsNone(parse_record(record + "invalid", scope).installed_bytes)
        self.assertIsNone(parse_record(record.replace("installed", "config-files") + "2", scope).installed_bytes)
        ref = deployment()
        ref.get_installed_size = lambda: 123
        root = item("editor", "flatpak").key.partition
        self.assertEqual(flatpak_record(ref, InventoryScope(root, 1)).installed_bytes, 123)
        for size, expected in ((None, None), (-1, None), (False, None), (0, 0), (257, 257),
                               (2**64 - 1, 2**64 - 1), (2**64, None)):
            row = snap_record(dict(snap(), **{"installed-size": size}), InventoryScope(SNAP_HOST, 1))
            self.assertEqual(row.installed_bytes, expected)

    def test_restore_uses_next_survivor_and_new_generation(self):
        criteria = InventoryCriteria()
        old = InventoryView(self.rows, criteria, 1)
        new = InventoryView([r for r in self.rows if r.name != "c"], criteria, 2)
        cursors, offset = new.restore(old, 2, limit=2)
        self.assertEqual(new.query(cursors[-1], limit=2).records[offset].name, "d")
        changed = InventoryView(self.rows, InventoryCriteria("b"), 3)
        self.assertEqual(changed.restore(old, 2), ([None], 0))
