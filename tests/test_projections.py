from contextlib import closing
from dataclasses import replace
import os
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState
from appdesk.infrastructure.persistence.projections import publish_inventory, start_scan
from appdesk.infrastructure.persistence.sqlite import open_cache


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_CACHE_HOME=root))
        self.db = self.enterContext(closing(open_cache()))
        self.root = Partition("host", "dpkg", "system", "system")

    def scan(self, *names, partition=None):
        root = partition or self.root
        generation = start_scan(self.db, root)
        records = tuple(Installation(
            key=InstallKey(root, name, "amd64"), name=name, version="1", revision="1",
            origin=None, input_format="deb", software_type="package", scope="system",
            state=InstallationState.INSTALLED, verified=True, generation=generation,
        ) for name in names)
        return ReadPage(root, generation, "all", Coverage.COMPLETE, records)

    def rows(self):
        return self.db.execute(
            "SELECT name, generation, incarnation FROM installation ORDER BY name"
        ).fetchall()

    def test_complete_empty_survives_reopen_and_rejects_late_result(self):
        self.assertTrue(publish_inventory(self.db, self.scan("editor")))
        late = self.scan("editor")
        newest = self.scan()
        self.assertTrue(publish_inventory(self.db, newest))
        with closing(open_cache()) as other:
            self.assertFalse(publish_inventory(other, late))
            self.assertFalse(publish_inventory(other, newest))
        self.assertEqual(self.rows(), [])
        self.assertTrue(publish_inventory(self.db, self.scan("editor")))
        self.assertEqual(self.rows(), [("editor", 4, 2)])

    def test_partial_failure_and_filtered_results_preserve_baseline(self):
        publish_inventory(self.db, self.scan("editor", "viewer"))
        baseline = self.rows()
        for coverage in (Coverage.INCOMPLETE, Coverage.INACCESSIBLE):
            old = self.scan()
            current = self.scan("partial") if coverage is Coverage.INCOMPLETE else self.scan()
            failed = replace(current, coverage=coverage, reason="interrupted")
            self.assertFalse(publish_inventory(self.db, failed))
            self.assertFalse(publish_inventory(self.db, old))
            self.assertFalse(publish_inventory(self.db, current))
            self.assertEqual(self.rows(), baseline)
        filtered = replace(self.scan("editor"), predicate="editor")
        self.assertFalse(publish_inventory(self.db, filtered))
        self.assertEqual(self.rows(), baseline)

    def test_independent_roots_and_ordinary_upgrade(self):
        other = replace(self.root, root_id="other")
        first = self.scan("editor", "viewer")
        publish_inventory(self.db, self.scan("editor", partition=other))
        publish_inventory(self.db, first)
        newer = self.scan("editor")
        upgraded = replace(newer.records[0], version="2")
        publish_inventory(self.db, replace(newer, records=(upgraded,)))
        self.assertEqual(self.rows(), [("editor", 1, 1), ("editor", 2, 1)])
        self.assertEqual(self.db.execute(
            "SELECT version FROM installation WHERE generation = 2").fetchone(), ("2",))

    def test_interruption_after_writes_rolls_back_rows_and_generation(self):
        publish_inventory(self.db, self.scan("old"))
        next_page = self.scan("new")
        self.db.execute("""CREATE TEMP TRIGGER interrupt BEFORE UPDATE OF published
            ON inventory_scan BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "interrupted"):
            publish_inventory(self.db, next_page)
        self.assertEqual(self.rows(), [("old", 1, 1)])
        self.assertEqual(self.db.execute("SELECT published, pending FROM inventory_scan").fetchone(),
                         (1, 1))
        self.assertEqual(self.db.execute("SELECT count(*) FROM retired_installation").fetchone(), (0,))
        self.db.execute("DROP TRIGGER interrupt")
        self.assertTrue(publish_inventory(self.db, next_page))
        self.assertEqual(self.rows(), [("new", 2, 1)])

    def test_invalid_records_do_not_replace_baseline(self):
        publish_inventory(self.db, self.scan("old"))
        page = self.scan("new")
        item = page.records[0]
        for records in ((item, item), (replace(item, generation=1),),
                        (replace(item, key=replace(item.key, partition=replace(self.root, root_id="x"))),)):
            with self.assertRaises(ValueError):
                publish_inventory(self.db, replace(page, records=records))
            self.assertEqual(self.rows(), [("old", 1, 1)])

    def test_deferred_failure_at_commit_preserves_previous_snapshot(self):
        publish_inventory(self.db, self.scan("editor"))
        page = self.scan("viewer")
        # SQLite checks this constraint only at COMMIT, after all statements succeed.
        self.db.executescript("""
            CREATE TABLE parent (id INTEGER PRIMARY KEY);
            CREATE TABLE child (id INTEGER REFERENCES parent DEFERRABLE INITIALLY DEFERRED);
            CREATE TRIGGER reject_commit AFTER INSERT ON installation
            BEGIN INSERT INTO child VALUES (1); END;
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
            publish_inventory(self.db, page)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.rows(), [("editor", 1, 1)])
        with closing(open_cache()) as other:
            self.assertEqual(other.execute("SELECT published FROM inventory_scan").fetchone(), (1,))
            self.assertEqual(other.execute("SELECT name FROM installation").fetchall(), [("editor",)])

    def test_residual_ends_occupancy_once_across_reopen(self):
        for state, expected in (("installed", 1), ("residual", 1), ("residual", 1),
                                ("installed", 2), ("broken", 2), ("installed", 2),
                                ("residual", 2), (None, None), ("installed", 3)):
            page = self.scan("editor") if state else self.scan()
            if state:
                item = replace(page.records[0], state=InstallationState(state))
                page = replace(page, records=(item,))
            with closing(open_cache()) as writer:
                self.assertTrue(publish_inventory(writer, page))
            self.assertEqual([r[2] for r in self.rows()], [expected] if state else [])

    def test_cancel_during_publication_rolls_back_every_table(self):
        self.assertTrue(publish_inventory(self.db, self.scan("editor")))
        for statement in ("INSERT OR REPLACE INTO installation", "DELETE FROM installation",
                          "UPDATE inventory_scan SET published"):
            with self.subTest(statement=statement):
                page = self.scan("replacement")
                seen = []
                self.db.set_trace_callback(
                    lambda sql: seen.append(sql) if statement in sql else None)
                try:
                    result = publish_inventory(self.db, page, cancelled=lambda: bool(seen))
                finally:
                    self.db.set_trace_callback(None)
                self.assertTrue(seen)
                self.assertFalse(result)
                self.assertEqual(self.rows(), [("editor", 1, 1)])
                self.assertEqual(self.db.execute("SELECT * FROM retired_installation").fetchall(), [])
                self.assertEqual(self.db.execute(
                    "SELECT pending, published FROM inventory_scan").fetchone(), (1, 1))

    def test_refresh_renamed_match_remains_in_full_cache(self):
        from appdesk.application.inventory import InventoryCriteria, filter_inventory
        from appdesk.infrastructure.persistence.projections import load_inventory

        def snapshot(name, *added):
            page = self.scan("apt", "other", "tool", *added)
            records = list(page.records)
            records[2] = replace(records[2], name=name)
            return replace(page, records=tuple(records))

        criteria = InventoryCriteria("java", sources={"apt"})
        self.assertTrue(publish_inventory(self.db, snapshot("Java tool")))
        late = snapshot("Java tool")
        self.assertTrue(publish_inventory(self.db, snapshot("Compiler", "libjava")))
        self.assertFalse(publish_inventory(self.db, late))
        cached = load_inventory(self.db, self.root)
        self.assertEqual({r.name for r in cached}, {"apt", "other", "Compiler", "libjava"})
        self.assertEqual([r.name for r in filter_inventory(cached, criteria)], ["libjava"])

    def test_full_disk_during_refresh_keeps_last_complete_inventory(self):
        self.assertTrue(publish_inventory(self.db, self.scan("control")))
        pending = self.scan(*(f"package-{i}" for i in range(200)))
        pages = self.db.execute("PRAGMA page_count").fetchone()[0]
        self.db.execute(f"PRAGMA max_page_count={pages}")
        with self.assertRaises(sqlite3.OperationalError) as caught:
            publish_inventory(self.db, pending)
        self.assertEqual(caught.exception.sqlite_errorcode, sqlite3.SQLITE_FULL)
        self.assertEqual(self.rows(), [("control", 1, 1)])
        self.assertEqual(self.db.execute("SELECT published FROM inventory_scan").fetchone(), (1,))
