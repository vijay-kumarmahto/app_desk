import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile
import unittest


class StartupTest(unittest.TestCase):
    def test_launchers(self):
        launcher = Path(sysconfig.get_path("scripts")) / "appdesk"
        with tempfile.TemporaryDirectory() as directory:
            # Fail even if startup catches a missing optional binding.
            guard = Path(directory) / "sitecustomize.py"
            guard.write_text("""
import os
import sys

class BlockProviders:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'apt', 'apt_pkg', 'gi', 'snapd', 'rpm', 'pyalpm'}:
            os._exit(91)
        if fullname == 'appdesk.providers':
            os._exit(91)

sys.meta_path.insert(0, BlockProviders())
""")
            def run(*args):
                return subprocess.run(
                    args, cwd=directory, capture_output=True, text=True, timeout=10,
                    env={**os.environ, "PYTHONPATH": directory},
                )

            self.assertEqual(run(sys.executable, "-c", "import gi").returncode, 91)
            for command in ([launcher], [sys.executable, "-m", "appdesk"]):
                with self.subTest(command=command):
                    result = run(*command, "--smoke-test")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, "AppDesk startup OK\n")
                    invalid = run(*command, "--invalid")
                    self.assertEqual(invalid.returncode, 2)
                    self.assertIn("unrecognized arguments", invalid.stderr)
