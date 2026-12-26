"""Collect a bounded inventory read without publishing or retiring rows."""

from collections.abc import Callable
from dataclasses import replace

from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation
from appdesk.domain.capabilities import EnvironmentSnapshot, ReadOperation, Unavailable
from .capabilities import CapabilityRegistry
from .ports.discovery import InventoryReader, InventoryScope


def read_inventory(reader: InventoryReader, scope: InventoryScope, *,
                   max_pages: int = 1000,
                   cancelled: Callable[[], bool] | None = None) -> ReadPage[Installation]:
    """Return one terminal result. Only complete coverage establishes absence."""
    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    records: dict[InstallKey, Installation] = {}
    diagnostics: list[str] = []
    seen: set[str] = set()
    cursor = snapshot = None

    def finish(reason: str | None, coverage=Coverage.INCOMPLETE):
        return ReadPage(scope.partition, scope.generation, scope.predicate, coverage,
                        records=tuple(records.values()), snapshot_token=snapshot,
                        reason=reason, diagnostics=tuple(diagnostics))

    for index in range(max_pages):
        if cancelled is not None and cancelled():
            return finish("Inventory read cancelled")
        page = reader.inventory(scope, cursor)
        if (page.partition != scope.partition or page.generation != scope.generation
                or page.predicate != scope.predicate):
            return finish("Inventory page does not match the requested scope or generation")
        if index == 0:
            snapshot = page.snapshot_token
        elif page.snapshot_token != snapshot:
            return finish("Inventory snapshot changed during pagination")

        diagnostics.extend(page.diagnostics)
        for item in page.records:
            if item.key.partition != scope.partition or item.generation != scope.generation:
                return finish("Installation belongs to another partition or generation")
            if records.setdefault(item.key, item) != item:
                return finish("Conflicting records for the same installation")

        cursor = page.next_cursor
        if cursor is None:
            if page.coverage is Coverage.INACCESSIBLE and records:
                return finish(page.reason)
            return finish(page.reason, page.coverage)
        if cursor in seen:
            return finish("Repeated inventory cursor")
        seen.add(cursor)

    return finish("Inventory page limit reached")


class InventoryService:
    """Resolve one configured partition on the worker for each refresh."""

    def __init__(self, registry: CapabilityRegistry, partition: Partition,
                 probe: Callable[[int], EnvironmentSnapshot], *, cache=None):
        self.cache = cache
        self.registry = registry
        self.partition = partition
        self.probe = probe

    def discover(self, scope: InventoryScope, cancelled: Callable[[], bool],
                 preview=None) -> ReadPage[Installation]:
        if scope.partition != self.partition:
            raise ValueError("Unexpected inventory partition")
        snapshot = self.probe(scope.generation)
        if snapshot.generation != scope.generation or cancelled():
            return ReadPage(self.partition, scope.generation, scope.predicate,
                            Coverage.INCOMPLETE, reason="Inventory request expired.")
        generation = None
        warning = None
        if self.cache and scope.predicate == "all" and snapshot.environment == self.partition.environment:
            try:
                generation = self.cache.begin(self.partition, cancelled, preview)
            except OSError:
                warning = "Cache unavailable. Showing live results only."
        if cancelled():
            return ReadPage(self.partition, scope.generation, scope.predicate,
                            Coverage.INCOMPLETE, reason="Inventory request expired.")
        binding = self.registry.resolve(snapshot, ReadOperation.INVENTORY, self.partition)
        if isinstance(binding, Unavailable):
            return ReadPage(self.partition, scope.generation, scope.predicate,
                            Coverage.INACCESSIBLE, reason=binding.reason)
        page = read_inventory(binding.reader, scope, cancelled=cancelled)
        if generation is not None and page.complete and not cancelled():
            try:
                if not self.cache.publish(page, generation, cancelled):
                    return ReadPage(self.partition, scope.generation, scope.predicate,
                                    Coverage.INCOMPLETE, reason="A newer scan superseded this one.")
            except OSError:
                warning = "Could not save the latest inventory. Showing live results."
        if warning:
            page = replace(page, diagnostics=(*page.diagnostics, warning))
        return page
