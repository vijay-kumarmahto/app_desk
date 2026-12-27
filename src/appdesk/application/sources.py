"""Group independent inventory partitions for a single provider refresh."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import Partition
from appdesk.domain.software import Installation
from .inventory import InventoryCriteria, InventoryService
from .ports.discovery import InventoryScope


type InventoryPage = ReadPage[Installation]
type RootServices = tuple[tuple[InventoryService, ...], tuple[str, ...]]


@dataclass(frozen=True)
class InventorySource:
    label: str
    partition: Partition
    # Resolve native objects on the worker that will use them.
    resolve: Callable[[int, object], RootServices]

    @classmethod
    def single(cls, label, service):
        return cls(label, service.partition, lambda *_: ((service,), ()))

    def scan(self, scope: InventoryScope, cancelled, token, preview,
             criteria: InventoryCriteria = InventoryCriteria(), previous=()) -> ReadPage[InventoryPage]:
        if scope.partition != self.partition or scope.predicate != "all":
            return ReadPage(scope.partition, scope.generation, scope.predicate,
                            Coverage.INCOMPLETE, reason="Expected a full scan of this source.")
        services, diagnostics = self.resolve(scope.generation, token)
        # Keep the previous pages for roots outside the requested scope.
        # Only freshly enumerated full partitions enter the publication path.
        pages = [page for page in previous if not criteria.includes_partition(page.partition)]
        retained = len(pages)
        for service in services:
            if cancelled():
                break
            root = service.partition
            if not criteria.includes_partition(root):
                continue
            request = InventoryScope(root, scope.generation)
            try:
                page = service.discover(request, cancelled, partial(preview, root) if preview else None)
            except Exception:
                page = ReadPage(root, scope.generation, "all", Coverage.INCOMPLETE,
                                reason="Reader failed. Retry the scan.")
            pages.append(page)

        args = scope.partition, scope.generation, scope.predicate
        if cancelled():
            return ReadPage(*args, Coverage.INCOMPLETE, reason="Inventory read cancelled.")
        if len(pages) == retained and retained:
            diagnostics = (*diagnostics, "No accessible installations in the requested scope.")
        if not pages:
            return ReadPage(*args, Coverage.INACCESSIBLE,
                            reason=" ".join(diagnostics) or "No accessible installations.")
        issues = list(diagnostics)
        for page in pages:
            if not page.complete:
                issues.append(f"{page.partition.root_id} — {page.reason}")
        warnings = tuple(w for page in pages for w in page.diagnostics)
        return ReadPage(*args, Coverage.INCOMPLETE if issues else Coverage.COMPLETE,
                        tuple(pages), reason=" ".join(issues) or None, diagnostics=warnings)
