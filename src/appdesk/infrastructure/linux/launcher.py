"""Worker-only, direct launch of the qualified native Text Editor build."""

from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
import stat
from subprocess import TimeoutExpired
from time import monotonic

from gi.repository import Gio, GLib

from appdesk.application.ports.desktop import LaunchResult, LaunchRoute, LaunchStatus
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import InstallationState
from appdesk.infrastructure.environment import probe_environment
from appdesk.infrastructure.providers.debian.dpkg_inventory import DpkgReader
from appdesk.infrastructure.providers.local.desktop_entries import application_roots


_KEY = InstallKey(Partition("host", "dpkg", "system", "system"), "gnome-text-editor", "amd64")
_VERSION = "50.1-0ubuntu0.1"
_SYSTEM = Path("/usr")
_BINARY = _SYSTEM / "bin/gnome-text-editor"
_DESKTOP = _SYSTEM / "share/applications/org.gnome.TextEditor.desktop"
# The reviewed desktop entry permits D-Bus activation, which could forward to
# another copy. Only this binary's direct --standalone route is qualified.
_BINARY_SHA256 = "7fb2ef38334b1b11525c7aa8b115b48ad3b7f09f7fc482ddcf3f71ddccb0e229"
_DESKTOP_SHA256 = "de9b0d028f44f67bd6ec744a979fed003ba098276db5f69384bd2268df2ee306"
_FORMAT = r"${Package}\t${Architecture}\t${Status}\t${Version}\t${Essential}\t${Protected}\n"


def _current_desktop():
    for root in application_roots():
        candidate = Path(root.root_id) / _DESKTOP.name
        try:
            candidate.lstat()
        except FileNotFoundError:
            continue
        return candidate == _DESKTOP and root.scope_owner == "system"
    return False


def _open_checked(stack, path, expected):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != _SYSTEM.stat().st_uid
            or info.st_mode & (stat.S_ISUID | stat.S_ISGID | 0o022)
            or info.st_size > 2 * 1024 * 1024):
        raise ValueError("Untrusted launch file")
    with os.fdopen(os.dup(fd), "rb") as stream:
        if sha256(stream.read(info.st_size + 1)).hexdigest() != expected:
            raise ValueError("Launch file changed")
    return fd, (info.st_dev, info.st_ino, info.st_ctime_ns)


def _spawn(fd):
    # Execute the checked inode, even if the pathname is replaced after validation.
    launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
    launcher.take_fd(os.dup(fd), 3)
    try:
        return launcher.spawnv(["/proc/self/fd/3", "--standalone"])
    finally:
        launcher.close()


class LinuxLauncher:
    def supports(self, item):
        return (item.verified and item.state is InstallationState.INSTALLED
                and item.key == _KEY and item.scope == "system" and item.input_format == "deb"
                and item.version == _VERSION and item.revision == _VERSION
                and _DESKTOP.name in item.verified_aliases and not item.metadata.protection)

    def resolve(self, item, *, stale, cancelled=lambda: False) -> LaunchRoute | LaunchResult:
        return self._check(item, stale, cancelled, None)

    def launch(self, item, route, *, stale, cancelled=lambda: False) -> LaunchResult:
        if not isinstance(route, LaunchRoute):
            return LaunchResult(item.key, LaunchStatus.BLOCKED, "No verified launch route.")
        return self._check(item, stale, cancelled, route)

    def _check(self, item, stale, cancelled, requested):
        blocked = LaunchResult(item.key, LaunchStatus.BLOCKED, "No verified route for this installation.")
        aborted = LaunchResult(item.key, LaunchStatus.CANCELLED, "Launch cancelled.")
        timeout = LaunchResult(item.key, LaunchStatus.TIMED_OUT, "Launch verification timed out. Retry.")
        if cancelled():
            return aborted
        if stale or not self.supports(item):
            return blocked
        env = probe_environment("host", item.generation, {})
        if env.environment != "host" or not env.uid or os.getresuid() != (env.uid,) * 3:
            return blocked
        deadline = monotonic() + 3
        reader = DpkgReader(timeout=3, max_bytes=65536)
        with ExitStack() as stack:
            try:
                if not _current_desktop():
                    return blocked
                output = reader.query(deadline, cancelled, _FORMAT, "--", "gnome-text-editor:amd64")
                if cancelled():
                    return aborted
                if output != f"gnome-text-editor\tamd64\tinstall ok installed\t{_VERSION}\tno\tno\n":
                    return blocked
                paths = (str(_BINARY), str(_DESKTOP))
                owners = reader.unique_owners(deadline, cancelled, *paths)
                if cancelled():
                    return aborted
                if any(owners.get(path) not in (("dpkg", _KEY.native_instance, None),
                                                ("dpkg", _KEY.native_instance, "amd64"))
                       for path in paths):
                    return blocked
                fd, binary = _open_checked(stack, _BINARY, _BINARY_SHA256)
                _, desktop = _open_checked(stack, _DESKTOP, _DESKTOP_SHA256)
                if not os.access(_BINARY, os.X_OK) or not _current_desktop():
                    return blocked
            except (TimeoutError, TimeoutExpired):
                return timeout
            except (OSError, ValueError, RuntimeError, OverflowError):
                return blocked
            current = LaunchRoute(item.key, item.generation, env.uid, binary, desktop)
            if cancelled():
                return aborted
            if monotonic() >= deadline:
                return timeout
            if requested is None:
                return current
            if requested != current or os.getresuid() != (current.uid,) * 3:
                return blocked
            try:
                _spawn(fd)
            except (GLib.Error, OSError):
                return LaunchResult(item.key, LaunchStatus.REJECTED, "Launch failed. Retry.")
            return LaunchResult(item.key, LaunchStatus.ACCEPTED, "Launch request accepted.")
