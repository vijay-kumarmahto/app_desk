"""Discover accessible Flatpak installations without requiring a remote."""

from dataclasses import dataclass
import os

from gi.repository import GLib

from appdesk.domain.identity import Partition


@dataclass(frozen=True, slots=True)
class FlatpakRoot:
    partition: Partition
    installation: object


@dataclass(frozen=True, slots=True)
class FlatpakProbe:
    roots: tuple[FlatpakRoot, ...]
    diagnostics: tuple[str, ...]


def _binding():
    import gi

    gi.require_version("Flatpak", "1.0")
    from gi.repository import Flatpak

    return Flatpak


def probe_flatpak(environment: str, cancellable=None) -> FlatpakProbe:
    """Run on a worker for the current visible environment, never a remote catalog."""
    if not environment or environment == "unknown":
        return FlatpakProbe((), ("Flatpak environment is unknown.",))
    try:
        api = _binding()
    except (ImportError, ValueError, OSError):
        return FlatpakProbe((), ("Flatpak 1.0 binding unavailable.",))

    roots = []
    diagnostics = []
    try:
        user = api.Installation.new_user(cancellable)
        partition = Partition(environment, "flatpak", "user", f"uid:{os.geteuid()}")
        roots.append(FlatpakRoot(partition, user))
    except (GLib.Error, OSError):
        diagnostics.append("Flatpak user installation inaccessible.")

    try:
        systems = api.get_system_installations(cancellable)
    except (GLib.Error, OSError):
        systems = ()
        diagnostics.append("Flatpak system installation discovery failed.")

    seen = set()
    for installation in systems:
        name = installation.get_id()
        if not name or not name.strip() or name in seen:
            diagnostics.append("Missing or duplicate Flatpak system installation ID.")
            continue
        seen.add(name)
        root = "system" if name == "default" else f"named-system:{name}"
        partition = Partition(environment, "flatpak", root, "system")
        roots.append(FlatpakRoot(partition, installation))
    if "default" not in seen:
        diagnostics.append("Default Flatpak system installation unavailable.")
    return FlatpakProbe(tuple(roots), tuple(diagnostics))
