"""Coverage of a provider read within one partition and predicate."""

from dataclasses import dataclass
from enum import Enum

from .identity import Partition


class Coverage(Enum):
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    INACCESSIBLE = "inaccessible"


def validate_generation(generation: int) -> None:
    if type(generation) is not int or generation < 0:
        raise ValueError("generation must be a nonnegative integer")


@dataclass(frozen=True, slots=True)
class ReadPage[T]:
    """Only explicit complete coverage closes the requested scope successfully."""

    partition: Partition
    generation: int
    predicate: str
    coverage: Coverage
    records: tuple[T, ...] = ()
    next_cursor: str | None = None
    snapshot_token: str | None = None
    reason: str | None = None
    diagnostics: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        return self.coverage is Coverage.COMPLETE

    def __post_init__(self):
        validate_generation(self.generation)
        if not isinstance(self.partition, Partition) or not isinstance(self.coverage, Coverage):
            raise TypeError("expected a Partition and Coverage")
        if not isinstance(self.predicate, str) or not self.predicate.strip():
            raise ValueError("specify the requested predicate")
        if not isinstance(self.records, tuple) or not isinstance(self.diagnostics, tuple):
            raise TypeError("records and diagnostics must be tuples")
        if self.next_cursor is not None:
            if self.coverage is not Coverage.INCOMPLETE or not self.next_cursor:
                raise ValueError("only incomplete reads can supply a continuation cursor")
        elif not self.complete and (not isinstance(self.reason, str) or not self.reason.strip()):
            raise ValueError("a stopped read without complete coverage needs a reason")
        if self.coverage is Coverage.INACCESSIBLE and self.records:
            raise ValueError("an inaccessible partition cannot supply records")
        if self.complete and self.reason is not None:
            raise ValueError("use diagnostics for warnings on a complete read")
