"""Native Phase 31 check. Run via dbus-run-session on an isolated GTK display."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from gi.repository import Gio, GLib

from appdesk.application.inventory import link_launchers
from appdesk.application.ports.desktop import LaunchRoute, LaunchStatus
from appdesk.application.ports.discovery import InventoryScope
from appdesk.bootstrap import build_sources
from appdesk.infrastructure.linux import launcher


def check():
    if os.geteuid() == 0 or os.environ.get("GDK_BACKEND") != "broadway":
        raise SystemExit("Use an unprivileged account with the GTK Broadway test display.")
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def call(method, args):
        return bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                             "org.freedesktop.DBus", method, args, None,
                             Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]

    name = "org.gnome.TextEditor"
    assert call("RequestName", GLib.Variant("(su)", (name, 4))) == 1
    rows = []
    for source in build_sources():
        if source.partition.provider in ("dpkg", "desktop"):
            report = source.scan(InventoryScope(source.partition, 1), lambda: False, None, None)
            assert report.complete, report.reason
            rows.extend(r for page in report.records for r in page.records)
    item = next(r for r in link_launchers(rows, set()) if r.key.native_instance == "gnome-text-editor")
    adapter = launcher.LinuxLauncher()
    route = adapter.resolve(item, stale=False)
    assert isinstance(route, LaunchRoute), route
    children = []
    spawn = launcher._spawn

    def capture(fd):
        child = spawn(fd)
        children.append(child)
        return child

    try:
        with patch.object(launcher, "_spawn", capture):
            result = adapter.launch(item, route, stale=False)
        assert result.status is LaunchStatus.ACCEPTED and result.running is None, result
        child, = children
        proc = Path("/proc") / child.get_identifier()
        deadline = monotonic() + 2
        while monotonic() < deadline:
            assert (proc / "exe").samefile("/usr/bin/gnome-text-editor")
            assert proc.stat().st_uid == os.getuid()
            sleep(0.05)
        assert call("GetNameOwner", GLib.Variant("(s)", (name,))) == bus.get_unique_name()
        print("PASS: separate native editor process observed with the expected executable and UID")
    finally:
        for child in children:
            child.force_exit()
            child.wait(None)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        os.environ.update(HOME=tmp, XDG_DATA_HOME=tmp + "/data", XDG_CONFIG_HOME=tmp + "/config",
                          XDG_STATE_HOME=tmp + "/state", XDG_CACHE_HOME=tmp + "/cache",
                          XDG_DATA_DIRS="/usr/share", GSETTINGS_BACKEND="memory", GIO_USE_VFS="local", GTK_A11Y="none")
        check()
