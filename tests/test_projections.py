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
