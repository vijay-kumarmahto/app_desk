"""Observed software facts, independent of any provider binding."""

from dataclasses import dataclass
from enum import Enum

from .evidence import validate_generation
from .identity import InstallKey


def optional_bytes(value: object) -> int | None:
    """Ignore invalid provider estimates outside the unsigned 64-bit byte range."""
    return value if type(value) is int and 0 <= value < 2**64 else None


@dataclass(frozen=True, slots=True)
class PermissionEvidence:
    """Independent Flatpak observations. None means no reliable evidence."""
    declared: str | None
    effective: str | None
    overrides: tuple[tuple[str, str | None], ...]


@dataclass(frozen=True, slots=True)
class Metadata:
    description: str | None = None
    publisher: str | None = None
    maintainer: str | None = None
    category: str | None = None
    license: str | None = None
    website: str | None = None
    dependencies: str | None = None
    pre_dependencies: str | None = None
    protection: str | None = None
    permissions: PermissionEvidence | None = None


class InstallationState(Enum):
    CANDIDATE = "candidate"
    INSTALLED = "installed"
    BROKEN = "broken"
    RESIDUAL = "residual"


@dataclass(frozen=True, slots=True, kw_only=True)
class Installation:
    key: InstallKey
    name: str
    version: str | None
    revision: str | None
    origin: str | None
    input_format: str | None
    software_type: str
    scope: str
    state: InstallationState
    verified: bool
    generation: int
    app_key: str | None = None
    verified_aliases: tuple[str, ...] = ()
    installed_bytes: int | None = None
    metadata: Metadata = Metadata()

    def __post_init__(self):
        validate_generation(self.generation)
        if self.installed_bytes is not None and optional_bytes(self.installed_bytes) is None:
            raise ValueError("Expected unsigned 64-bit bytes or unknown")
        if not isinstance(self.key, InstallKey) or not isinstance(self.state, InstallationState):
            raise TypeError("expected an InstallKey and InstallationState")
        if not isinstance(self.verified_aliases, tuple) or not all(
                isinstance(alias, str) and alias.strip() for alias in self.verified_aliases):
            raise ValueError("Expected a tuple of verified aliases")
        if not isinstance(self.verified, bool):
            raise TypeError("verification must be explicit")

    @property
    def is_installed(self) -> bool:
        """Broken installations remain present. Residual configuration does not."""
        return self.state in (InstallationState.INSTALLED, InstallationState.BROKEN)


@dataclass(frozen=True, slots=True, kw_only=True)
class DesktopEntry(Installation):
    """Unverified launcher evidence until a native inventory confirms its owner."""

    owner: tuple[str, str, str | None] | None = None  # provider, instance, architecture
