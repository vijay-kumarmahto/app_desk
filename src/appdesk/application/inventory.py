"""Collect a bounded inventory read without publishing or retiring rows."""

from collections.abc import Callable

from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation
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
