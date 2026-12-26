"""Read-only inventory boundary for one provider partition."""

from dataclasses import dataclass
from typing import Protocol

from appdesk.domain.evidence import ReadPage, validate_generation
from appdesk.domain.identity import Partition
from appdesk.domain.software import Installation


@dataclass(frozen=True, slots=True)
class InventoryScope:
    partition: Partition
    generation: int
    predicate: str = "all"

    def __post_init__(self):
        validate_generation(self.generation)
        if not isinstance(self.partition, Partition):
            raise TypeError("expected a Partition")
        if not isinstance(self.predicate, str) or not self.predicate.strip():
            raise ValueError("specify the inventory predicate")


class InventoryReader(Protocol):
    def inventory(self, scope: InventoryScope, cursor: str | None) -> ReadPage[Installation]:
        """Start with None. Return explicit coverage even for an empty page."""
        ...
