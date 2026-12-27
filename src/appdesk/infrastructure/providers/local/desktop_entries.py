"""Read XDG application launchers without evaluating commands or claiming files."""

import os
from pathlib import Path
import stat
from subprocess import TimeoutExpired

from gi.repository import GLib

from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import DesktopEntry, InstallationState


SYSTEM = Path("/usr/share/applications")
SNAP = Path("/var/lib/snapd/desktop/applications")
_MAX_BYTES = 256 * 1024
_MAX_ENTRIES = 4096


def application_roots():
    """Highest precedence first. Only inspect the signed-in user's XDG home."""
    home = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not home.is_absolute():
        home = Path.home() / ".local/share"
    directories = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    seen = set()
    for base in (home, *map(Path, directories.split(":"))):
        directory = base / "applications"
        if not base.is_absolute() or directory in seen:
            continue
        seen.add(directory)
        owner = f"uid:{os.geteuid()}" if base == home else "system"
        yield Partition("host", "desktop", str(directory), owner)


def _system_file(path, info):
    # Compare with the system tree owner, also in a mapped UID namespace.
    directory = path.parent.lstat()
    return (stat.S_ISDIR(directory.st_mode) and
            directory.st_uid == info.st_uid == Path("/usr").stat().st_uid and
            not (directory.st_mode | info.st_mode) & 0o022)


def _entry(path, scope, owners):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None
        data = file.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES or b"\0" in data or not path.name.isprintable():
        raise ValueError("Invalid launcher")
    config = GLib.KeyFile()
    config.load_from_data(data.decode("utf-8"), len(data), GLib.KeyFileFlags.NONE)
    group = "Desktop Entry"
    keys = set(config.get_keys(group)[0])
    if "Hidden" in keys and config.get_boolean(group, "Hidden"):
        return None
    if config.get_string(group, "Type") != "Application":
        return None
    name = config.get_locale_string(group, "Name", None).strip()
    if not name or not name.isprintable():
        raise ValueError("Missing launcher name")
    if not (("Exec" in keys and config.get_string(group, "Exec").strip()) or
            ("DBusActivatable" in keys and config.get_boolean(group, "DBusActivatable"))):
        return None

    system = scope.partition.scope_owner == "system"
    owner = None
    if system and path.parent in (SYSTEM, SNAP) and _system_file(path, info):
        if path.parent == SYSTEM:
            owner = owners.get(str(path))
        elif path.parent == SNAP and "X-SnapInstanceName" in keys:
            instance = config.get_string(group, "X-SnapInstanceName")
            if instance and path.name.startswith(instance + "_"):
                owner = ("snapd", instance, None)
    return DesktopEntry(
        key=InstallKey(scope.partition, path.name, "unknown"), name=name, version=None,
        revision=None, origin=None, input_format=None, software_type="Launcher",
        scope="system" if system else "user", state=InstallationState.CANDIDATE,
        verified=False, generation=scope.generation, owner=owner,
    )


class DesktopReader:
    def __init__(self, seen, desktop_owners):
        self.seen = seen
        self.desktop_owners = desktop_owners

    def inventory(self, scope, cursor):
        args = scope.partition, scope.generation, scope.predicate
        directory = Path(scope.partition.root_id)
        if (scope.partition.provider != "desktop" or not directory.is_absolute()
                or cursor is not None or scope.predicate != "all"):
            raise ValueError("Expected a complete launcher directory")
        entries = []
        warnings = []
        owners = None
        try:
            with os.scandir(directory) as files:
                for index, file in enumerate(files):
                    if scope.cancelled() or index >= _MAX_ENTRIES:
                        return ReadPage(*args, Coverage.INCOMPLETE, reason="Launcher scan interrupted.")
                    if not file.name.endswith(".desktop") or file.name in self.seen:
                        continue
                    # Hidden and unreadable higher-priority files shadow lower copies.
                    self.seen.add(file.name)
                    if file.is_symlink():
                        continue
                    if directory == SYSTEM and owners is None:
                        try:
                            owners = self.desktop_owners(scope.cancelled)
                        except (OSError, ValueError, RuntimeError, OverflowError, TimeoutExpired):
                            warnings.append("Desktop package ownership unavailable.")
                            owners = {}
                    try:
                        entry = _entry(Path(file.path), scope, owners)
                    except (OSError, ValueError, GLib.Error):
                        warnings.append("Some desktop entries could not be read.")
                        continue
                    if entry:
                        entries.append(entry)
        except FileNotFoundError:
            pass  # Optional XDG directory.
        except OSError:
            return ReadPage(*args, Coverage.INACCESSIBLE, reason="Launcher directory inaccessible.")
        return ReadPage(*args, Coverage.COMPLETE, tuple(entries),
                        diagnostics=tuple(dict.fromkeys(warnings)))
