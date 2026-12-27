"""One copy-specific request. Acceptance is not a process observation."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation


class LaunchStatus(Enum):
    BLOCKED = "blocked"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed-out"
    REJECTED = "rejected"
    ACCEPTED = "accepted"


@dataclass(frozen=True, slots=True)
class LaunchResult:
    key: InstallKey
    status: LaunchStatus
    reason: str
    running: bool | None = None


@dataclass(frozen=True, slots=True)
class LaunchRoute:
    key: InstallKey
    generation: int
    uid: int
    executable: tuple[int, int, int]
    desktop: tuple[int, int, int]


class Launcher(Protocol):
    def supports(self, item: Installation) -> bool:
        """Cheap eligibility check without I/O. Resolution still required."""

    def resolve(self, item: Installation, *, stale: bool,
                cancelled: Callable[[], bool]) -> LaunchRoute | LaunchResult: ...

    def launch(self, item: Installation, route: LaunchRoute, *, stale: bool,
               cancelled: Callable[[], bool]) -> LaunchResult: ...
