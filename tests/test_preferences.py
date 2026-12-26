import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from appdesk.infrastructure.persistence.preferences import Preferences


class PreferencesTest(unittest.TestCase):
    def test_missing_and_malformed(self):
        root = self.enterContext(TemporaryDirectory())
        with patch.dict(os.environ, XDG_CONFIG_HOME=root):
            prefs = Preferences()
            self.assertEqual(prefs.path, Path(root) / "appdesk/preferences.json")
            self.assertFalse(prefs.load_dark())
            prefs.save_dark(True)
            self.assertTrue(Preferences().load_dark())
            for raw in (b"{", b"[]", b'{"theme":true}', b'{"theme":"unknown"}', b"\xff"):
                with self.subTest(raw=raw):
                    prefs.path.write_bytes(raw)
                    self.assertFalse(Preferences().load_dark())
                    self.assertEqual(prefs.path.read_bytes(), raw)

    def test_relative_config_uses_home(self):
        with patch.dict(os.environ, XDG_CONFIG_HOME="relative"):
            self.assertEqual(Preferences().path, Path.home() / ".config/appdesk/preferences.json")
