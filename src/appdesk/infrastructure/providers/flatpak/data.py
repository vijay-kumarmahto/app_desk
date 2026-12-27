"""Map active Flatpak applications to current-user profile roots.

Flatpak stores per-application user state under ``~/.var/app/<app-id>`` with
sibling ``data``, ``cache`` and ``config`` directories. The profile is keyed
by application ID, not branch or installation root, so every active copy of
one application ID shares the same three roots and ownership set.
"""

from collections.abc import Iterable
from dataclasses import dataclass
import os
from pathlib import Path
import re

from appdesk.domain.accounting import ResourceCategory
from appdesk.domain.identity import InstallKey
from appdesk.domain.ownership import Ownership, classify_ownership
from appdesk.domain.software import Installation


_CATEGORY_DIRECTORIES = {
    ResourceCategory.DATA: "data",
    ResourceCategory.CACHE: "cache",
    ResourceCategory.CONFIGURATION: "config",
}
_CATEGORY_ORDER = (
    ResourceCategory.DATA,
    ResourceCategory.CACHE,
    ResourceCategory.CONFIGURATION,
)
_APP_ID = re.compile(r"^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*$")


def _valid_app_id(app_id: object) -> bool:
    return (isinstance(app_id, str) and 0 < len(app_id) <= 255
            and _APP_ID.fullmatch(app_id) is not None)


def _require_absolute_path(path: object, name: str) -> str:
    if not isinstance(path, str) or not path.strip() or "\0" in path:
        raise ValueError(f"{name} must be a nonblank path without NUL bytes")
    if not os.path.isabs(path):
        raise ValueError(f"{name} must be an absolute path")
    return path


def _require_owners(owners: object) -> frozenset[InstallKey]:
    if (not isinstance(owners, frozenset) or not owners
            or not all(isinstance(key, InstallKey) for key in owners)):
        raise TypeError("owners must be a nonempty frozenset of InstallKey")
    return owners


@dataclass(frozen=True, slots=True)
class FlatpakDataRoot:
    """One current-user profile category root for an application ID."""

    app_id: str
    category: ResourceCategory
    path: str
    owners: frozenset[InstallKey]

    def __post_init__(self):
        if not _valid_app_id(self.app_id):
            raise ValueError("app_id must be a safe Flatpak application ID")
        if not isinstance(self.category, ResourceCategory):
            raise TypeError("category must be a ResourceCategory")
        _require_absolute_path(self.path, "path")
        _require_owners(self.owners)

    @property
    def ownership(self) -> Ownership:
        return classify_ownership(self.owners)


@dataclass(frozen=True, slots=True)
class FlatpakProfile:
    """The single shared profile directory and its category roots."""

    app_id: str
    directory: str
    owners: frozenset[InstallKey]
    roots: tuple[FlatpakDataRoot, ...]

    def __post_init__(self):
        if not _valid_app_id(self.app_id):
            raise ValueError("app_id must be a safe Flatpak application ID")
        directory = _require_absolute_path(self.directory, "directory")
        _require_owners(self.owners)
        if not isinstance(self.roots, tuple) or len(self.roots) != len(_CATEGORY_ORDER):
            raise ValueError("profile needs one root for each storage category")
        if not all(isinstance(root, FlatpakDataRoot) for root in self.roots):
            raise TypeError("roots must contain FlatpakDataRoot values")
        if {root.category for root in self.roots} != set(_CATEGORY_ORDER):
            raise ValueError("profile roots must cover every storage category once")
        for root in self.roots:
            expected = os.path.join(directory, _CATEGORY_DIRECTORIES[root.category])
            if root.app_id != self.app_id or root.owners != self.owners or root.path != expected:
                raise ValueError("profile roots must match its app ID, owners and directory")

    @property
    def ownership(self) -> Ownership:
        return classify_ownership(self.owners)

    @property
    def shared(self) -> bool:
        return self.ownership.shared


@dataclass(frozen=True, slots=True)
class FlatpakDataMap:
    """Profiles and roots discovered from one snapshot of active installations."""

    profiles: tuple[FlatpakProfile, ...] = ()
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.profiles, tuple) or not all(
                isinstance(profile, FlatpakProfile) for profile in self.profiles):
            raise TypeError("profiles must be a tuple of FlatpakProfile")
        app_ids = [profile.app_id for profile in self.profiles]
        if len(app_ids) != len(set(app_ids)):
            raise ValueError("profiles must have distinct application IDs")
        if not isinstance(self.diagnostics, tuple) or not all(
                isinstance(item, str) and item.strip() for item in self.diagnostics):
            raise ValueError("diagnostics must be a tuple of nonblank strings")

    @property
    def complete(self) -> bool:
        return not self.diagnostics

    @property
    def roots(self) -> tuple[FlatpakDataRoot, ...]:
        return tuple(root for profile in self.profiles for root in profile.roots)

    def profile_for(self, key: InstallKey) -> FlatpakProfile | None:
        if not isinstance(key, InstallKey):
            raise TypeError("key must be an InstallKey")
        for profile in self.profiles:
            if key in profile.owners:
                return profile
        return None

    def roots_for(self, key: InstallKey) -> tuple[FlatpakDataRoot, ...]:
        profile = self.profile_for(key)
        return profile.roots if profile is not None else ()


def _home_directory(home: str | os.PathLike[str] | None) -> str | None:
    if home is not None:
        raw = os.fspath(home)
        if not isinstance(raw, str):
            raise TypeError("home must be a text path")
        return os.path.normpath(_require_absolute_path(raw, "home"))
    raw = os.environ.get("HOME")
    if not raw:
        try:
            raw = os.fspath(Path.home())
        except (RuntimeError, OSError):
            return None
    if not isinstance(raw, str) or not raw or not os.path.isabs(raw) or "\0" in raw:
        return None
    return os.path.normpath(raw)


def map_profiles(
        records: Iterable[Installation],
        *,
        home: str | os.PathLike[str] | None = None,
) -> FlatpakDataMap:
    """Group active Flatpak apps by ID and map their current-user roots."""
    owners_by_app: dict[str, set[InstallKey]] = {}
    diagnostics: list[str] = []
    for item in records:
        if not isinstance(item, Installation):
            raise TypeError("records must contain Installation values")
        if item.key.partition.provider != "flatpak":
            continue
        if not item.verified or not item.is_installed:
            continue
        parts = item.key.native_instance.split("/")
        if len(parts) != 4:
            diagnostics.append("Skipped a Flatpak record with an unrecognized reference.")
            continue
        kind, app_id, arch, branch = parts
        if kind == "runtime":
            continue
        if (kind != "app" or not app_id or not arch or not branch
                or not _valid_app_id(app_id)):
            diagnostics.append("Skipped an invalid Flatpak application reference.")
            continue
        owners_by_app.setdefault(app_id, set()).add(item.key)

    if not owners_by_app:
        return FlatpakDataMap((), tuple(dict.fromkeys(diagnostics)))

    base = _home_directory(home)
    if base is None:
        diagnostics.append("Current user's home directory is unavailable.")
        return FlatpakDataMap((), tuple(dict.fromkeys(diagnostics)))

    profiles = []
    for app_id in sorted(owners_by_app):
        owners = frozenset(owners_by_app[app_id])
        directory = os.path.normpath(os.path.join(base, ".var", "app", app_id))
        roots = tuple(
            FlatpakDataRoot(
                app_id,
                category,
                os.path.join(directory, _CATEGORY_DIRECTORIES[category]),
                owners,
            )
            for category in _CATEGORY_ORDER
        )
        profiles.append(FlatpakProfile(app_id, directory, owners, roots))
    return FlatpakDataMap(tuple(profiles), tuple(dict.fromkeys(diagnostics)))
