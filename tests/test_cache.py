from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.infrastructure.persistence import sqlite


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_CACHE_HOME=str(self.root / "cache"),
                                     XDG_STATE_HOME=str(self.root / "state")))
        self.path = self.root / "cache/appdesk/cache.db"

    def test_cold_creation_and_reopen(self):
        for _ in range(2):
            with closing(sqlite.open_cache()) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))
                self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone(), (1,))
                self.assertEqual(db.execute("SELECT count(*) FROM installation").fetchone(), (0,))
                indexes = {r[1] for r in db.execute("PRAGMA index_list(installation)")}
                self.assertTrue({"installation_name", "installation_partition"} <= indexes)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        self.assertFalse((self.root / "state").exists())

    def test_relative_override_uses_home(self):
        with patch.dict(os.environ, HOME=str(self.root), XDG_CACHE_HOME="relative"):
            self.assertEqual(sqlite.cache_path(), self.root / ".cache/appdesk/cache.db")

    def create_v1(self):
        with patch.object(sqlite, "_SCRIPTS", ("001_initial.sql",)):
            with closing(sqlite.open_cache()) as db, db:
                db.execute("""INSERT INTO installation
                    (install_key, partition, name, normalized_name, normalized_native_id,
                     software_type, scope, state, incarnation, verified, generation, observed_at_utc)
                    VALUES ('key', 'root', 'Editor', 'editor', 'editor', 'app', 'system',
                            'installed', 1, 1, 7, '2026-12-27T00:00:00Z')""")

    def test_migration_preserves_rows_and_backup(self):
        self.create_v1()
        with closing(sqlite.open_cache()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))
            self.assertEqual(db.execute("SELECT name, stale FROM installation").fetchone(),
                             ("Editor", 1))
        with closing(sqlite3.connect(self.path.with_suffix(".v1.bak"))) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone(), (1,))
            self.assertEqual(backup.execute("SELECT name FROM installation").fetchone(), ("Editor",))

    def test_failed_migration_rolls_back(self):
        self.create_v1()
        (self.root / "002_inventory_indexes.sql").write_text("DROP TABLE installation; INVALID;")
        with patch.object(sqlite, "_MIGRATIONS", self.root), self.assertRaises(sqlite3.OperationalError):
            sqlite.open_cache()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT name FROM installation").fetchone(), ("Editor",))

    def test_corrupt_cache_rebuild_leaves_state_untouched(self):
        state = self.root / "state/appdesk/state.db"
        state.parent.mkdir(parents=True)
        state.write_bytes(b"durable state")
        before = state.stat()
        sqlite.open_cache().close()
        self.path.write_bytes(b"not a SQLite file")
        with closing(sqlite.open_cache()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM installation").fetchone(), (0,))
        self.assertEqual(next(self.path.parent.glob("corrupt-*/cache.db")).read_bytes(),
                         b"not a SQLite file")
        self.assertEqual(state.read_bytes(), b"durable state")
        self.assertEqual(state.stat().st_mtime_ns, before.st_mtime_ns)

    def test_newer_schema_is_not_rebuilt(self):
        with closing(sqlite.open_cache()) as db:
            db.execute("PRAGMA user_version = 99")
        with self.assertRaises(ValueError):
            sqlite.open_cache()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (99,))

    def test_refuse_link_to_state(self):
        state = self.root / "state.db"
        state.write_bytes(b"untouched")
        self.path.parent.mkdir(mode=0o700, parents=True)
        self.path.symlink_to(state)
        with self.assertRaises(PermissionError):
            sqlite.open_cache()
        self.assertEqual(state.read_bytes(), b"untouched")

    def test_missing_inventory_table_rebuilds(self):
        with closing(sqlite.open_cache()) as db:
            db.execute("DROP TABLE installation")
        with closing(sqlite.open_cache()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM installation").fetchone(), (0,))

    def test_busy_cache_is_not_rebuilt(self):
        with closing(sqlite.open_cache()) as db:
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError) as caught:
                sqlite.open_cache()
            self.assertEqual(caught.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
            self.assertFalse(list(self.path.parent.glob("corrupt-*")))

    def test_v2_migration_preserves_inventory_generation(self):
        self.create_v1()
        with patch.object(sqlite, "_SCRIPTS", sqlite._SCRIPTS[:2]):
            with closing(sqlite.open_cache()) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (2,))
        with closing(sqlite.open_cache()) as db:
            self.assertEqual(db.execute(
                "SELECT partition, generation, pending, published FROM inventory_scan"
            ).fetchall(), [("root", 7, 0, 7)])

    def test_incomplete_schema_is_quarantined_and_reusable(self):
        from appdesk.infrastructure.persistence.projections import start_scan
        from appdesk.domain.identity import Partition

        root = Partition("host", "dpkg", "system", "system")
        for statement in ("DROP TABLE inventory_scan", "DROP TABLE retired_installation",
                          "ALTER TABLE installation DROP COLUMN revision",
                          "ALTER TABLE inventory_scan DROP COLUMN pending",
                          "ALTER TABLE retired_installation RENAME COLUMN incarnation TO old"):
            with self.subTest(statement=statement), patch.dict(
                    os.environ, XDG_CACHE_HOME=str(self.root / statement)):
                directory = sqlite.cache_path().parent
                with closing(sqlite.open_cache()) as db:
                    db.execute(statement)
                before = set(directory.glob("corrupt-*"))
                for expected in (1, 2):
                    with closing(sqlite.open_cache()) as db:
                        self.assertEqual(start_scan(db, root), expected)
                self.assertEqual(len(set(directory.glob("corrupt-*")) - before), 1)
