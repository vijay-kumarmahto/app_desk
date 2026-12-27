"""Read-only inventory boundary for one provider partition."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Protocol

from appdesk.domain.evidence import ReadPage, validate_generation
from appdesk.domain.identity import Partition
from appdesk.domain.software import Installation


@dataclass(frozen=True, slots=True)
class InventoryScope:
    partition: Partition
    generation: int
    predicate: str = "all"
    # Includes the dispatcher deadline and explicit cancellation.
    cancelled: Callable[[], bool] = field(default=lambda: False, compare=False, repr=False)

    def with_cancellation(self, cancelled: Callable[[], bool]) -> "InventoryScope":
        return replace(self, cancelled=lambda: self.cancelled() or cancelled())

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


type Preview = Callable[[tuple[Installation, ...]], None]


class InventoryStore(Protocol):
    """Reserve a scan and publish a complete baseline without exposing storage."""

    def begin(self, partition: Partition, cancelled: Callable[[], bool],
              preview: Preview | None) -> int | None: ...

    def publish(self, page: ReadPage[Installation], generation: int,
                cancelled: Callable[[], bool]) -> bool: ...
