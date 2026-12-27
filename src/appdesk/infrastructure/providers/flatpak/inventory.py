"""Read local Flatpak deployments independently for each installation."""

from gi.repository import GLib

from appdesk.application.ports.discovery import InventoryScope
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation, InstallationState, Metadata, optional_bytes
from .probe import FlatpakRoot


def _record(ref, scope: InventoryScope) -> Installation:
    native = ref.format_ref()
    if not isinstance(native, str):
        raise ValueError("Missing Flatpak ref")
    kind, name, arch, branch = native.split("/")
    if kind not in {"app", "runtime"} or not all((name, arch, branch)):
        raise ValueError("Invalid Flatpak ref")
    try:
        size = ref.get_installed_size()
    except (AttributeError, GLib.Error, OSError):
        size = None

    def optional(getter):
        try:
            value = getattr(ref, getter)()
        except (AttributeError, GLib.Error, OSError):
            return None
        return value if isinstance(value, str) else None

    # The local deployment carries origin metadata even after a remote is removed.
    return Installation(
        installed_bytes=optional_bytes(size),
        metadata=Metadata(description=optional("get_appdata_summary"),
                          license=optional("get_appdata_license")),
        key=InstallKey(scope.partition, native, arch),
        name=ref.get_appdata_name() or name,
        version=ref.get_appdata_version() or None,
        revision=ref.get_commit() or None,
        origin=ref.get_origin() or None,
        input_format="flatpak",
        software_type="Application" if kind == "app" else "Runtime",
        scope="user" if scope.partition.root_id == "user" else "system",
        state=InstallationState.INSTALLED,
        verified=True,
        generation=scope.generation,
    )


class FlatpakReader:
    def __init__(self, root: FlatpakRoot, cancellable=None):
        self.root = root
        self.cancellable = cancellable

    def inventory(self, scope: InventoryScope, cursor: str | None) -> ReadPage[Installation]:
        def cancelled():
            return scope.cancelled() or (
                self.cancellable is not None and self.cancellable.is_cancelled())

        args = scope.partition, scope.generation, scope.predicate
        if scope.partition != self.root.partition or scope.partition.provider != "flatpak":
            return ReadPage(*args, Coverage.INACCESSIBLE, reason="Flatpak installation mismatch.")
        if cursor is not None or scope.predicate != "all":
            return ReadPage(*args, Coverage.INCOMPLETE, reason="Expected a full Flatpak scan.")
        if cancelled():
            return ReadPage(*args, Coverage.INCOMPLETE, reason="Flatpak scan cancelled.")
        try:
            refs = self.root.installation.list_installed_refs(self.cancellable)
        except (GLib.Error, OSError):
            if cancelled():
                return ReadPage(*args, Coverage.INCOMPLETE, reason="Flatpak scan cancelled.")
            return ReadPage(*args, Coverage.INACCESSIBLE,
                            reason="Cannot list deployments in this Flatpak installation.")

        records = []
        invalid = 0
        for ref in refs:
            if cancelled():
                return ReadPage(*args, Coverage.INCOMPLETE, tuple(records),
                                reason="Flatpak scan cancelled.")
            try:
                records.append(_record(ref, scope))
            except (GLib.Error, ValueError, TypeError):
                invalid += 1
        if cancelled():
            return ReadPage(*args, Coverage.INCOMPLETE, tuple(records),
                            reason="Flatpak scan cancelled.")
        if invalid:
            return ReadPage(*args, Coverage.INCOMPLETE, tuple(records),
                            reason=f"Could not read {invalid} Flatpak deployment(s).")
        return ReadPage(*args, Coverage.COMPLETE, tuple(records))
