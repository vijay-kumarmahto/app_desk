"""Group active installations into confirmed duplicates and possible matches."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from unicodedata import normalize

from appdesk.domain.accounting import ResourceCategory, StorageAmounts, StorageView
from appdesk.domain.identity import InstallKey
from appdesk.domain.matching import MappingIndex, MatchKind, UpstreamMapping
from appdesk.domain.software import Installation
from .inventory import InventoryCriteria, filter_inventory
from .storage import InstallationStorage, StorageJoin, StorageService


def _require_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")
    return value


def _normalized_name(value: str) -> str:
    return normalize("NFC", value.strip()).casefold()


def _active(item: Installation) -> bool:
    """Residual, historical and unverified observations are not active copies."""
    return item.verified and item.is_installed


@dataclass(frozen=True, slots=True)
class DuplicateCopy:
    """One active installation in a comparison, with its filter visibility."""

    item: Installation
    in_filter: bool = True
    # Running state needs independent process evidence (Phase 58). None is unknown.
    running: bool | None = None
    storage: InstallationStorage | None = None
    expected_savings_bytes: int | None = None
    expected_savings_is_estimate: bool = False
    expected_savings_reason: str = "No storage scan is available."

    def __post_init__(self):
        if not isinstance(self.item, Installation):
            raise TypeError("item must be an Installation")
        if not _active(self.item):
            raise ValueError("a duplicate copy must be a verified present installation")
        if not isinstance(self.in_filter, bool):
            raise TypeError("in_filter must be a boolean")
        if self.running is not None and not isinstance(self.running, bool):
            raise TypeError("running must be a boolean or unknown")
        if self.storage is not None:
            if not isinstance(self.storage, InstallationStorage):
                raise TypeError("storage must be an InstallationStorage or None")
            if self.storage.key != self.item.key:
                raise ValueError("storage must belong to this copy")
        if self.expected_savings_bytes is not None:
            if (type(self.expected_savings_bytes) is not int
                    or self.expected_savings_bytes < 0):
                raise ValueError("expected_savings_bytes must be nonnegative bytes or None")
        if not isinstance(self.expected_savings_is_estimate, bool):
            raise TypeError("expected_savings_is_estimate must be explicit")
        _require_text(self.expected_savings_reason, "expected_savings_reason")

    @property
    def out_of_filter(self) -> bool:
        return not self.in_filter

    @property
    def unknown_reclaimable(self) -> bool:
        return self.expected_savings_bytes is None


@dataclass(frozen=True, slots=True)
class DuplicateFootprint:
    """Union footprint for all copies in a confirmed group.

    ``combined_bytes`` counts each resource once across the group. Expected
    savings are kept separate per copy and never include shared references.
    """

    view: StorageView
    expected_savings: Mapping[InstallKey, int | None]
    partial: bool = False
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.view, StorageView):
            raise TypeError("view must be a StorageView")
        if not isinstance(self.expected_savings, Mapping):
            raise TypeError("expected_savings must be a mapping")
        savings = {}
        for key, value in self.expected_savings.items():
            if not isinstance(key, InstallKey):
                raise TypeError("expected_savings keys must be InstallKey values")
            if value is not None:
                if type(value) is not int or value < 0:
                    raise ValueError("expected savings must be nonnegative bytes or None")
            savings[key] = value
        if not isinstance(self.partial, bool):
            raise TypeError("partial must be explicit")
        if not isinstance(self.diagnostics, tuple) or not all(
                isinstance(item, str) and item.strip() for item in self.diagnostics):
            raise ValueError("diagnostics must be a tuple of nonblank strings")
        object.__setattr__(self, "expected_savings", MappingProxyType(savings))

    @property
    def combined_bytes(self) -> int:
        return self.view.total_bytes

    @property
    def exclusive_bytes(self) -> int:
        return self.view.exclusive_bytes

    @property
    def shared_bytes(self) -> int:
        return self.view.shared_bytes

    @property
    def verified_bytes(self) -> int:
        return self.view.verified_bytes

    @property
    def estimated_bytes(self) -> int:
        return self.view.estimated_bytes

    @property
    def unmeasured_resources(self) -> int:
        return self.view.unmeasured_resources

    @property
    def by_category(self) -> Mapping[ResourceCategory, StorageAmounts]:
        return self.view.by_category

    @property
    def unknown_reclaimable(self) -> bool:
        return any(value is None for value in self.expected_savings.values())

    def expected_savings_for(self, key: InstallKey) -> int | None:
        if not isinstance(key, InstallKey):
            raise TypeError("key must be an InstallKey")
        return self.expected_savings.get(key)


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    """Confirmed copies of one upstream identity across distinct installation keys."""

    upstream_id: str
    copies: tuple[DuplicateCopy, ...]
    reasons: tuple[str, ...]
    mappings: tuple[UpstreamMapping, ...] = ()
    footprint: DuplicateFootprint | None = None

    def __post_init__(self):
        _require_text(self.upstream_id, "upstream_id")
        if not isinstance(self.copies, tuple) or len(self.copies) < 2 or not all(
                isinstance(copy, DuplicateCopy) for copy in self.copies):
            raise ValueError("a confirmed group needs at least two duplicate copies")
        keys = [copy.item.key for copy in self.copies]
        if len(set(keys)) != len(keys):
            raise ValueError("a confirmed group needs distinct installation keys")
        if not any(copy.in_filter for copy in self.copies):
            raise ValueError("a confirmed group needs at least one filtered entry")
        if not isinstance(self.reasons, tuple) or not self.reasons or not all(
                isinstance(reason, str) and reason.strip() for reason in self.reasons):
            raise ValueError("a confirmed group needs nonblank reasons")
        if not isinstance(self.mappings, tuple) or not all(
                isinstance(mapping, UpstreamMapping) for mapping in self.mappings):
            raise TypeError("mappings must be a tuple of UpstreamMapping")
        if self.footprint is not None:
            if not isinstance(self.footprint, DuplicateFootprint):
                raise TypeError("footprint must be a DuplicateFootprint or None")
            if set(self.footprint.expected_savings) != set(keys):
                raise ValueError("footprint savings must cover every group copy")

    @property
    def kind(self) -> MatchKind:
        return MatchKind.CONFIRMED

    @property
    def combined_bytes(self) -> int | None:
        return None if self.footprint is None else self.footprint.combined_bytes


@dataclass(frozen=True, slots=True)
class PossibleMatch:
    """A name-similarity warning that never merges its confirmed subjects."""

    name: str
    subjects: tuple[tuple[InstallKey, ...], ...]
    copies: tuple[DuplicateCopy, ...]
    reasons: tuple[str, ...]
    mappings: tuple[UpstreamMapping, ...] = ()

    def __post_init__(self):
        _require_text(self.name, "name")
        if not isinstance(self.subjects, tuple) or len(self.subjects) < 2:
            raise ValueError("a possible match needs at least two subjects")
        subjects = []
        for subject in self.subjects:
            if not isinstance(subject, tuple) or not subject or not all(
                    isinstance(key, InstallKey) for key in subject):
                raise ValueError("each possible-match subject needs installation keys")
            subjects.append(subject)
        keys = [key for subject in subjects for key in subject]
        if len(set(keys)) != len(keys):
            raise ValueError("possible-match subjects must not overlap")
        if not isinstance(self.copies, tuple) or not self.copies or not all(
                isinstance(copy, DuplicateCopy) for copy in self.copies):
            raise ValueError("a possible match needs its duplicate copies")
        if {copy.item.key for copy in self.copies} != set(keys):
            raise ValueError("possible-match copies must match its subjects")
        if not any(copy.in_filter for copy in self.copies):
            raise ValueError("a possible match needs at least one filtered entry")
        if not isinstance(self.reasons, tuple) or not self.reasons or not all(
                isinstance(reason, str) and reason.strip() for reason in self.reasons):
            raise ValueError("a possible match needs nonblank reasons")
        if not isinstance(self.mappings, tuple) or not all(
                isinstance(mapping, UpstreamMapping) for mapping in self.mappings):
            raise TypeError("mappings must be a tuple of UpstreamMapping")

    @property
    def kind(self) -> MatchKind:
        return MatchKind.POSSIBLE


@dataclass(frozen=True, slots=True)
class DuplicateReport:
    """Confirmed groups and advisory possible matches for one criteria snapshot."""

    groups: tuple[DuplicateGroup, ...] = ()
    possible_matches: tuple[PossibleMatch, ...] = ()

    def __post_init__(self):
        if not isinstance(self.groups, tuple) or not all(
                isinstance(group, DuplicateGroup) for group in self.groups):
            raise TypeError("groups must be a tuple of DuplicateGroup")
        if not isinstance(self.possible_matches, tuple) or not all(
                isinstance(match, PossibleMatch) for match in self.possible_matches):
            raise TypeError("possible_matches must be a tuple of PossibleMatch")


def _resolve_join(storage) -> StorageJoin | None:
    if storage is None:
        return None
    if isinstance(storage, StorageJoin):
        return storage
    if isinstance(storage, StorageService):
        return storage.current
    raise TypeError("storage must be a StorageJoin, StorageService or None")


def _copy_storage(joined: StorageJoin | None,
                  item: Installation) -> tuple[InstallationStorage | None,
                                                int | None, bool, str]:
    if joined is None:
        return None, None, False, "No storage scan is available."
    summary = joined.for_key(item.key)
    storage = summary if summary.resources or summary.alternatives else None
    if not joined.complete:
        return (storage, None, False,
                "Scan coverage is incomplete; reclaimable bytes are unknown.")
    if storage is None or not storage.resources:
        return storage, None, False, "No storage evidence is available for this copy."
    if storage.unmeasured_resources:
        return (storage, None, False,
                "Some resources are unmeasured; reclaimable bytes are unknown.")
    if storage.installed_payload_bytes is None:
        return storage, None, False, "Installed payload size is unknown."
    savings = storage.category_amounts(ResourceCategory.INSTALLED_PAYLOAD).exclusive_bytes
    reason = ("Only exclusive installed files are estimated. Local data and shared "
              "references are excluded. Actual recovery requires remeasurement.")
    return storage, savings, True, reason


def _copy(item: Installation, in_filter: bool,
          joined: StorageJoin | None) -> DuplicateCopy:
    storage, savings, estimate, reason = _copy_storage(joined, item)
    return DuplicateCopy(
        item,
        in_filter,
        storage=storage,
        expected_savings_bytes=savings,
        expected_savings_is_estimate=estimate,
        expected_savings_reason=reason,
    )


class DuplicateService:
    """Group a complete active inventory; filters only choose displayed entries."""

    def __init__(self, mappings: MappingIndex | Iterable[UpstreamMapping] | None = None,
                 *, storage=None):
        self.mappings = mappings if isinstance(mappings, MappingIndex) else MappingIndex(mappings or ())
        self.storage = storage

    def compare(self, records: Iterable[Installation],
                criteria: InventoryCriteria = InventoryCriteria(),
                storage=None) -> DuplicateReport:
        if not isinstance(criteria, InventoryCriteria):
            raise TypeError("criteria must be an InventoryCriteria")
        joined = _resolve_join(storage if storage is not None else self.storage)
        active: dict[InstallKey, Installation] = {}
        for item in records:
            if not isinstance(item, Installation):
                raise TypeError("records must contain Installation values")
            if not _active(item):
                continue
            previous = active.get(item.key)
            if previous is not None and previous != item:
                raise ValueError("Conflicting records for one installation key")
            active[item.key] = item
        rows = sorted(active.values(), key=lambda item: item.key)
        entry_keys = {item.key for item in filter_inventory(rows, criteria)}
        identities = {item.key: self.mappings.identity(item) for item in rows}

        by_upstream: dict[str, list[Installation]] = {}
        for item in rows:
            upstream_id = identities[item.key].upstream_id
            if upstream_id is not None:
                by_upstream.setdefault(upstream_id, []).append(item)

        groups = []
        confirmed_units: list[tuple[tuple[InstallKey, ...], tuple[Installation, ...]]] = []
        clustered: set[InstallKey] = set()
        for upstream_id in sorted(by_upstream):
            items = by_upstream[upstream_id]
            if len(items) < 2:
                continue
            keys = tuple(item.key for item in items)
            confirmed_units.append((keys, tuple(items)))
            clustered.update(keys)
            if not any(key in entry_keys for key in keys):
                continue
            mappings = _unique_mappings(identities[key].mapping for key in keys)
            reason = ("matching reviewed upstream mapping" if mappings
                      else "matching stable upstream identity")
            copies = tuple(_copy(item, item.key in entry_keys, joined)
                           for item in items)
            footprint = None
            if joined is not None and any(copy.storage for copy in copies):
                footprint = DuplicateFootprint(
                    joined.account.for_keys(keys),
                    {copy.item.key: copy.expected_savings_bytes for copy in copies},
                    not joined.complete or any(copy.storage is None for copy in copies),
                    joined.diagnostics,
                )
            groups.append(DuplicateGroup(
                upstream_id,
                copies,
                (reason,), mappings, footprint,
            ))

        units = list(confirmed_units)
        for item in rows:
            if item.key not in clustered:
                units.append(((item.key,), (item,)))

        by_name: dict[str, dict[int, Installation]] = {}
        for index, (_, items) in enumerate(units):
            for item in items:
                by_name.setdefault(_normalized_name(item.name), {}).setdefault(index, item)

        possible = []
        for normalized_name in sorted(by_name):
            bucket = by_name[normalized_name]
            if len(bucket) < 2:
                continue
            indexes = sorted(bucket, key=lambda index: units[index][0])
            subjects = tuple(units[index][0] for index in indexes)
            if not any(key in entry_keys for subject in subjects for key in subject):
                continue
            copies = tuple(
                _copy(item, item.key in entry_keys, joined)
                for index in indexes for item in units[index][1]
            )
            reasons: list[str] = []
            mappings: list[UpstreamMapping] = []
            for left_pos, left in enumerate(indexes):
                for right in indexes[left_pos + 1:]:
                    evidence = self.mappings.compare(bucket[left], bucket[right])
                    if evidence is not None and evidence.kind is MatchKind.POSSIBLE:
                        reasons.extend(reason for reason in evidence.reasons if reason not in reasons)
                        mappings.extend(evidence.mappings)
            if not reasons:
                reasons.append("same display name without a confirmed upstream identity")
            name = min((item.name for item in bucket.values()), key=lambda value: (value.casefold(), value))
            possible.append(PossibleMatch(
                name, subjects, copies, tuple(reasons), _unique_mappings(mappings),
            ))

        return DuplicateReport(tuple(groups), tuple(possible))


def _unique_mappings(mappings: Iterable[UpstreamMapping | None]) -> tuple[UpstreamMapping, ...]:
    seen = {}
    for mapping in mappings:
        if mapping is not None:
            seen.setdefault(mapping, mapping)
    return tuple(seen.values())
