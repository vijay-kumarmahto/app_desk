"""Probe the local inventory API without relying on the snap executable."""

from dataclasses import dataclass
from enum import Enum

from .client import SnapdClient, SnapdResponseError


class SnapdStatus(Enum):
    AVAILABLE = "available"
    ABSENT = "absent"
    TIMEOUT = "timeout"
    DENIED = "denied"
    INVALID_RESPONSE = "invalid-response"
    TRANSPORT_ERROR = "transport-error"


@dataclass(frozen=True, slots=True)
class SnapdProbe:
    status: SnapdStatus
    reason: str | None = None
    count: int | None = None

    @property
    def available(self) -> bool:
        return self.status is SnapdStatus.AVAILABLE


def probe_snapd(client: SnapdClient | None = None) -> SnapdProbe:
    try:
        rows = (client or SnapdClient()).list_snaps()
    except (FileNotFoundError, ConnectionRefusedError):
        return SnapdProbe(SnapdStatus.ABSENT, "Local snapd socket unavailable.")
    except TimeoutError:
        return SnapdProbe(SnapdStatus.TIMEOUT, "Local snapd request timed out.")
    except PermissionError:
        return SnapdProbe(SnapdStatus.DENIED, "Access to local snapd denied.")
    except SnapdResponseError as exc:
        return SnapdProbe(SnapdStatus.INVALID_RESPONSE, str(exc))
    except OSError:
        return SnapdProbe(SnapdStatus.TRANSPORT_ERROR, "Local snapd connection failed.")
    return SnapdProbe(SnapdStatus.AVAILABLE, count=len(rows))
