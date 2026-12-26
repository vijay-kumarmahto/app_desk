"""Stable installation slots and the observations bound to them."""

from dataclasses import dataclass


def _require_ids(**fields: str) -> None:
    for name, value in fields.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a nonblank identifier")


@dataclass(frozen=True, order=True, slots=True)
class Partition:
    """A native root in one environment, owned by a system or user."""

    environment: str
    provider: str
    root_id: str
    scope_owner: str

    def __post_init__(self):
        _require_ids(environment=self.environment, provider=self.provider,
                     root_id=self.root_id, scope_owner=self.scope_owner)


@dataclass(frozen=True, order=True, slots=True)
class InstallKey:
    """A slot independent of revision. Keep branch-qualified native refs intact."""

    partition: Partition
    native_instance: str
    architecture: str
    parallel_slot: str = ""

    def __post_init__(self):
        if not isinstance(self.partition, Partition):
            raise TypeError("partition must be a Partition")
        _require_ids(native_instance=self.native_instance, architecture=self.architecture)
        if self.parallel_slot != "":
            _require_ids(parallel_slot=self.parallel_slot)


@dataclass(frozen=True, slots=True)
class TargetStamp:
    """Observed occupant. Equal stamps alone cannot prove uninterrupted presence."""

    key: InstallKey
    revision: str
    origin: str | None
    incarnation: int = 1
    lifecycle_token: str | None = None

    def __post_init__(self):
        if not isinstance(self.key, InstallKey):
            raise TypeError("key must be an InstallKey")
        if type(self.incarnation) is not int or self.incarnation < 1:
            raise ValueError("incarnation must be a positive integer")
        _require_ids(revision=self.revision)
        if self.origin is not None:
            _require_ids(origin=self.origin)
        if self.lifecycle_token is not None:
            _require_ids(lifecycle_token=self.lifecycle_token)

    def after_reinstall(self, *, revision: str, origin: str | None,
                        lifecycle_token: str | None = None) -> "TargetStamp":
        """Use only after confirmed removal and reappearance, never for a rescan."""
        return TargetStamp(self.key, revision, origin, self.incarnation + 1, lifecycle_token)
