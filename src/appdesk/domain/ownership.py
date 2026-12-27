"""Classify resource ownership without implying destructive rights.

Only a known set with exactly one installation key is exclusive. Multiple
known owners, an empty owner set and unknown ownership remain shared or
unknown, so neither can authorize an exclusive deletion claim.
"""

from dataclasses import dataclass
from enum import Enum

from .identity import InstallKey


class OwnershipState(Enum):
    EXCLUSIVE = "exclusive"
    SHARED = "shared"
    UNKNOWN = "unknown"


def _validate_owners(owners: object) -> frozenset[InstallKey] | None:
    if owners is None:
        return None
    if not isinstance(owners, frozenset) or not all(
            isinstance(key, InstallKey) for key in owners):
        raise TypeError("owners must be a frozenset of InstallKey or None")
    return owners


@dataclass(frozen=True, slots=True)
class Ownership:
    """One classified resource owner set with no assumed removal permission."""

    state: OwnershipState
    owners: frozenset[InstallKey] | None

    def __post_init__(self):
        if not isinstance(self.state, OwnershipState):
            raise TypeError("state must be an OwnershipState")
        _validate_owners(self.owners)
        if self.state is OwnershipState.UNKNOWN:
            if self.owners is not None:
                raise ValueError("unknown ownership cannot carry a known owner set")
        elif self.state is OwnershipState.EXCLUSIVE:
            if self.owners is None or len(self.owners) != 1:
                raise ValueError("exclusive ownership needs exactly one owner")
        elif self.owners is None or len(self.owners) == 1:
            raise ValueError("shared ownership needs zero or several known owners")

    @property
    def exclusive(self) -> bool:
        return self.state is OwnershipState.EXCLUSIVE

    @property
    def shared(self) -> bool:
        return self.state is OwnershipState.SHARED

    @property
    def unknown(self) -> bool:
        return self.state is OwnershipState.UNKNOWN

    @property
    def exclusive_owner(self) -> InstallKey | None:
        if not self.exclusive:
            return None
        return next(iter(self.owners))

    @property
    def allows_exclusive_deletion(self) -> bool:
        return self.exclusive

    def allows_deletion_by(self, key: InstallKey) -> bool:
        if not isinstance(key, InstallKey):
            raise TypeError("key must be an InstallKey")
        return self.exclusive and key in self.owners

    @classmethod
    def from_owners(cls, owners: frozenset[InstallKey] | None) -> "Ownership":
        return classify_ownership(owners)


def classify_ownership(owners: frozenset[InstallKey] | None) -> Ownership:
    """Classify one resource's complete known owner set."""
    _validate_owners(owners)
    if owners is None:
        return Ownership(OwnershipState.UNKNOWN, None)
    if len(owners) == 1:
        return Ownership(OwnershipState.EXCLUSIVE, owners)
    return Ownership(OwnershipState.SHARED, owners)
