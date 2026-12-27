"""Current local Snap instances from the bounded snapd inventory endpoint."""

from collections import defaultdict
from dataclasses import dataclass
import re

from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey, Partition
from appdesk.domain.software import Installation, InstallationState, Metadata, optional_bytes
from .client import SnapdClient, SnapdResponseError


SNAP_HOST = Partition("host", "snapd", "snap-host", "system")


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapInstallation(Installation):
    """Live channel and activation facts are independent of the installation key."""

    channel: str | None
    revision_channel: str | None
    active: bool


def _text(row, field):
    value = row.get(field)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not value.isprintable() or not value.strip():
        raise ValueError("Invalid Snap metadata")
    return value


def _record(row, scope):
    # snapd returns the whole instance name, including any parallel suffix.
    name = _text(row, "name")
    if not name or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:_[a-z0-9]+)?", name):
        raise ValueError("Invalid Snap instance")
    revision = row.get("revision")
    if type(revision) is int:
        revision = str(revision)
    if not isinstance(revision, str) or not re.fullmatch(r"x?[1-9][0-9]*", revision):
        raise ValueError("Invalid Snap revision")
    status = row.get("status")
    if status not in ("active", "installed"):
        raise ValueError("Unknown installed Snap status")
    channel = _text(row, "channel")
    kind = _text(row, "type")
    size = row.get("installed-size")
    publisher = row.get("publisher")

    def optional(field, source=row):
        value = source.get(field) if isinstance(source, dict) else None
        return value if isinstance(value, str) and value.isprintable() else None

    return SnapInstallation(
        metadata=Metadata(description=optional("summary"), license=optional("license"),
                          website=optional("website"), publisher=optional("display-name", publisher)
                          or optional("username", publisher)),
        installed_bytes=optional_bytes(size),
        key=InstallKey(scope.partition, name, _text(row, "architecture") or "unknown"),
        name=name, version=_text(row, "version"), revision=revision, origin=None,
        input_format="snap", software_type="Application" if kind == "app" else kind or "Snap",
        scope="system", verified=True, generation=scope.generation,
        state=InstallationState.BROKEN if _text(row, "broken") else InstallationState.INSTALLED,
        channel=_text(row, "tracking-channel") or channel, revision_channel=channel,
        active=status == "active",
    )


class SnapReader:
    def __init__(self, client: SnapdClient | None = None):
        self.client = client if client is not None else SnapdClient()

    def inventory(self, scope: InventoryScope, cursor: str | None) -> ReadPage[Installation]:
        args = scope.partition, scope.generation, scope.predicate

        def failed(reason, coverage=Coverage.INCOMPLETE):
            return ReadPage(*args, coverage, reason=reason)

        if scope.partition != SNAP_HOST:
            return failed("Snap host partition mismatch.", Coverage.INACCESSIBLE)
        if cursor is not None or scope.predicate != "all":
            return failed("Expected a full local Snap inventory.")
        if scope.cancelled():
            return failed("Snap scan cancelled.")
        try:
            rows = self.client.list_snaps()
        except PermissionError:
            return failed("Access to snapd denied.", Coverage.INACCESSIBLE)
        except (FileNotFoundError, ConnectionRefusedError):
            return failed("Local snapd unavailable.", Coverage.INACCESSIBLE)
        except TimeoutError:
            return failed("Snap scan timed out. Retry the scan.")
        except (OSError, SnapdResponseError):
            return failed("Could not read the snapd inventory. Retry the scan.")

        instances = defaultdict(set)
        invalid = 0
        for row in rows:
            if scope.cancelled():
                return failed("Snap scan cancelled.")
            try:
                item = _record(row, scope)
            except ValueError:
                invalid += 1
                continue
            instances[item.key.native_instance].add(item)

        records = []
        for revisions in instances.values():
            # The default endpoint includes disabled current snaps. If history is
            # present, only a unique active revision can disambiguate the group.
            candidates = [r for r in revisions if r.active] or revisions
            if len(candidates) != 1:
                invalid += 1
                continue
            records.append(next(iter(candidates)))
        if scope.cancelled():
            return failed("Snap scan cancelled.")
        if invalid:
            return ReadPage(*args, Coverage.INCOMPLETE, tuple(records),
                            reason=f"Invalid or ambiguous Snap entries: {invalid}.")
        return ReadPage(*args, Coverage.COMPLETE, tuple(records))
