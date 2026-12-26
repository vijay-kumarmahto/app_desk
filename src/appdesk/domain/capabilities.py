"""Immutable evidence for read-only capability selection."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .identity import Partition


class ReadOperation(Enum):
    INVENTORY = "inventory"
    CATALOG = "search"
    UPDATES = "check"


@dataclass(frozen=True, slots=True)
class RootAccess:
    partition: Partition
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class EnvironmentSnapshot:
    environment: str
    uid: int
    generation: int
    observed_at: datetime
    roots: tuple[RootAccess, ...]


@dataclass(frozen=True, slots=True)
class Unavailable:
    reason: str
