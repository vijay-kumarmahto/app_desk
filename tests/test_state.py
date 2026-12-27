from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.infrastructure.persistence import sqlite


class StateTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(self.root / "state"),
                                     XDG_CONFIG_HOME=str(self.root / "config"),
                                     XDG_CACHE_HOME=str(self.root / "cache")))
        # Temporary directories can be on tmpfs. Exercise mount policy separately.
        self.mount = self.enterContext(patch.object(sqlite, "_filesystem", return_value="ext4"))
        self.path = self.root / "state/appdesk/state.db"
        self.marker = self.root / "config/appdesk/state-id"

    def initialize(self):
        with closing(sqlite.open_state(initialize=True)) as db:
            return db.execute("SELECT store_id FROM state_identity").fetchone()[0]

    def test_explicit_setup_and_durable_reopen(self):
        with self.assertRaises(sqlite.StateUnavailable):
            sqlite.open_state()
        self.assertFalse(self.path.exists())
        identity = self.initialize()
        self.assertEqual(self.marker.read_text(), identity)
        for file in (self.path, self.marker):
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        self.assertFalse(sqlite.cache_path().exists())
        with closing(sqlite.open_state()) as db:
            self.assertEqual(db.execute("SELECT store_id FROM state_identity").fetchone(), (identity,))
            for pragma, value in (("foreign_keys", 1), ("synchronous", 2),
                                  ("journal_mode", "delete"), ("user_version", 2)):
                self.assertEqual(db.execute(f"PRAGMA {pragma}").fetchone(), (value,))
        with self.assertRaises(sqlite.StateUnavailable):
            self.initialize()

    def test_lost_database_never_rebuilt_and_inventory_survives(self):
        self.initialize()
        self.path.unlink()
        for initialize in (False, True):
            with self.assertRaises(sqlite.StateUnavailable):
                sqlite.open_state(initialize=initialize)
        self.assertFalse(self.path.exists())
        with closing(sqlite.open_cache()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM installation").fetchone(), (0,))

    def test_backup_alone_prevents_fresh_setup(self):
        self.path.parent.mkdir(mode=0o700, parents=True)
        self.path.with_suffix(".v1.bak").touch(mode=0o600)
        with self.assertRaises(sqlite.StateUnavailable):
            self.initialize()
        self.assertFalse(self.path.exists())

    def test_marker_missing_or_changed(self):
        self.initialize()
        self.marker.write_text("0" * 32)
        with self.assertRaises(sqlite.StateUnavailable):
            sqlite.open_state()
        self.marker.unlink()
        for initialize in (False, True):
            with self.assertRaises(sqlite.StateUnavailable):
                sqlite.open_state(initialize=initialize)

    def test_untrusted_storage(self):
        for mount in ("nfs4", "cifs", "tmpfs", "unknown"):
            self.mount.return_value = mount
            with self.assertRaises(sqlite.StateUnavailable):
                self.initialize()
            self.assertFalse(self.path.exists())
        self.mount.return_value = "ext4"
        self.initialize()
        self.path.parent.chmod(0o755)
        with self.assertRaises(sqlite.StateUnavailable):
            sqlite.open_state()
        self.path.parent.chmod(0o700)
        self.path.chmod(0o644)
        with self.assertRaises(sqlite.StateUnavailable):
            sqlite.open_state()

    def test_symlink_and_orphan_journal(self):
        self.path.parent.mkdir(mode=0o700, parents=True)
        journal = self.path.with_name("state.db-journal")
        journal.touch(mode=0o600)
        with self.assertRaises(sqlite.StateUnavailable):
            self.initialize()
        journal.unlink()
        self.initialize()
        journal.symlink_to(self.marker)
        with self.assertRaises(sqlite.StateUnavailable):
            sqlite.open_state()

    def test_corrupt_empty_and_newer_state_preserved(self):
        self.initialize()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA user_version = 99")
        for content in (self.path.read_bytes(), b"broken", b""):
            self.path.write_bytes(content)
            with self.assertRaises(sqlite.StateUnavailable):
                sqlite.open_state()
            self.assertEqual(self.path.read_bytes(), content)

    def test_migration_backup_and_rollback(self):
        self.initialize()
        script = self.root / "003_test.sql"
        script.write_text("CREATE TABLE pending (id INTEGER); INVALID SQL;")
        with patch.object(sqlite, "_STATE_MIGRATIONS", self.root), patch.object(
                sqlite, "_STATE_SCRIPTS", (*sqlite._STATE_SCRIPTS, script.name)):
            with self.assertRaises(sqlite.StateUnavailable):
                sqlite.open_state()
        self.assertTrue(self.path.with_suffix(".v2.bak").is_file())
        with closing(sqlite.open_state()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (2,))
            self.assertFalse(db.execute("SELECT name FROM sqlite_schema WHERE name='pending'").fetchall())
