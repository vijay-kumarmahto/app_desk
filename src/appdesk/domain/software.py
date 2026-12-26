"""Observed software facts, independent of any provider binding."""

from dataclasses import dataclass
from enum import Enum

from .evidence import validate_generation
from .identity import InstallKey


class InstallationState(Enum):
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

    def __post_init__(self):
        validate_generation(self.generation)
        if not isinstance(self.key, InstallKey) or not isinstance(self.state, InstallationState):
            raise TypeError("expected an InstallKey and InstallationState")
        if not isinstance(self.verified, bool):
            raise TypeError("verification must be explicit")

    @property
    def is_installed(self) -> bool:
        """Broken installations remain present. Residual configuration does not."""
        return self.state in (InstallationState.INSTALLED, InstallationState.BROKEN)
