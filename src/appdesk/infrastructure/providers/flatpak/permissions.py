"""Inspect the installed manifest and Flatpak's merged static sandbox policy."""

from configparser import ConfigParser, Error
from dataclasses import replace
import os
import re
from selectors import DefaultSelector, EVENT_READ
import subprocess
from time import monotonic

from gi.repository import GLib

from appdesk.domain.software import PermissionEvidence
from .probe import probe_flatpak


_LIMIT = 256 * 1024
_GROUPS = ("Context", "Session Bus Policy", "System Bus Policy", "USB Devices")


def _context(key, value):
    """Explain common Flatpak tokens and preserve the original directive."""
    entries = []
    for token in value.split(";"):
        if not token:
            continue
        if token.startswith("!"):
            entries.append(f"{token} (removed)")
        elif key == "filesystems" and token.endswith(":ro"):
            entries.append(f"{token} (read-only)")
        elif key == "filesystems" and token in ("home", "host"):
            entries.append(f"{token} (read-write)")
        else:
            entries.append(token)
    label = {"shared": "Shared resources", "filesystems": "Filesystems",
             "sockets": "Sockets", "devices": "Devices"}.get(key, key)
    return f"{label}: {', '.join(entries)}"


def _policy(text):
    """Keep native modes, negations and D-Bus names. Never expose Environment."""
    if text is None or len(text) > _LIMIT or "\x00" in text:
        return None
    parser = ConfigParser(interpolation=None, delimiters=("=",), default_section="DEFAULT")
    parser.optionxform = str
    try:
        parser.read_string(text)
    except Error:
        return None
    if parser.defaults():
        return None
    lines = []
    for group in parser.sections():
        if group not in _GROUPS and not group.startswith("Policy "):
            continue
        for key, value in parser.items(group):
            if not value:
                continue
            if group == "Context":
                lines.append(_context(key, value))
            else:
                lines.append(f"{group} · {key}: {value}")
    return "\n".join(lines) or None


def _query(executable, args, cancelled, deadline):
    """Limit both captured bytes and the lifetime of each local CLI read."""
    end = min(deadline, monotonic() + 1)
    if cancelled() or end <= monotonic():
        return None
    try:
        with subprocess.Popen([executable, *args], stdout=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
            try:
                data = bytearray()
                with DefaultSelector() as selector:
                    selector.register(proc.stdout, EVENT_READ)
                    while not cancelled() and monotonic() < end:
                        if not selector.select(0.05):
                            continue
                        chunk = os.read(proc.stdout.fileno(), 16384)
                        if not chunk:
                            if proc.wait(timeout=max(0, end - monotonic())) == 0:
                                return data.decode("utf-8")
                            break
                        data.extend(chunk)
                        if len(data) > _LIMIT:
                            break
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return None
    return None


def _selector(root):
    if root.root_id == "user" and root.scope_owner == f"uid:{os.geteuid()}":
        return "--user"
    if root.scope_owner == "system":
        if root.root_id == "system":
            return "--system"
        if root.root_id.startswith("named-system:"):
            return "--installation=" + root.root_id.split(":", 1)[1]
    raise ValueError("Unexpected Flatpak root")


def read_permissions(item, cancelled, executable="/usr/bin/flatpak"):
    key = item.key
    root = key.partition
    if key.native_instance.startswith("runtime/"):
        return item.metadata
    kind, name, arch, branch = key.native_instance.split("/")
    if (root.environment != "host" or root.provider != "flatpak" or kind != "app"
            or arch != key.architecture or not branch or not item.revision
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]+", name)):
        raise ValueError("Unexpected Flatpak identity")
    selector = _selector(root)
    deadline = monotonic() + 3
    if cancelled():
        return item.metadata
    roots = probe_flatpak(root.environment).roots
    matches = [r for r in roots if r.partition == root]
    if len(matches) != 1:
        raise ValueError("Flatpak installation unavailable")
    refs = matches[0].installation.list_installed_refs(None)
    copies = [ref for ref in refs if ref.format_ref() == key.native_instance]
    if len(copies) != 1 or copies[0].get_commit() != item.revision:
        raise ValueError("Flatpak deployment changed")
    declared = None
    try:
        blob = copies[0].load_metadata(None)
        if blob.get_size() <= _LIMIT:
            declared = _policy(blob.get_data().decode("utf-8"))
    except (AttributeError, GLib.Error, OSError, UnicodeError):
        pass

    def query(*args):
        return _query(executable, args, cancelled, deadline)

    output = query("info", selector, "--show-ref", "--show-commit", "--show-permissions",
                   "--", key.native_instance)
    effective = None
    if output:
        identity, _, policy = output.partition("\n")
        if identity.split() != [key.native_instance, item.revision]:
            raise ValueError("Flatpak deployment changed during inspection")
        effective = _policy(policy)

    # Flatpak's merged policy may omit a negated flag altogether. Retain the
    # actual override directives independently, without guessing precedence.
    overrides = []
    scopes = [("User", "--user")]
    if selector != "--user":
        # Flatpak loads system overrides from the default system directory,
        # including for apps deployed in named system installations.
        scopes.insert(0, ("System", "--system"))
    for label, scope in scopes:
        for level, target in (("global", ()), ("app", ("--", name))):
            raw = query("override", scope, "--show", *target)
            value = "None listed" if raw == "" else _policy(raw)
            overrides.append((f"{label} {level}", value))
    return replace(item.metadata, permissions=PermissionEvidence(declared, effective, tuple(overrides)))
