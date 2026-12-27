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


class StorageService:
    """Keep the latest joined storage result and expose detail/sort views."""

    def __init__(self):
        self._lock = Lock()
        self._join: StorageJoin | None = None

    @property
    def current(self) -> StorageJoin | None:
        with self._lock:
            return self._join

    def publish(self, joined: StorageJoin) -> None:
        if not isinstance(joined, StorageJoin):
            raise TypeError("joined must be a StorageJoin")
        with self._lock:
            self._join = joined

    def clear(self) -> None:
        with self._lock:
            self._join = None

    def for_key(self, key: InstallKey) -> InstallationStorage | None:
        _require_key(key)
        joined = self.current
        if joined is None:
            return None
        summary = joined.for_key(key)
        if not summary.resources and not summary.alternatives:
            return None
        return summary

    @property
    def comparable_sizes(self) -> Mapping[InstallKey, int | None]:
        joined = self.current
        return MappingProxyType({}) if joined is None else joined.comparable_sizes
