"""Deduplicated storage accounting over scan-local resource evidence.

A resource is counted once within a scan and measurement basis. Exclusive
resources belong to exactly one known installation. Resources with several
owners, unknown ownership or no attributable owner remain in the shared bucket
and never become exclusive usage. Verified and estimated amounts stay
separate; a resource without bytes is counted as unmeasured.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from types import MappingProxyType

from .identity import InstallKey
from .software import optional_bytes


def _require_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")
    return value


def _require_count(value: object, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


class ResourceCategory(Enum):
    """Separate buckets for installed payload and local application files."""

    INSTALLED_PAYLOAD = "installed payload"
    DATA = "data"
    CACHE = "cache"
    CONFIGURATION = "configuration"
    SHARED_DEPENDENCY = "shared dependency"


class MeasurementMethod(Enum):
    """How resource bytes were observed. Never mix methods in one resource ID."""

    NATIVE = "native"
    FILESYSTEM = "filesystem"
    PROVIDER_REPORTED = "provider reported"


class MeasurementQuality(Enum):
    """Unknown is reserved for a resource whose byte count is unavailable."""

    VERIFIED = "verified"
    ESTIMATED = "estimated"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class ResourceEvidence:
    """One resource observed in a scan, with its complete known owner set.

    ``owners`` is None when ownership is unknown and an empty frozenset when
    no installation owns the resource. Neither form can be exclusive.
    """

    scan_id: str
    resource_id: str
    category: ResourceCategory
    owners: frozenset[InstallKey] | None
    allocated_bytes: int | None
    method: MeasurementMethod
    quality: MeasurementQuality

    def __post_init__(self):
        _require_text(self.scan_id, "scan_id")
        _require_text(self.resource_id, "resource_id")
        if not isinstance(self.category, ResourceCategory):
            raise TypeError("category must be a ResourceCategory")
        if self.owners is not None:
            if not isinstance(self.owners, frozenset) or not all(
                    isinstance(key, InstallKey) for key in self.owners):
                raise TypeError("owners must be a frozenset of InstallKey or None")
        if not isinstance(self.method, MeasurementMethod):
            raise TypeError("method must be a MeasurementMethod")
        if not isinstance(self.quality, MeasurementQuality):
            raise TypeError("quality must be a MeasurementQuality")
        if self.allocated_bytes is None:
            if self.quality is not MeasurementQuality.UNKNOWN:
                raise ValueError("an unmeasured resource must have unknown quality")
        else:
            if optional_bytes(self.allocated_bytes) is None:
                raise ValueError("allocated_bytes must be an unsigned 64-bit integer or None")
            if self.quality is MeasurementQuality.UNKNOWN:
                raise ValueError("a measured resource needs verified or estimated quality")

    @property
    def key(self) -> tuple[str, str]:
        return self.scan_id, self.resource_id

    @property
    def is_exclusive(self) -> bool:
        return self.owners is not None and len(self.owners) == 1


@dataclass(frozen=True, slots=True)
class StorageAmounts:
    """Byte totals split by ownership and measurement quality."""

    exclusive_verified_bytes: int = 0
    exclusive_estimated_bytes: int = 0
    shared_verified_bytes: int = 0
    shared_estimated_bytes: int = 0
    unmeasured_resources: int = 0

    def __post_init__(self):
        for name in ("exclusive_verified_bytes", "exclusive_estimated_bytes",
                     "shared_verified_bytes", "shared_estimated_bytes",
                     "unmeasured_resources"):
            _require_count(getattr(self, name), name)

    def __add__(self, other: object) -> "StorageAmounts":
        if not isinstance(other, StorageAmounts):
            return NotImplemented
        return StorageAmounts(
            self.exclusive_verified_bytes + other.exclusive_verified_bytes,
            self.exclusive_estimated_bytes + other.exclusive_estimated_bytes,
            self.shared_verified_bytes + other.shared_verified_bytes,
            self.shared_estimated_bytes + other.shared_estimated_bytes,
            self.unmeasured_resources + other.unmeasured_resources,
        )

    @property
    def exclusive_bytes(self) -> int:
        return self.exclusive_verified_bytes + self.exclusive_estimated_bytes

    @property
    def shared_bytes(self) -> int:
        return self.shared_verified_bytes + self.shared_estimated_bytes

    @property
    def verified_bytes(self) -> int:
        return self.exclusive_verified_bytes + self.shared_verified_bytes

    @property
    def estimated_bytes(self) -> int:
        return self.exclusive_estimated_bytes + self.shared_estimated_bytes

    @property
    def total_bytes(self) -> int:
        return self.exclusive_bytes + self.shared_bytes

    @property
    def known_bytes(self) -> int:
        return self.total_bytes


def _category_mapping(
        values: Mapping[ResourceCategory, StorageAmounts] | None = None) -> Mapping[ResourceCategory, StorageAmounts]:
    normalized: dict[ResourceCategory, StorageAmounts] = {}
    for category in ResourceCategory:
        amount = (values or {}).get(category, StorageAmounts())
        if not isinstance(amount, StorageAmounts):
            raise TypeError("by_category values must be StorageAmounts")
        normalized[category] = amount
    return MappingProxyType(normalized)


def _sum_categories(by_category: Mapping[ResourceCategory, StorageAmounts]) -> StorageAmounts:
    total = StorageAmounts()
    for amount in by_category.values():
        total = total + amount
    return total


@dataclass(frozen=True, slots=True)
class StorageView:
    """Totals and category breakdown for one resource selection."""

    totals: StorageAmounts
    by_category: Mapping[ResourceCategory, StorageAmounts]

    def __post_init__(self):
        if not isinstance(self.totals, StorageAmounts):
            raise TypeError("totals must be StorageAmounts")
        if not isinstance(self.by_category, Mapping):
            raise TypeError("by_category must be a mapping")
        if set(self.by_category) != set(ResourceCategory):
            raise ValueError("by_category must contain every ResourceCategory")
        by_category = _category_mapping(self.by_category)
        if _sum_categories(by_category) != self.totals:
            raise ValueError("totals must equal the category breakdown")
        object.__setattr__(self, "by_category", by_category)

    @property
    def exclusive_bytes(self) -> int:
        return self.totals.exclusive_bytes

    @property
    def shared_bytes(self) -> int:
        return self.totals.shared_bytes

    @property
    def verified_bytes(self) -> int:
        return self.totals.verified_bytes

    @property
    def estimated_bytes(self) -> int:
        return self.totals.estimated_bytes

    @property
    def total_bytes(self) -> int:
        return self.totals.total_bytes

    @property
    def unmeasured_resources(self) -> int:
        return self.totals.unmeasured_resources


def _aggregate(
        resources: tuple[ResourceEvidence, ...],
        selected: frozenset[InstallKey] | None = None) -> StorageView:
    totals = StorageAmounts()
    by_category = {category: StorageAmounts() for category in ResourceCategory}
    for resource in resources:
        if selected is not None:
            if resource.owners is None or resource.owners.isdisjoint(selected):
                continue
        if resource.allocated_bytes is None:
            delta = StorageAmounts(unmeasured_resources=1)
        else:
            exclusive = resource.is_exclusive
            estimated = resource.quality is MeasurementQuality.ESTIMATED
            delta = StorageAmounts(
                exclusive_verified_bytes=(
                    resource.allocated_bytes if exclusive and not estimated else 0),
                exclusive_estimated_bytes=(
                    resource.allocated_bytes if exclusive and estimated else 0),
                shared_verified_bytes=(
                    resource.allocated_bytes if not exclusive and not estimated else 0),
                shared_estimated_bytes=(
                    resource.allocated_bytes if not exclusive and estimated else 0),
            )
        totals = totals + delta
        by_category[resource.category] = by_category[resource.category] + delta
    return StorageView(totals, by_category)


@dataclass(frozen=True, slots=True)
class StorageAccount:
    """Normalized resources and their deduplicated totals for one or more scans."""

    resources: tuple[ResourceEvidence, ...]
    totals: StorageAmounts
    by_category: Mapping[ResourceCategory, StorageAmounts]

    def __post_init__(self):
        if not isinstance(self.resources, tuple) or not all(
                isinstance(resource, ResourceEvidence) for resource in self.resources):
            raise TypeError("resources must be a tuple of ResourceEvidence")
        if not isinstance(self.totals, StorageAmounts):
            raise TypeError("totals must be StorageAmounts")
        if not isinstance(self.by_category, Mapping):
            raise TypeError("by_category must be a mapping")
        if set(self.by_category) != set(ResourceCategory):
            raise ValueError("by_category must contain every ResourceCategory")
        by_category = _category_mapping(self.by_category)
        if _sum_categories(by_category) != self.totals:
            raise ValueError("totals must equal the category breakdown")
        object.__setattr__(self, "by_category", by_category)

    @property
    def exclusive_bytes(self) -> int:
        return self.totals.exclusive_bytes

    @property
    def shared_bytes(self) -> int:
        return self.totals.shared_bytes

    @property
    def verified_bytes(self) -> int:
        return self.totals.verified_bytes

    @property
    def estimated_bytes(self) -> int:
        return self.totals.estimated_bytes

    @property
    def total_bytes(self) -> int:
        return self.totals.total_bytes

    @property
    def unmeasured_resources(self) -> int:
        return self.totals.unmeasured_resources

    def for_keys(self, keys: Iterable[InstallKey]) -> StorageView:
        """Footprint of resources attributed to any selected key.

        The full stored owner set still decides exclusivity, so a shared
        resource remains shared when another owner is outside the selection.
        """
        selected = frozenset(keys)
        if not all(isinstance(key, InstallKey) for key in selected):
            raise TypeError("keys must contain InstallKey values")
        return _aggregate(self.resources, selected)

    def for_owner(self, key: InstallKey) -> StorageView:
        if not isinstance(key, InstallKey):
            raise TypeError("key must be an InstallKey")
        return self.for_keys((key,))


def _merge(first: ResourceEvidence, second: ResourceEvidence) -> ResourceEvidence:
    if (first.category, first.allocated_bytes, first.method, first.quality) != (
            second.category, second.allocated_bytes, second.method, second.quality):
        raise ValueError(f"conflicting evidence for resource {first.scan_id}/{first.resource_id}")
    if first.owners is None or second.owners is None:
        owners = None
    else:
        owners = first.owners | second.owners
    return replace(first, owners=owners)


def account_resources(resources: Iterable[ResourceEvidence]) -> StorageAccount:
    """Union resources by scan-local ID before summing any bytes."""
    grouped: dict[tuple[str, str], ResourceEvidence] = {}
    for resource in resources:
        if not isinstance(resource, ResourceEvidence):
            raise TypeError("resources must contain ResourceEvidence values")
        previous = grouped.get(resource.key)
        grouped[resource.key] = resource if previous is None else _merge(previous, resource)
    ordered = tuple(grouped[key] for key in sorted(grouped))
    view = _aggregate(ordered)
    return StorageAccount(ordered, view.totals, view.by_category)
