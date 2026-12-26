"""Per-user appearance preferences."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


class Preferences:
    def __init__(self):
        root = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        if not root.is_absolute():
            root = Path.home() / ".config"
        self.path = root / "appdesk" / "preferences.json"

    def load_dark(self) -> bool:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return False
        return isinstance(data, dict) and data.get("theme") == "dark"

    def save_dark(self, dark: bool) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False)
        try:
            with tmp:
                json.dump({"theme": "dark" if dark else "light"}, tmp)
            os.replace(tmp.name, self.path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
