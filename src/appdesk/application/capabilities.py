"""Lazy read bindings. Resolve on a worker after taking a visibility snapshot."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from appdesk.domain.capabilities import EnvironmentSnapshot, ReadOperation, Unavailable
from appdesk.domain.identity import Partition


@dataclass(frozen=True, slots=True)
class Binding:
    partition: Partition
    operation: ReadOperation
    reader: object
    generation: int
    observed_at: datetime


class CapabilityRegistry:
    def __init__(self):
        self._factories: dict[tuple[ReadOperation, Partition], Callable[[], object]] = {}

    def register(self, operation: ReadOperation, partition: Partition,
                 factory: Callable[[], object]) -> None:
        if not isinstance(operation, ReadOperation):
            raise ValueError("Only read operations can be registered")
        key = operation, partition
        if key in self._factories:
            raise ValueError("Reader already registered for this operation and partition")
        self._factories[key] = factory

    def resolve(self, snapshot: EnvironmentSnapshot, operation: ReadOperation,
                partition: Partition) -> Binding | Unavailable:
        if partition.environment != snapshot.environment:
            return Unavailable("Partition is outside this environment")
        access = next((root for root in snapshot.roots if root.partition == partition), None)
        if access is None:
            return Unavailable("Root visibility not confirmed")
        if access.reason is not None:
            return Unavailable(access.reason)
        factory = self._factories.get((operation, partition))
        if factory is None:
            return Unavailable("No reader registered for this operation and root")
        try:
            reader = factory()
            if not callable(getattr(reader, operation.value, None)):
                return Unavailable("Reader does not support this operation")
        except ImportError:
            return Unavailable("Reader unavailable: missing binding. Check provider installation.")
        except PermissionError:
            return Unavailable("Reader access denied. Check permissions.")
        except OSError:
            return Unavailable("Reader unavailable. Retry the scan.")
        return Binding(partition, operation, reader, snapshot.generation, datetime.now(timezone.utc))
