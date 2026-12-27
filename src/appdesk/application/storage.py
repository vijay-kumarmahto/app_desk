"""Join provider payload estimates with filesystem measurements for one scan.

Payload sizes reported by providers are estimates about an installation's
installed payload. Filesystem measurements describe allocated bytes for a
separate root category. Both use Phase 36 resource accounting, but overlapping
filesystem payload scans are kept as separate alternatives instead of being
summed with provider estimates. Results feed the details model and storage
sorting as comparable per-installation sizes.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from threading import Lock
from types import MappingProxyType

from appdesk.domain.accounting import (
    MeasurementMethod,
    MeasurementQuality,
    ResourceCategory,
    ResourceEvidence,
    StorageAccount,
    StorageAmounts,
    StorageView,
    account_resources,
)
from appdesk.domain.evidence import Coverage
from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation
from .inventory import InventoryCriteria, filter_inventory, source_label


def _require_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")
    return value


def _require_key(key: object) -> InstallKey:
    if not isinstance(key, InstallKey):
        raise TypeError("key must be an InstallKey")
    return key


def _require_key_tuple(values: object, name: str) -> tuple[ResourceEvidence, ...]:
    if not isinstance(values, tuple) or not all(
            isinstance(item, ResourceEvidence) for item in values):
        raise TypeError(f"{name} must be a tuple of ResourceEvidence")
    return values


def _require_diagnostics(values: object) -> tuple[str, ...]:
    if not isinstance(values, tuple) or not all(
            isinstance(item, str) and item.strip() for item in values):
        raise ValueError("diagnostics must be a tuple of nonblank strings")
    return values


def _payload_resource_id(key: InstallKey) -> str:
    partition = key.partition
    identity = [partition.environment, partition.provider, partition.root_id,
                partition.scope_owner, key.native_instance, key.architecture,
                key.parallel_slot]
    return "payload:" + json.dumps(identity, separators=(",", ":"))


def payload_evidence(records: Iterable[Installation],
                     *, scan_id: str) -> tuple[ResourceEvidence, ...]:
    """Project active verified installations into provider payload evidence."""
    _require_text(scan_id, "scan_id")
    active: dict[InstallKey, Installation] = {}
    for item in records:
        if not isinstance(item, Installation):
            raise TypeError("records must contain Installation values")
        if not item.verified or not item.is_installed:
            continue
        previous = active.get(item.key)
        if previous is not None and previous != item:
            raise ValueError("Conflicting records for one installation key")
        active[item.key] = item
    evidence = []
    for key in sorted(active):
        item = active[key]
        size = item.installed_bytes
        quality = (MeasurementQuality.UNKNOWN if size is None
                   else MeasurementQuality.ESTIMATED)
        evidence.append(ResourceEvidence(
            scan_id,
            _payload_resource_id(key),
            ResourceCategory.INSTALLED_PAYLOAD,
            frozenset({key}),
            size,
            MeasurementMethod.PROVIDER_REPORTED,
            quality,
        ))
    return tuple(evidence)


def _measurement_parts(value: object) -> tuple[ResourceEvidence, Coverage, tuple[str, ...]]:
    if isinstance(value, ResourceEvidence):
        return value, Coverage.COMPLETE, ()
    evidence = getattr(value, "evidence", None)
    if not isinstance(evidence, ResourceEvidence):
        raise TypeError("measurements must be ResourceEvidence or measured root results")
    coverage = getattr(value, "coverage", Coverage.COMPLETE)
    if not isinstance(coverage, Coverage):
        raise TypeError("measurement coverage must be a Coverage")
    diagnostics = getattr(value, "diagnostics", ())
    if not isinstance(diagnostics, tuple) or not all(
            isinstance(item, str) and item.strip() for item in diagnostics):
        raise ValueError("measurement diagnostics must be nonblank strings")
    return evidence, coverage, diagnostics


@dataclass(frozen=True, slots=True)
class InstallationStorage:
    """Joined storage amounts and separate alternatives for one installation."""

    key: InstallKey
    view: StorageView
    resources: tuple[ResourceEvidence, ...] = ()
    alternatives: tuple[ResourceEvidence, ...] = ()

    def __post_init__(self):
        _require_key(self.key)
        if not isinstance(self.view, StorageView):
            raise TypeError("view must be a StorageView")
        _require_key_tuple(self.resources, "resources")
        _require_key_tuple(self.alternatives, "alternatives")
        for resource in self.resources:
            if resource.owners is None or self.key not in resource.owners:
                raise ValueError("resources must be attributed to this installation")

    def category_amounts(self, category: ResourceCategory) -> StorageAmounts:
        if not isinstance(category, ResourceCategory):
            raise TypeError("category must be a ResourceCategory")
        return self.view.by_category[category]

    def category_bytes(self, category: ResourceCategory) -> int | None:
        """Known bytes in one category, or unknown when nothing was measured."""
        if not isinstance(category, ResourceCategory):
            raise TypeError("category must be a ResourceCategory")
        matching = [item for item in self.resources if item.category is category]
        if not any(item.allocated_bytes is not None for item in matching):
            return None
        return self.view.by_category[category].total_bytes

    @property
    def installed_payload_bytes(self) -> int | None:
        return self.category_bytes(ResourceCategory.INSTALLED_PAYLOAD)

    @property
    def data_bytes(self) -> int | None:
        return self.category_bytes(ResourceCategory.DATA)

    @property
    def cache_bytes(self) -> int | None:
        return self.category_bytes(ResourceCategory.CACHE)

    @property
    def configuration_bytes(self) -> int | None:
        return self.category_bytes(ResourceCategory.CONFIGURATION)

    @property
    def attributable_bytes(self) -> int | None:
        """Exclusive known bytes, keeping shared references outside the total."""
        if not any(item.is_exclusive and item.allocated_bytes is not None
                   for item in self.resources):
            return None
        return self.view.exclusive_bytes

    @property
    def shared_bytes(self) -> int | None:
        if not any(not item.is_exclusive and item.allocated_bytes is not None
                   for item in self.resources):
            return None
        return self.view.shared_bytes

    @property
    def has_shared_resources(self) -> bool:
        return any(not item.is_exclusive for item in self.resources)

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
    def comparable_bytes(self) -> int | None:
        """Known exclusive attributable bytes used for storage sorting."""
        return self.attributable_bytes

    @property
    def quality(self) -> MeasurementQuality:
        measured = [item for item in self.resources if item.allocated_bytes is not None]
        if not measured:
            return MeasurementQuality.UNKNOWN
        if any(item.quality is MeasurementQuality.ESTIMATED for item in measured):
            return MeasurementQuality.ESTIMATED
        return MeasurementQuality.VERIFIED


@dataclass(frozen=True, slots=True)
class StorageJoin:
    """All resources for one scan, with overlapping payload scans separated."""

    scan_id: str
    resources: tuple[ResourceEvidence, ...] = ()
    alternatives: tuple[ResourceEvidence, ...] = ()
    coverage: Coverage = Coverage.COMPLETE
    diagnostics: tuple[str, ...] = ()
    account: StorageAccount = field(init=False)

    def __post_init__(self):
        _require_text(self.scan_id, "scan_id")
        _require_key_tuple(self.resources, "resources")
        _require_key_tuple(self.alternatives, "alternatives")
        if not isinstance(self.coverage, Coverage):
            raise TypeError("coverage must be a Coverage")
        _require_diagnostics(self.diagnostics)
        for resource in self.resources + self.alternatives:
            if resource.scan_id != self.scan_id:
                raise ValueError("all joined evidence must use one scan ID")
        account = account_resources(self.resources)
        object.__setattr__(self, "resources", account.resources)
        object.__setattr__(self, "account", account)

    @property
    def complete(self) -> bool:
        return self.coverage is Coverage.COMPLETE

    def for_key(self, key: InstallKey) -> InstallationStorage:
        _require_key(key)
        resources = tuple(
            item for item in self.resources
            if item.owners is not None and key in item.owners
        )
        alternatives = tuple(
            item for item in self.alternatives
            if item.owners is not None and key in item.owners
        )
        return InstallationStorage(
            key,
            self.account.for_owner(key),
            resources,
            alternatives,
        )

    @property
    def comparable_sizes(self) -> Mapping[InstallKey, int | None]:
        """Comparable attributable sizes for every known owner in the join."""
        keys: set[InstallKey] = set()
        for resource in self.resources:
            if resource.owners:
                keys.update(resource.owners)
        sizes = {key: self.for_key(key).comparable_bytes for key in sorted(keys)}
        return MappingProxyType(sizes)


def join_storage(
        records: Iterable[Installation],
        measurements: Iterable[object] = (),
        *,
        scan_id: str,
) -> StorageJoin:
    """Join provider payload estimates and data measurements for one scan.

    Non-payload measurements join the scan account by their resource IDs.
    Filesystem measurements of installed payloads are overlapping alternatives
    to provider estimates: they stay in ``alternatives`` and are never added
    to the attributable total.
    """
    _require_text(scan_id, "scan_id")
    payload = payload_evidence(records, scan_id=scan_id)
    resources = list(payload)
    alternatives: list[ResourceEvidence] = []
    coverages: list[Coverage] = []
    diagnostics: list[str] = []
    for value in measurements:
        evidence, coverage, notes = _measurement_parts(value)
        if evidence.scan_id != scan_id:
            raise ValueError("all joined evidence must use one scan ID")
        coverages.append(coverage)
        diagnostics.extend(notes)
        if evidence.category is ResourceCategory.INSTALLED_PAYLOAD:
            alternatives.append(evidence)
        else:
            resources.append(evidence)
    if not coverages or all(item is Coverage.COMPLETE for item in coverages):
        coverage = Coverage.COMPLETE
    elif all(item is Coverage.INACCESSIBLE for item in coverages):
        coverage = Coverage.INACCESSIBLE
    else:
        coverage = Coverage.INCOMPLETE
    unique_diagnostics = tuple(dict.fromkeys(diagnostics))
    return StorageJoin(
        scan_id,
        tuple(resources),
        tuple(alternatives),
        coverage,
        unique_diagnostics,
    )


def _empty_view() -> StorageView:
    empty = StorageAmounts()
    return StorageView(empty, {category: StorageAmounts()
                               for category in ResourceCategory})


def _view_for(resources: Iterable[ResourceEvidence]) -> StorageView:
    account = account_resources(resources)
    return StorageView(account.totals, account.by_category)


def _require_amount_view(value: object, name: str) -> StorageView:
    if not isinstance(value, StorageView):
        raise TypeError(f"{name} must be a StorageView")
    return value


@dataclass(frozen=True, slots=True)
class StorageGroup:
    """One source or software-type bucket in a reconciled breakdown.

    Shared resources are assigned to a dedicated shared bucket instead of
    being charged to every group that references them.
    """

    label: str
    keys: tuple[InstallKey, ...]
    view: StorageView
    shared: bool = False

    def __post_init__(self):
        _require_text(self.label, "label")
        if not isinstance(self.keys, tuple) or not all(
                isinstance(key, InstallKey) for key in self.keys):
            raise TypeError("keys must be a tuple of InstallKey values")
        _require_amount_view(self.view, "view")
        if not isinstance(self.shared, bool):
            raise TypeError("shared must be explicit")

    @property
    def total_bytes(self) -> int:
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


@dataclass(frozen=True, slots=True)
class StorageConsumer:
    """One filtered installation and its joined storage evidence."""

    item: Installation
    storage: InstallationStorage | None = None

    def __post_init__(self):
        if not isinstance(self.item, Installation):
            raise TypeError("item must be an Installation")
        if self.storage is not None:
            if not isinstance(self.storage, InstallationStorage):
                raise TypeError("storage must be an InstallationStorage or None")
            if self.storage.key != self.item.key:
                raise ValueError("storage must belong to the consumer key")

    @property
    def key(self) -> InstallKey:
        return self.item.key

    @property
    def attributable_bytes(self) -> int | None:
        return None if self.storage is None else self.storage.comparable_bytes

    @property
    def shared_bytes(self) -> int | None:
        return None if self.storage is None else self.storage.shared_bytes

    @property
    def referenced_bytes(self) -> int | None:
        return None if self.storage is None else self.storage.view.total_bytes

    @property
    def quality(self) -> MeasurementQuality:
        return (MeasurementQuality.UNKNOWN if self.storage is None
                else self.storage.quality)


@dataclass(frozen=True, slots=True)
class StorageReport:
    """Filtered, reconciled storage breakdown for one criteria snapshot."""

    criteria: InventoryCriteria
    scan_id: str | None = None
    measured_at: datetime | None = None
    coverage: Coverage = Coverage.INACCESSIBLE
    diagnostics: tuple[str, ...] = ()
    view: StorageView = field(default_factory=_empty_view)
    by_source: tuple[StorageGroup, ...] = ()
    by_type: tuple[StorageGroup, ...] = ()
    consumers: tuple[StorageConsumer, ...] = ()
    recoverable_cache_bytes: int | None = None
    recoverable_cache_is_estimate: bool = False
    recoverable_cache_reason: str = "No storage scan is available."

    def __post_init__(self):
        if not isinstance(self.criteria, InventoryCriteria):
            raise TypeError("criteria must be an InventoryCriteria")
        if self.scan_id is not None:
            _require_text(self.scan_id, "scan_id")
        if self.measured_at is not None and not isinstance(self.measured_at, datetime):
            raise TypeError("measured_at must be a datetime or None")
        if not isinstance(self.coverage, Coverage):
            raise TypeError("coverage must be a Coverage")
        _require_diagnostics(self.diagnostics)
        _require_amount_view(self.view, "view")
        for name in ("by_source", "by_type"):
            groups = getattr(self, name)
            if not isinstance(groups, tuple) or not all(
                    isinstance(group, StorageGroup) for group in groups):
                raise TypeError(f"{name} must be a tuple of StorageGroup")
        if not isinstance(self.consumers, tuple) or not all(
                isinstance(consumer, StorageConsumer) for consumer in self.consumers):
            raise TypeError("consumers must be a tuple of StorageConsumer")
        if self.recoverable_cache_bytes is not None:
            if type(self.recoverable_cache_bytes) is not int or self.recoverable_cache_bytes < 0:
                raise ValueError("recoverable_cache_bytes must be nonnegative bytes or None")
        if not isinstance(self.recoverable_cache_is_estimate, bool):
            raise TypeError("recoverable_cache_is_estimate must be explicit")
        _require_text(self.recoverable_cache_reason, "recoverable_cache_reason")

    @property
    def has_scan(self) -> bool:
        return self.scan_id is not None

    @property
    def complete(self) -> bool:
        return self.has_scan and self.coverage is Coverage.COMPLETE

    @property
    def partial(self) -> bool:
        return self.has_scan and self.coverage is not Coverage.COMPLETE

    @property
    def component_count(self) -> int:
        return len(self.consumers)

    @property
    def by_category(self) -> Mapping[ResourceCategory, StorageAmounts]:
        return self.view.by_category

    @property
    def exclusive_bytes(self) -> int:
        return self.view.exclusive_bytes

    @property
    def shared_bytes(self) -> int:
        return self.view.shared_bytes

    @property
    def exclusive_known_bytes(self) -> int:
        return self.exclusive_bytes

    @property
    def shared_known_bytes(self) -> int:
        return self.shared_bytes

    @property
    def verified_bytes(self) -> int:
        return self.view.verified_bytes

    @property
    def estimated_bytes(self) -> int:
        return self.view.estimated_bytes

    @property
    def total_bytes(self) -> int:
        return self.view.total_bytes

    @property
    def unmeasured_resources(self) -> int:
        return self.view.unmeasured_resources


def _selected_breakdown(
        resources: tuple[ResourceEvidence, ...],
        selected: tuple[Installation, ...],
        labels: Mapping[InstallKey, str],
        *,
        shared_label: str) -> tuple[StorageGroup, ...]:
    buckets: dict[str, list[ResourceEvidence]] = {}
    for item in selected:
        buckets.setdefault(labels[item.key], [])
    shared: list[ResourceEvidence] = []
    for resource in resources:
        if resource.is_exclusive:
            owner = next(iter(resource.owners))
            label = labels.get(owner)
            if label is None:
                shared.append(resource)
            else:
                buckets[label].append(resource)
        else:
            shared.append(resource)
    keys_by_label: dict[str, list[InstallKey]] = {}
    for item in selected:
        keys_by_label.setdefault(labels[item.key], []).append(item.key)
    groups = []
    for label in sorted(buckets, key=lambda value: (value.casefold(), value)):
        groups.append(StorageGroup(
            label,
            tuple(sorted(keys_by_label[label])),
            _view_for(buckets[label]),
        ))
    if shared:
        groups.append(StorageGroup(
            shared_label,
            (),
            _view_for(shared),
            shared=True,
        ))
    return tuple(groups)


def _active_installations(records: Iterable[Installation]) -> tuple[Installation, ...]:
    active: dict[InstallKey, Installation] = {}
    for item in records:
        if not isinstance(item, Installation):
            raise TypeError("records must contain Installation values")
        if not item.verified or not item.is_installed:
            continue
        previous = active.get(item.key)
        if previous is not None and previous != item:
            raise ValueError("Conflicting records for one installation key")
        active[item.key] = item
    return tuple(active[key] for key in sorted(active))


def analyze(records: Iterable[Installation],
            criteria: InventoryCriteria = InventoryCriteria(),
            joined: StorageJoin | None = None,
            *,
            scan_id: str | None = None,
            measured_at: datetime | None = None) -> StorageReport:
    """Analyze the matching filtered installations from one joined scan.

    The result recomputes source/type totals from resource membership, keeps
    shared resources in one shared bucket per breakdown, and refuses to claim
    recoverable cache bytes when coverage is incomplete.
    """
    if not isinstance(criteria, InventoryCriteria):
        raise TypeError("criteria must be an InventoryCriteria")
    if joined is not None and not isinstance(joined, StorageJoin):
        raise TypeError("joined must be a StorageJoin or None")
    if scan_id is not None:
        _require_text(scan_id, "scan_id")
    if joined is not None and scan_id is not None and joined.scan_id != scan_id:
        raise ValueError("joined storage does not use the requested scan ID")
    if measured_at is not None and not isinstance(measured_at, datetime):
        raise TypeError("measured_at must be a datetime or None")

    active = _active_installations(records)
    matched = tuple(filter_inventory(active, criteria))
    selected = frozenset(item.key for item in matched)

    if joined is None:
        consumers = tuple(StorageConsumer(item) for item in matched)
        return StorageReport(
            criteria,
            scan_id,
            measured_at,
            Coverage.INACCESSIBLE,
            (),
            _empty_view(),
            (),
            (),
            consumers,
            None,
            False,
            "No storage scan is available.",
        )

    selected_resources = tuple(
        resource for resource in joined.resources
        if resource.owners is not None
        and not resource.owners.isdisjoint(selected)
    )
    view = joined.account.for_keys(selected)
    source_labels = {item.key: source_label(item) for item in matched}
    type_labels = {item.key: item.software_type for item in matched}
    by_source = _selected_breakdown(
        selected_resources, matched, source_labels,
        shared_label="Shared (cross-source)",
    )
    by_type = _selected_breakdown(
        selected_resources, matched, type_labels,
        shared_label="Shared (cross-type)",
    )

    consumers = []
    for item in matched:
        summary = joined.for_key(item.key)
        consumers.append(StorageConsumer(
            item,
            summary if summary.resources or summary.alternatives else None,
        ))
    consumers.sort(key=lambda consumer: (
        consumer.attributable_bytes is None,
        -(consumer.attributable_bytes or 0),
        consumer.key,
    ))

    if not joined.complete:
        recoverable_bytes = None
        recoverable_is_estimate = False
        recoverable_reason = (
            "Scan coverage is incomplete; no exact recoverable cache "
            "amount can be claimed."
        )
    else:
        cache_resources = [
            resource for resource in selected_resources
            if resource.category is ResourceCategory.CACHE
            and resource.is_exclusive
            and resource.allocated_bytes is not None
        ]
        recoverable_bytes = sum(
            resource.allocated_bytes for resource in cache_resources)
        recoverable_is_estimate = True
        recoverable_reason = (
            "Estimated from exclusive cache resources; cleanup is not "
            "verified, so this is not an exact saving."
        )

    return StorageReport(
        criteria,
        joined.scan_id,
        measured_at,
        joined.coverage,
        joined.diagnostics,
        view,
        by_source,
        by_type,
        tuple(consumers),
        recoverable_bytes,
        recoverable_is_estimate,
        recoverable_reason,
    )


class StorageService:
    """Keep the latest joined storage result and expose detail/sort views."""

    def __init__(self):
        self._lock = Lock()
        self._join: StorageJoin | None = None
        self._measured_at: datetime | None = None

    @property
    def current(self) -> StorageJoin | None:
        with self._lock:
            return self._join

    @property
    def measured_at(self) -> datetime | None:
        with self._lock:
            return self._measured_at

    def publish(self, joined: StorageJoin, *,
                measured_at: datetime | None = None) -> None:
        if not isinstance(joined, StorageJoin):
            raise TypeError("joined must be a StorageJoin")
        if measured_at is not None and not isinstance(measured_at, datetime):
            raise TypeError("measured_at must be a datetime or None")
        with self._lock:
            self._join = joined
            self._measured_at = (measured_at if measured_at is not None
                                 else datetime.now(timezone.utc))

    def clear(self) -> None:
        with self._lock:
            self._join = None
            self._measured_at = None

    def for_key(self, key: InstallKey) -> InstallationStorage | None:
        _require_key(key)
        joined = self.current
        if joined is None:
            return None
        summary = joined.for_key(key)
        if not summary.resources and not summary.alternatives:
            return None
        return summary

    def analyze(self, records: Iterable[Installation],
                criteria: InventoryCriteria = InventoryCriteria(), *,
                scan_id: str | None = None) -> StorageReport:
        """Run an on-demand report over the latest published join."""
        return analyze(records, criteria, self.current,
                       scan_id=scan_id, measured_at=self.measured_at)

    @property
    def comparable_sizes(self) -> Mapping[InstallKey, int | None]:
        joined = self.current
        return MappingProxyType({}) if joined is None else joined.comparable_sizes
