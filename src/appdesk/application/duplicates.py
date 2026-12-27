"""Group active installations into confirmed duplicates and possible matches."""

from collections.abc import Iterable
from dataclasses import dataclass
from unicodedata import normalize

from appdesk.domain.identity import InstallKey
from appdesk.domain.matching import MappingIndex, MatchKind, UpstreamMapping
from appdesk.domain.software import Installation
from .inventory import InventoryCriteria, filter_inventory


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

    def __post_init__(self):
        if not isinstance(self.item, Installation):
            raise TypeError("item must be an Installation")
        if not _active(self.item):
            raise ValueError("a duplicate copy must be a verified present installation")
        if not isinstance(self.in_filter, bool):
            raise TypeError("in_filter must be a boolean")
        if self.running is not None and not isinstance(self.running, bool):
            raise TypeError("running must be a boolean or unknown")

    @property
    def out_of_filter(self) -> bool:
        return not self.in_filter


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    """Confirmed copies of one upstream identity across distinct installation keys."""

    upstream_id: str
    copies: tuple[DuplicateCopy, ...]
    reasons: tuple[str, ...]
    mappings: tuple[UpstreamMapping, ...] = ()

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

    @property
    def kind(self) -> MatchKind:
        return MatchKind.CONFIRMED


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


class DuplicateService:
    """Group a complete active inventory; filters only choose displayed entries."""

    def __init__(self, mappings: MappingIndex | Iterable[UpstreamMapping] | None = None):
        self.mappings = mappings if isinstance(mappings, MappingIndex) else MappingIndex(mappings or ())

    def compare(self, records: Iterable[Installation],
                criteria: InventoryCriteria = InventoryCriteria()) -> DuplicateReport:
        if not isinstance(criteria, InventoryCriteria):
            raise TypeError("criteria must be an InventoryCriteria")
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
            groups.append(DuplicateGroup(
                upstream_id,
                tuple(DuplicateCopy(item, item.key in entry_keys) for item in items),
                (reason,), mappings,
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
                DuplicateCopy(item, item.key in entry_keys)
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
