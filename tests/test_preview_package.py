"""Build and inspect the preview without installing it on the test host."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("dpkg-deb"), "Debian tooling required")
class PreviewPackageTest(unittest.TestCase):
    def test_reproducible_read_only_payload(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        command = [sys.executable, ROOT / "packaging/debian/build.py", "--output", tmp]
        subprocess.run(command, check=True, capture_output=True)
        package, = tmp.glob("*.deb")
        expected = package.read_bytes()
        subprocess.run(command, check=True, capture_output=True)
        self.assertEqual(package.read_bytes(), expected)
        stage = tmp / "stage"
        subprocess.run(["dpkg-deb", "--raw-extract", package, stage], check=True)
        self.assertEqual([p.name for p in (stage / "DEBIAN").iterdir()], ["control"])
        control = (stage / "DEBIAN/control").read_text()
        depends = next(line for line in control.splitlines() if line.startswith("Depends:"))
        for dep in ("python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1"):
            self.assertIn(dep, depends)
        for optional in ("flatpak", "snapd"):
            self.assertNotIn(optional, depends)
        desktop = stage / "usr/share/applications/appdesk.desktop"
        self.assertIn("Exec=appdesk\n", desktop.read_text())
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate", desktop], check=True)
        self.assertEqual((stage / "usr/bin/appdesk").stat().st_mode & 0o7777, 0o755)
        payload = stage / "usr/share/appdesk"
        for path in payload.rglob("*"):
            if path.is_file():
                self.assertIn(path.suffix, {".py", ".sql"})
                self.assertEqual(path.stat().st_mode & 0o7777, 0o644)
        migrations = payload / "appdesk/infrastructure/persistence/migrations"
        self.assertEqual({path.relative_to(migrations).as_posix()
                          for path in payload.rglob("*.sql")}, {
            "cache/001_initial.sql",
            "cache/002_inventory_indexes.sql",
            "cache/003_inventory_publication.sql",
            "state/001_initial.sql",
            "state/002_journal.sql",
        })
        check = """import sys
sys.path.insert(0, sys.argv[1])
from appdesk.bootstrap import main
sys.argv = ['appdesk', '--smoke-test']
raise SystemExit(main())
"""
        result = subprocess.run([sys.executable, "-IBc", check, payload], cwd=tmp,
                                check=True, capture_output=True, text=True)
        self.assertIn("AppDesk startup OK", result.stdout)
        # Exercise SQL resources from the DEB with an older cache schema.
        migration = """import os, sys, sqlite3
from pathlib import Path
sys.path.insert(0, sys.argv[1])
os.environ["XDG_CACHE_HOME"] = str(Path.cwd() / "cache")
from appdesk.infrastructure.persistence.sqlite import cache_path, open_cache
path = cache_path()
path.parent.mkdir(mode=0o700, parents=True)
path.touch(mode=0o600)
db = sqlite3.connect(path)
db.executescript(next(Path(sys.argv[1]).rglob("cache/001_initial.sql")).read_text())
db.execute("PRAGMA user_version = 1")
db.close()
db = open_cache()
assert db.execute("PRAGMA user_version").fetchone() == (3,)
assert path.with_suffix(".v1.bak").exists()
db.close()
"""
        subprocess.run([sys.executable, "-IBc", migration, payload], cwd=tmp, check=True)
        invalid = subprocess.run([*command, "--version", "../invalid"], capture_output=True)
        self.assertNotEqual(invalid.returncode, 0)
