"""Passive access check for the native dpkg inventory reader."""

import os
from pathlib import Path


DPKG_QUERY = Path("/usr/bin/dpkg-query")
DPKG_DATABASE = Path("/var/lib/dpkg")


def probe_dpkg(*, executable: Path = DPKG_QUERY, database: Path = DPKG_DATABASE) -> bool:
    """Check only dpkg prerequisites. Let the environment probe classify I/O errors."""
    if not executable.is_file() or not os.access(executable, os.X_OK):
        return False
    status = database / "status"
    if not status.is_file():
        return False
    with status.open("rb"):
        return True
