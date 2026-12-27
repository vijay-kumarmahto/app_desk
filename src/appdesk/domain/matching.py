"""Vetted upstream identity mappings for confirmed and possible matches.

A stable upstream identity or an active reviewed mapping can confirm that two
distinct installation keys refer to one application. Display-name agreement
alone only produces a possible match, and a revoked mapping never confirms.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum
from types import MappingProxyType
from unicodedata import normalize

from .identity import InstallKey
from .software import Installation


def _require_text(**fields: str) -> None:
    for name, value in fields.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a nonblank identifier")


def _require_review_version(value: object, name: str = "review_version") -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _normalized_name(value: str) -> str:
    return normalize("NFC", value.strip()).casefold()


@dataclass(frozen=True, slots=True)
class MappingProvenance:
    """Trusted origin of one reviewed upstream mapping."""

    source: str
    reference: str

    def __post_init__(self):
        _require_text(source=self.source, reference=self.reference)


@dataclass(frozen=True, slots=True)
class MappingRevocation:
    """Audit record that withdraws a mapping's confirmation."""

    reason: str
    review_version: int

    def __post_init__(self):
        _require_text(reason=self.reason)
        _require_review_version(self.review_version)


@dataclass(frozen=True, slots=True)
class UpstreamMapping:
    """Reviewed native provider identity bound to one stable upstream ID."""

    provider: str
    native_id: str
    upstream_id: str
    provenance: MappingProvenance
    review_version: int
    revocation: MappingRevocation | None = None

    def __post_init__(self):
        _require_text(provider=self.provider, native_id=self.native_id,
                      upstream_id=self.upstream_id)
        if not isinstance(self.provenance, MappingProvenance):
            raise TypeError("provenance must be a MappingProvenance")
        _require_review_version(self.review_version)
        if self.revocation is not None:
            if not isinstance(self.revocation, MappingRevocation):
                raise TypeError("revocation must be a MappingRevocation")
            if self.revocation.review_version < self.review_version:
                raise ValueError("revocation review version cannot predate the mapping review")

    @property
    def is_active(self) -> bool:
        return self.revocation is None

    def revoke(self, reason: str, review_version: int) -> "UpstreamMapping":
        """Return an audited revoked copy; it cannot confirm any match."""
        if self.revocation is not None:
            raise ValueError("Upstream mapping is already revoked")
        revocation = MappingRevocation(reason, review_version)
        if revocation.review_version < self.review_version:
            raise ValueError("revocation review version cannot predate the mapping review")
        return replace(self, revocation=revocation)


@dataclass(frozen=True, slots=True)
class IdentityEvidence:
    """Resolved upstream identity and the mapping evidence, if any."""

    upstream_id: str | None = None
    mapping: UpstreamMapping | None = None
    revoked_mapping: UpstreamMapping | None = None

    def __post_init__(self):
        if self.upstream_id is not None:
            _require_text(upstream_id=self.upstream_id)
        if self.mapping is not None:
            if not isinstance(self.mapping, UpstreamMapping):
                raise TypeError("mapping must be an UpstreamMapping")
            if not self.mapping.is_active:
                raise ValueError("mapping evidence must be active")
            if self.upstream_id is None:
                raise ValueError("an active mapping supplies an upstream identity")
            if self.upstream_id != self.mapping.upstream_id:
                raise ValueError("mapping evidence must match the resolved upstream identity")
        if self.revoked_mapping is not None:
            if not isinstance(self.revoked_mapping, UpstreamMapping):
                raise TypeError("revoked_mapping must be an UpstreamMapping")
            if self.revoked_mapping.is_active:
                raise ValueError("revoked_mapping evidence must be revoked")
            if self.upstream_id is not None:
                raise ValueError("a revoked mapping cannot provide confirmation")
        if self.mapping is not None and self.revoked_mapping is not None:
            raise ValueError("identity evidence cannot be both active and revoked")

    @property
    def confirmed(self) -> bool:
        return self.upstream_id is not None


class MatchKind(Enum):
    CONFIRMED = "confirmed"
    POSSIBLE = "possible"


@dataclass(frozen=True, slots=True)
class MatchEvidence:
    """Classification of one pair of distinct installation keys."""

    kind: MatchKind
    first: InstallKey
    second: InstallKey
    upstream_id: str | None
    reasons: tuple[str, ...]
    mappings: tuple[UpstreamMapping, ...] = ()

    def __post_init__(self):
        if not isinstance(self.kind, MatchKind):
            raise TypeError("kind must be a MatchKind")
        if not isinstance(self.first, InstallKey) or not isinstance(self.second, InstallKey):
            raise TypeError("match evidence requires two installation keys")
        if self.first == self.second:
            raise ValueError("a match requires two distinct installation keys")
        if self.kind is MatchKind.CONFIRMED:
            if self.upstream_id is None:
                raise ValueError("a confirmed match requires an upstream identity")
            _require_text(upstream_id=self.upstream_id)
        elif self.upstream_id is not None:
            raise ValueError("a possible match cannot claim a confirmed upstream identity")
        if not isinstance(self.reasons, tuple) or not self.reasons or not all(
                isinstance(reason, str) and reason.strip() for reason in self.reasons):
            raise ValueError("match evidence needs nonblank reasons")
        if not isinstance(self.mappings, tuple) or not all(
                isinstance(mapping, UpstreamMapping) for mapping in self.mappings):
            raise TypeError("mappings must be a tuple of UpstreamMapping")


class MappingIndex:
    """Immutable lookup of vetted provider mappings for one review snapshot."""

    def __init__(self, mappings: Iterable[UpstreamMapping] = ()):
        index: dict[tuple[str, str], UpstreamMapping] = {}
        ordered: list[UpstreamMapping] = []
        for mapping in mappings:
            if not isinstance(mapping, UpstreamMapping):
                raise TypeError("mappings must contain UpstreamMapping values")
            key = mapping.provider, mapping.native_id
            if key in index:
                raise ValueError("Conflicting upstream mapping for one provider and native ID")
            index[key] = mapping
            ordered.append(mapping)
        self._index = MappingProxyType(index)
        self._mappings = tuple(ordered)

    @property
    def mappings(self) -> tuple[UpstreamMapping, ...]:
        return self._mappings

    def lookup(self, provider: str, native_id: str) -> UpstreamMapping | None:
        _require_text(provider=provider, native_id=native_id)
        return self._index.get((provider, native_id))

    def identity(self, item: Installation) -> IdentityEvidence:
        """Resolve direct upstream identity first, else review the native mapping."""
        if not isinstance(item, Installation):
            raise TypeError("expected an Installation")
        if isinstance(item.app_key, str) and item.app_key.strip():
            return IdentityEvidence(upstream_id=item.app_key)
        provider = item.key.partition.provider
        mapping = self._index.get((provider, item.key.native_instance))
        if mapping is None:
            return IdentityEvidence()
        if mapping.revocation is not None:
            return IdentityEvidence(revoked_mapping=mapping)
        return IdentityEvidence(upstream_id=mapping.upstream_id, mapping=mapping)

    def compare(self, first: Installation, second: Installation) -> MatchEvidence | None:
        """Classify two active copies, or return None when no link is evidenced."""
        if not isinstance(first, Installation) or not isinstance(second, Installation):
            raise TypeError("compare requires two Installation records")
        if first.key == second.key or not (_matchable(first) and _matchable(second)):
            return None
        left = self.identity(first)
        right = self.identity(second)
        mappings = tuple(mapping for mapping in (
            left.mapping or left.revoked_mapping,
            right.mapping or right.revoked_mapping,
        ) if mapping is not None)
        if left.upstream_id is not None and left.upstream_id == right.upstream_id:
            reason = ("matching reviewed upstream mapping" if left.mapping or right.mapping
                      else "matching stable upstream identity")
            return MatchEvidence(MatchKind.CONFIRMED, first.key, second.key,
                                 left.upstream_id, (reason,), mappings)
        if _normalized_name(first.name) != _normalized_name(second.name):
            return None
        reasons = ["same display name"]
        if left.revoked_mapping is not None or right.revoked_mapping is not None:
            reasons.append("revoked upstream mapping cannot confirm the copies")
        if (left.upstream_id is not None and right.upstream_id is not None
                and left.upstream_id != right.upstream_id):
            reasons.append("different stable upstream identities")
        elif left.upstream_id is None or right.upstream_id is None:
            reasons.append("no confirmed upstream identity")
        return MatchEvidence(MatchKind.POSSIBLE, first.key, second.key, None,
                             tuple(reasons), mappings)


def _matchable(item: Installation) -> bool:
    """Only verified present copies participate; residual and candidates do not."""
    return item.verified and item.is_installed
