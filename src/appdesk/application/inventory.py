"""Collect a bounded inventory read without publishing or retiring rows."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from types import MappingProxyType
from typing import cast
from unicodedata import normalize

from appdesk.domain.evidence import Coverage, ReadPage, validate_generation
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import DesktopEntry, Installation, InstallationState, optional_bytes
from appdesk.domain.capabilities import EnvironmentSnapshot, ReadOperation, Unavailable
from .capabilities import CapabilityRegistry
from .ports.discovery import InventoryReader, InventoryScope, InventoryStore, Preview


def _normalized(value: str) -> str:
    return normalize("NFC", value.strip().casefold())


class SortOrder(Enum):
    NAME_ASC = "name-asc"
    NAME_DESC = "name-desc"
    LARGEST = "storage-desc"
    SMALLEST = "storage-asc"
    SOURCE_ASC = "source-asc"
    SOURCE_DESC = "source-desc"


@dataclass(frozen=True, slots=True)
class InventoryCriteria:
    text: str = ""
    sources: frozenset[str] = frozenset()
    types: frozenset[str] = frozenset()
    scopes: frozenset[str] = frozenset()
    sort: SortOrder = SortOrder.NAME_ASC

    def __post_init__(self):
        if not isinstance(self.sort, SortOrder):
            raise ValueError("Unknown inventory sort order")
        object.__setattr__(self, "text", _normalized(self.text))
        for field in ("sources", "types", "scopes"):
            object.__setattr__(self, field, frozenset(map(_normalized, getattr(self, field))))

    def includes_partition(self, root: Partition) -> bool:
        """Exclude only roots whose native source or scope cannot match."""
        sources = {"dpkg": {"apt", "deb"}, "snapd": {"snap"}, "flatpak": {"flatpak"}}
        if root.provider not in sources:
            return True
        if self.sources and self.sources.isdisjoint(sources[root.provider]):
            return False
        if root.provider == "flatpak" and root.root_id == "roots":
            return True  # Discover user and named system roots before narrowing.
        scope = "user" if root.root_id == "user" else "system"
        return not self.scopes or scope in self.scopes


def link_launchers(records: list[Installation], stale: set[InstallKey]) -> list[Installation]:
    """Project launcher aliases onto current native rows without altering provider baselines."""
    launchers = [row for row in records if isinstance(row, DesktopEntry)]
    if not launchers:
        return records
    rows = [row for row in records if not isinstance(row, DesktopEntry)]
    targets = {}
    roots = {"dpkg": "system", "snapd": "snap-host"}
    for row in rows:
        key = row.key
        root = key.partition
        if (root.root_id != roots.get(root.provider) or root.scope_owner != "system"
                or not row.is_installed):
            continue
        identity = (root.environment, root.provider, key.native_instance)
        targets.setdefault(identity, []).append(row)
    aliases = {}
    for launcher in launchers:
        if launcher.owner and launcher.key not in stale:
            provider, instance, arch = launcher.owner
            possible = targets.get((launcher.key.partition.environment, provider, instance), ())
            matches = [row for row in possible if arch is None or row.key.architecture == arch]
            if len(matches) == 1 and matches[0].verified and matches[0].key not in stale:
                names = aliases.setdefault(matches[0].key, set())
                names.update((launcher.name, launcher.key.native_instance))
                continue
        rows.append(launcher)
    return [replace(row, verified_aliases=tuple(sorted(set(row.verified_aliases) | aliases[row.key])))
            if row.key in aliases else row for row in rows]


def filter_inventory(records: Iterable[Installation], criteria: InventoryCriteria) -> list[Installation]:
    """Filter a merged view without changing partition coverage or the cache."""
    rows = list(records)
    # APT manages the dpkg root when installed there. This does not establish
    # which tool originally installed a given DEB, nor does it require APT.
    apt_roots = {
        row.key.partition for row in rows
        if row.key.partition.provider == "dpkg" and row.key.native_instance == "apt"
        and row.verified and row.state is InstallationState.INSTALLED
    } if "apt" in criteria.sources else set()

    matches = []
    for row in rows:
        if criteria.scopes and _normalized(row.scope) not in criteria.scopes:
            continue
        if criteria.types and _normalized(row.software_type) not in criteria.types:
            continue
        if criteria.sources:
            provider = _normalized(row.key.partition.provider)
            manager = "snap" if provider == "snapd" else provider
            # A Flatpak origin is a remote name. Only Debian evidence can
            # identify APT, and only the format field can establish DEB.
            if provider == "dpkg" and (row.key.partition in apt_roots or
                                       _normalized(row.origin or "") == "apt"):
                manager = "apt"
            fmt = _normalized(row.input_format or "")
            by_manager = manager != "deb" and manager in criteria.sources
            by_format = fmt != "apt" and fmt in criteria.sources
            if not (by_manager or by_format):
                continue
        if criteria.text:
            names = (row.name, row.key.native_instance)
            if row.verified:
                names += row.verified_aliases
            if not any(criteria.text in _normalized(name) for name in names):
                continue
        matches.append(row)
    return matches


@dataclass(frozen=True, slots=True)
class RowCursor:
    generation: int
    criteria: InventoryCriteria
    unknown: bool
    value: str | int | None
    key: InstallKey


@dataclass(frozen=True, slots=True)
class RowPage:
    records: tuple[Installation, ...]
    start: int
    total: int
    next_cursor: RowCursor | None


def source_label(item: Installation) -> str:
    return item.input_format or item.key.partition.provider


class InventoryView:
    """Index a filtered snapshot once. Paging never re-reads a provider."""

    def __init__(self, records: Iterable[Installation], criteria: InventoryCriteria, generation: int,
                 *, comparable_sizes: Mapping[InstallKey, int | None] | None = None):
        validate_generation(generation)
        self.criteria = criteria
        self.generation = generation
        self._sizes = self._validate_sizes(comparable_sizes)
        rows = filter_inventory(records, criteria)
        # Stable passes keep ascending keys within ties, even for descending sorts.
        rows.sort(key=lambda row: row.key)
        descending = criteria.sort in (SortOrder.NAME_DESC, SortOrder.SOURCE_DESC, SortOrder.LARGEST)
        if criteria.sort in (SortOrder.LARGEST, SortOrder.SMALLEST):
            known = [row for row in rows if self._storage_size(row) is not None]
            known.sort(key=self._value, reverse=descending)
            rows = known + [row for row in rows if self._storage_size(row) is None]
        else:
            rows.sort(key=self._value, reverse=descending)
        self._rows = tuple(rows)
        self._positions = {row.key: index for index, row in enumerate(rows)}

    @staticmethod
    def _validate_sizes(comparable_sizes):
        if comparable_sizes is None:
            return None
        if not isinstance(comparable_sizes, Mapping):
            raise TypeError("comparable_sizes must be a mapping of InstallKey to bytes or None")
        normalized = {}
        for key, value in comparable_sizes.items():
            if not isinstance(key, InstallKey):
                raise TypeError("comparable_sizes keys must be InstallKey values")
            if value is not None and optional_bytes(value) is None:
                raise ValueError("comparable size must be unsigned 64-bit bytes or None")
            normalized[key] = value
        return MappingProxyType(normalized)

    def _storage_size(self, row):
        if self._sizes is not None and row.key in self._sizes:
            return self._sizes[row.key]
        return row.installed_bytes

    def _value(self, row):
        if self.criteria.sort in (SortOrder.LARGEST, SortOrder.SMALLEST):
            return self._storage_size(row)
        if self.criteria.sort in (SortOrder.SOURCE_ASC, SortOrder.SOURCE_DESC):
            return _normalized(source_label(row))
        return _normalized(row.name)

    def _cursor(self, row):
        value = self._value(row)
        return RowCursor(self.generation, self.criteria, value is None, value, row.key)

    def restore(self, previous: "InventoryView", position: int, *, limit=100):
        """Rebuild page boundaries around the first surviving visible key."""
        if previous.criteria != self.criteria or not self._rows:
            return [None], 0
        if type(limit) is not int or limit < 1 or not 0 <= position < len(previous._rows):
            raise ValueError("Invalid page size or anchor position")
        index = min(position, len(self._rows) - 1)
        for offset in range(position, len(previous._rows)):
            key = previous._rows[offset].key
            if key in self._positions:
                index = self._positions[key]
                break
        cursors = [None]
        for boundary in range(limit, index + 1, limit):
            cursors.append(self._cursor(self._rows[boundary - 1]))
        return cursors, index % limit

    def query(self, cursor: RowCursor | None = None, *, limit: int = 100) -> RowPage:
        if type(limit) is not int or limit < 1:
            raise ValueError("Page size must be a positive integer")
        start = 0
        if cursor is not None:
            index = self._positions.get(cursor.key)
            if index is None or self._cursor(self._rows[index]) != cursor:
                raise ValueError("Cursor does not belong to this inventory view")
            start = index + 1
        records = self._rows[start:start + limit]
        next_cursor = self._cursor(records[-1]) if start + limit < len(self._rows) else None
        return RowPage(records, start, len(self._rows), next_cursor)


def read_inventory(reader: InventoryReader, scope: InventoryScope, *,
                   max_pages: int = 1000,
                   cancelled: Callable[[], bool] | None = None) -> ReadPage[Installation]:
    """Return one terminal result. Only complete coverage establishes absence."""
    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    if cancelled is not None:
        scope = scope.with_cancellation(cancelled)
    records: dict[InstallKey, Installation] = {}
    diagnostics: list[str] = []
    seen: set[str] = set()
    cursor = snapshot = None

    def finish(reason: str | None, coverage=Coverage.INCOMPLETE):
        return ReadPage(scope.partition, scope.generation, scope.predicate, coverage,
                        records=tuple(records.values()), snapshot_token=snapshot,
                        reason=reason, diagnostics=tuple(diagnostics))

    for index in range(max_pages):
        if scope.cancelled():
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

        if scope.cancelled():
            return finish("Inventory read cancelled")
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
                 probe: Callable[[int], EnvironmentSnapshot], *, cache: InventoryStore | None = None):
        self.cache = cache
        self.registry = registry
        self.partition = partition
        self.probe = probe

    def discover(self, scope: InventoryScope, cancelled: Callable[[], bool],
                 preview: Preview | None = None) -> ReadPage[Installation]:
        if scope.partition != self.partition:
            raise ValueError("Unexpected inventory partition")

        scope = scope.with_cancellation(cancelled)

        def expired():
            return ReadPage(self.partition, scope.generation, scope.predicate,
                            Coverage.INCOMPLETE, reason="Inventory request expired.")

        snapshot = self.probe(scope.generation)
        if snapshot.generation != scope.generation or scope.cancelled():
            return expired()
        generation = None
        warning = None
        if self.cache and scope.predicate == "all" and snapshot.environment == self.partition.environment:
            try:
                generation = self.cache.begin(self.partition, scope.cancelled, preview)
            except OSError:
                warning = "Cache unavailable. Showing live results only."
        if scope.cancelled():
            return expired()
        binding = self.registry.resolve(snapshot, ReadOperation.INVENTORY, self.partition)
        if isinstance(binding, Unavailable):
            return ReadPage(self.partition, scope.generation, scope.predicate,
                            Coverage.INACCESSIBLE, reason=binding.reason)
        # The registry verifies that the selected operation is callable.
        reader = cast(InventoryReader, binding.reader)
        page = read_inventory(reader, scope)
        if scope.cancelled():
            return expired()
        if self.cache is not None and generation is not None and page.complete:
            try:
                if not self.cache.publish(page, generation, scope.cancelled):
                    if scope.cancelled():
                        return expired()
                    return ReadPage(self.partition, scope.generation, scope.predicate,
                                    Coverage.INCOMPLETE, reason="A newer scan superseded this one.")
            except OSError:
                warning = "Could not save the latest inventory. Showing live results."
        if warning:
            page = replace(page, diagnostics=(*page.diagnostics, warning))
        return page
