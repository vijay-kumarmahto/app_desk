"""Read-only details bound to one observed installation and request."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum

from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation, InstallationState, Metadata
from .ports.desktop import LaunchRoute


class QuickAction(Enum):
    DETAILS = "Details"
    OPEN = "Open"


def actions_for(key: InstallKey, snapshot: Mapping[InstallKey, Installation], route=None) -> tuple[QuickAction, ...]:
    """Every observed copy can be inspected, including stale and protected rows."""
    item = snapshot.get(key)
    if item is None or item.key != key:
        return ()
    if (isinstance(route, LaunchRoute) and route.key == key and route.generation == item.generation
            and item.verified and item.verified_aliases and item.state is InstallationState.INSTALLED
            and not item.metadata.protection):
        return (QuickAction.DETAILS, QuickAction.OPEN)
    return (QuickAction.DETAILS,)


@dataclass(frozen=True, slots=True)
class DetailsModel:
    key: InstallKey
    generation: int
    request_id: int
    metadata: Metadata

    def matches(self, item: Installation, request_id: int) -> bool:
        return (self.key, self.generation, self.request_id) == (item.key, item.generation, request_id)


class DetailsService:
    def __init__(self, readers: dict[str, Callable] | None = None):
        self.readers = readers or {}

    def load(self, item: Installation, request_id: int, cancelled=lambda: False) -> DetailsModel:
        reader = self.readers.get(item.key.partition.provider)
        metadata = item.metadata if item.verified else Metadata()
        if reader and item.verified and not cancelled():
            metadata = reader(item, cancelled)
        return DetailsModel(item.key, item.generation, request_id, metadata)
