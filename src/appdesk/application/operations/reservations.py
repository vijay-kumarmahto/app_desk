"""One change gate shared by all windows of the session owner."""

from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import Callable


class Decision(Enum):
    ACQUIRED = "acquired"
    DUPLICATE = "duplicate"
    BUSY = "busy"
    READ_ONLY = "read_only"


@dataclass(frozen=True, slots=True)
class Reservation:
    decision: Decision
    operation_id: str | None

    @property
    def acquired(self) -> bool:
        return self.decision is Decision.ACQUIRED

    def __bool__(self):
        return self.acquired


class ChangeGate:
    """Only ACQUIRED permits work. Duplicate IDs identify the existing Activity entry."""

    def __init__(self, owns_session: Callable[[], bool]):
        self._owns_session = owns_session
        self._lock = Lock()
        self._active: str | None = None
        self._seen: set[str] = set()

    def try_acquire(self, operation_id: str) -> Reservation:
        if type(operation_id) is not str or not operation_id.strip():
            raise ValueError("A nonblank operation ID is required")
        # Only bookkeeping is serialized. No provider call runs under this lock.
        with self._lock:
            if not self._owns_session():
                return Reservation(Decision.READ_ONLY, None)
            if operation_id in self._seen:
                return Reservation(Decision.DUPLICATE, operation_id)
            if self._active is not None:
                return Reservation(Decision.BUSY, self._active)
            self._active = operation_id
            self._seen.add(operation_id)
            return Reservation(Decision.ACQUIRED, operation_id)

    def holds(self, operation_id: str) -> bool:
        """Recheck session ownership after authorization or storage waits."""
        with self._lock:
            return self._active is not None and self._active == operation_id and self._owns_session()

    def release(self, operation_id: str) -> None:
        with self._lock:
            if (not self._owns_session() or type(operation_id) is not str
                    or self._active != operation_id):
                raise ValueError("Only the active operation can release the gate")
            self._active = None
