"""Bounded, read-only filesystem measurement of one approved root.

Traversal is descriptor-based, never follows links and never crosses a device
boundary. Allocated bytes are taken from ``st_blocks`` and hard links are
counted once by device and inode within the measurement. A denied, skipped or
incomplete subtree leaves the result explicitly incomplete rather than
presenting the known bytes as a complete total.
"""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
import os
import stat
from time import monotonic

from appdesk.domain.accounting import (
    MeasurementMethod,
    MeasurementQuality,
    ResourceCategory,
    ResourceEvidence,
)
from appdesk.domain.evidence import Coverage
from appdesk.domain.identity import InstallKey


DEFAULT_MAX_ENTRIES = 100_000
DEFAULT_MAX_DEPTH = 64

_OPEN_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _require_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")
    return value


def _require_bool_callable(value: object, name: str) -> Callable[[], bool]:
    if not callable(value):
        raise TypeError(f"{name} must be callable")
    return value


def _require_bound(value: object, name: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _root_path(root: object) -> str:
    raw = os.fspath(root)
    if not isinstance(raw, str):
        raise TypeError("root must be a text path")
    if not raw.strip() or "\0" in raw:
        raise ValueError("root must be a nonblank path without NUL bytes")
    if not os.path.isabs(raw):
        raise ValueError("root must be an absolute path")
    return os.path.normpath(raw)


def _require_category(category: object) -> ResourceCategory:
    if not isinstance(category, ResourceCategory):
        raise TypeError("category must be a ResourceCategory")
    return category


def _require_owners(owners: object) -> frozenset[InstallKey] | None:
    if owners is not None:
        if not isinstance(owners, frozenset) or not all(
                isinstance(key, InstallKey) for key in owners):
            raise TypeError("owners must be a frozenset of InstallKey or None")
    return owners


def _excluded_paths(exclude: object) -> frozenset[str]:
    if isinstance(exclude, (str, bytes)):
        raise TypeError("exclude must be an iterable of relative paths")
    try:
        values = tuple(exclude)
    except TypeError as error:
        raise TypeError("exclude must be an iterable of relative paths") from error
    paths = set()
    for value in values:
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise ValueError("excluded paths must be nonblank text paths")
        if os.path.isabs(value):
            raise ValueError("excluded paths must be relative")
        normalized = os.path.normpath(value)
        if (normalized in (".", "..") or normalized.startswith(".." + os.sep)
                or os.path.isabs(normalized)):
            raise ValueError("excluded paths must stay inside the root")
        paths.add(normalized)
    return frozenset(paths)


@dataclass(frozen=True, slots=True)
class RootMeasurement:
    """One approved root's storage evidence and traversal coverage."""

    evidence: ResourceEvidence
    coverage: Coverage
    reason: str | None = None
    diagnostics: tuple[str, ...] = ()
    files: int = 0
    directories: int = 0
    hard_links: int = 0
    skipped_mounts: int = 0
    elapsed_seconds: float = 0.0
    missing: bool = False

    def __post_init__(self):
        if not isinstance(self.evidence, ResourceEvidence):
            raise TypeError("evidence must be ResourceEvidence")
        if not isinstance(self.coverage, Coverage):
            raise TypeError("coverage must be Coverage")
        if self.coverage is Coverage.COMPLETE:
            if self.reason is not None:
                raise ValueError("a complete measurement cannot have a reason")
        elif not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("an incomplete or inaccessible measurement needs a reason")
        if not isinstance(self.diagnostics, tuple) or not all(
                isinstance(item, str) and item.strip() for item in self.diagnostics):
            raise ValueError("diagnostics must be a tuple of nonblank strings")
        for name in ("files", "directories", "hard_links", "skipped_mounts"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        if (isinstance(self.elapsed_seconds, bool)
                or not isinstance(self.elapsed_seconds, (int, float))
                or not isfinite(self.elapsed_seconds) or self.elapsed_seconds < 0):
            raise ValueError("elapsed_seconds must be a nonnegative finite number")
        if not isinstance(self.missing, bool):
            raise TypeError("missing must be a boolean")

    @property
    def complete(self) -> bool:
        return self.coverage is Coverage.COMPLETE

    @property
    def allocated_bytes(self) -> int | None:
        return self.evidence.allocated_bytes


def _mount_id(fd: int) -> int | None:
    """Read a directory descriptor's Linux mount ID when procfs is available."""
    try:
        with open(f"/proc/self/fdinfo/{fd}", encoding="ascii", errors="replace") as stream:
            for line in stream:
                if line.startswith("mnt_id:"):
                    return int(line.split(":", 1)[1].strip())
    except (OSError, ValueError):
        return None
    return None


def _evidence(path: str, scan_id: str, category: ResourceCategory,
              owners: frozenset[InstallKey] | None, allocated_bytes: int | None,
              quality: MeasurementQuality) -> ResourceEvidence:
    # A normalized path is a stable logical root ID within one scan. A file
    # tree replaced in place produces a new scan rather than merging old bytes.
    return ResourceEvidence(
        scan_id,
        f"filesystem:{path}",
        category,
        owners,
        allocated_bytes,
        MeasurementMethod.FILESYSTEM,
        quality,
    )


def measure_root(
        root: str | os.PathLike[str],
        *,
        scan_id: str,
        category: ResourceCategory,
        owners: frozenset[InstallKey] | None,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        max_depth: int = DEFAULT_MAX_DEPTH,
        deadline: float | None = None,
        cancelled: Callable[[], bool] = lambda: False,
        exclude: tuple[str, ...] = (),
) -> RootMeasurement:
    """Measure one approved root on a worker without following links or mounts.

    ``deadline`` is an absolute ``time.monotonic()`` value. Traversal stops and
    returns partial evidence when cancelled, past the deadline, out of entry
    or depth budget, denied a subtree, or when a mount or changed directory is
    encountered. Root-level failures return inaccessible coverage instead.
    """
    path = _root_path(root)
    _require_text(scan_id, "scan_id")
    _require_category(category)
    _require_owners(owners)
    excluded = _excluded_paths(exclude)
    _require_bound(max_entries, "max_entries", minimum=1)
    _require_bound(max_depth, "max_depth", minimum=0)
    if deadline is not None:
        if (isinstance(deadline, bool) or not isinstance(deadline, (int, float))
                or not isfinite(deadline)):
            raise ValueError("deadline must be a finite monotonic timestamp")
    cancelled = _require_bool_callable(cancelled, "cancelled")
    started = monotonic()

    def stop_reason() -> str | None:
        if cancelled():
            return "Measurement cancelled."
        if deadline is not None and monotonic() >= deadline:
            return "Measurement deadline exceeded."
        return None

    def unavailable(coverage: Coverage, reason: str) -> RootMeasurement:
        return RootMeasurement(
            _evidence(path, scan_id, category, owners, None,
                      MeasurementQuality.UNKNOWN),
            coverage,
            reason,
            elapsed_seconds=max(0.0, monotonic() - started),
        )

    early = stop_reason()
    if early is not None:
        return unavailable(Coverage.INCOMPLETE, early)

    try:
        root_fd = os.open(path, _OPEN_DIRECTORY)
    except OSError:
        return unavailable(Coverage.INACCESSIBLE, "Root directory is inaccessible.")
    try:
        root_info = os.fstat(root_fd)
        if not stat.S_ISDIR(root_info.st_mode):
            os.close(root_fd)
            return unavailable(Coverage.INACCESSIBLE, "Root is not a directory.")
        try:
            first = os.scandir(root_fd)
        except OSError:
            os.close(root_fd)
            return unavailable(Coverage.INACCESSIBLE, "Root directory is inaccessible.")
    except BaseException:
        os.close(root_fd)
        raise

    root_device = root_info.st_dev
    root_mount = _mount_id(root_fd)
    seen_files: set[tuple[int, int]] = set()
    seen_directories = {(root_info.st_dev, root_info.st_ino)}
    # Each frame owns an open directory descriptor and its scandir iterator.
    stack: list[tuple[int, int, str, os.ScandirIterator]] = [(root_fd, 0, "", first)]
    allocated_bytes = 0
    files = 0
    directories = 1
    hard_links = 0
    skipped_mounts = 0
    entries = 0
    diagnostics: list[str] = []
    partial_reason: str | None = None

    def note(reason: str, diagnostic: str) -> None:
        nonlocal partial_reason
        if partial_reason is None:
            partial_reason = reason
        diagnostics.append(diagnostic)

    def close_stack() -> None:
        while stack:
            fd, _, _, iterator = stack.pop()
            try:
                iterator.close()
            finally:
                os.close(fd)

    try:
        while stack:
            stopped = stop_reason()
            if stopped is not None:
                note(stopped, stopped)
                break
            fd, depth, relative, iterator = stack[-1]
            try:
                entry = next(iterator)
            except StopIteration:
                stack.pop()
                try:
                    iterator.close()
                finally:
                    os.close(fd)
                continue
            except OSError:
                stack.pop()
                try:
                    iterator.close()
                finally:
                    os.close(fd)
                note("Some entries could not be inspected.",
                     "A directory listing was interrupted.")
                continue
            name = entry.name
            entry_path = f"{relative}/{name}" if relative else name
            if entry_path in excluded:
                continue
            if entries >= max_entries:
                note("Measurement limit reached.",
                     "The entry limit stopped traversal.")
                break
            entries += 1
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError:
                note("Some entries could not be inspected.",
                     "An entry could not be inspected.")
                continue
            if info.st_dev != root_device:
                skipped_mounts += 1
                note("An unexpected mount was skipped.",
                     "Skipped an unexpected mount.")
                continue
            if stat.S_ISDIR(info.st_mode):
                if depth >= max_depth:
                    note("Measurement limit reached.",
                         "The depth limit stopped traversal.")
                    continue
                try:
                    child_fd = os.open(name, _OPEN_DIRECTORY, dir_fd=fd)
                except OSError:
                    note("Some entries could not be inspected.",
                         "An inaccessible directory was skipped.")
                    continue
                try:
                    child_info = os.fstat(child_fd)
                    if ((child_info.st_dev, child_info.st_ino)
                            != (info.st_dev, info.st_ino)):
                        os.close(child_fd)
                        note("Some entries could not be inspected.",
                             "A directory changed during measurement.")
                        continue
                    child_mount = _mount_id(child_fd)
                    if (root_mount is not None and child_mount is not None
                            and child_mount != root_mount):
                        os.close(child_fd)
                        skipped_mounts += 1
                        note("An unexpected mount was skipped.",
                             "Skipped an unexpected mount.")
                        continue
                    identity = (child_info.st_dev, child_info.st_ino)
                    if identity in seen_directories:
                        os.close(child_fd)
                        note("A repeated directory was skipped.",
                             "Skipped a repeated directory.")
                        continue
                    try:
                        child_iterator = os.scandir(child_fd)
                    except OSError:
                        os.close(child_fd)
                        note("Some entries could not be inspected.",
                             "An inaccessible directory was skipped.")
                        continue
                except BaseException:
                    os.close(child_fd)
                    raise
                seen_directories.add(identity)
                directories += 1
                stack.append((child_fd, depth + 1, entry_path, child_iterator))
                continue
            identity = (info.st_dev, info.st_ino)
            if identity in seen_files:
                hard_links += 1
                continue
            seen_files.add(identity)
            files += 1
            allocated_bytes += max(0, info.st_blocks) * 512

        if partial_reason is None:
            stopped = stop_reason()
            if stopped is not None:
                note(stopped, stopped)
    finally:
        close_stack()

    elapsed = max(0.0, monotonic() - started)
    unique_diagnostics = tuple(dict.fromkeys(diagnostics))
    if partial_reason is None:
        return RootMeasurement(
            _evidence(path, scan_id, category, owners, allocated_bytes,
                      MeasurementQuality.VERIFIED),
            Coverage.COMPLETE,
            diagnostics=unique_diagnostics,
            files=files,
            directories=directories,
            hard_links=hard_links,
            skipped_mounts=skipped_mounts,
            elapsed_seconds=elapsed,
        )
    return RootMeasurement(
        _evidence(path, scan_id, category, owners, allocated_bytes,
                  MeasurementQuality.ESTIMATED),
        Coverage.INCOMPLETE,
        partial_reason,
        unique_diagnostics,
        files,
        directories,
        hard_links,
        skipped_mounts,
        elapsed,
    )


@dataclass(frozen=True, slots=True)
class RootTarget:
    """One normalized root request from a data locator or profile map."""

    path: str
    category: ResourceCategory
    owners: frozenset[InstallKey] | None

    def __post_init__(self):
        object.__setattr__(self, "path", _root_path(self.path))
        _require_category(self.category)
        _require_owners(self.owners)


def _root_target(root: object) -> RootTarget:
    if isinstance(root, RootTarget):
        return root
    try:
        path, category, owners = root.path, root.category, root.owners
    except AttributeError as error:
        raise TypeError("roots must provide path, category and owners") from error
    return RootTarget(path, category, owners)


def measure_roots(
        roots: object,
        *,
        scan_id: str,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        max_depth: int = DEFAULT_MAX_DEPTH,
        deadline: float | None = None,
        cancelled: Callable[[], bool] = lambda: False,
) -> tuple[RootMeasurement, ...]:
    """Measure mapped roots once, excluding root categories nested in data.

    Mapped roots may come from ``FlatpakDataRoot`` or be explicit
    ``RootTarget`` values. A cache or configuration root nested inside a data
    root is excluded from that data traversal so its bytes are counted only in
    its own category. An absent optional root is reported as a complete
    verified zero-byte measurement; permission or link failures remain
    inaccessible.
    """
    _require_text(scan_id, "scan_id")
    _require_bound(max_entries, "max_entries", minimum=1)
    _require_bound(max_depth, "max_depth", minimum=0)
    if deadline is not None:
        if (isinstance(deadline, bool) or not isinstance(deadline, (int, float))
                or not isfinite(deadline)):
            raise ValueError("deadline must be a finite monotonic timestamp")
    cancelled = _require_bool_callable(cancelled, "cancelled")
    if isinstance(roots, (str, bytes)):
        raise TypeError("roots must be an iterable of measured root targets")
    try:
        targets = tuple(_root_target(root) for root in roots)
    except TypeError:
        raise
    results = []
    for index, target in enumerate(targets):
        exclusions = set()
        if target.category is ResourceCategory.DATA:
            for other_index, other in enumerate(targets):
                if other_index == index or other.path == target.path:
                    continue
                if other.category not in (ResourceCategory.CACHE,
                                          ResourceCategory.CONFIGURATION):
                    continue
                try:
                    common = os.path.commonpath((target.path, other.path))
                except ValueError:
                    continue
                if common != target.path:
                    continue
                relative = os.path.relpath(other.path, target.path)
                if relative not in (".", "..") and not relative.startswith(".." + os.sep):
                    exclusions.add(relative)
        missing = False
        try:
            os.lstat(target.path)
        except FileNotFoundError:
            missing = True
        except OSError:
            pass
        if missing:
            results.append(RootMeasurement(
                _evidence(target.path, scan_id, target.category, target.owners,
                          0, MeasurementQuality.VERIFIED),
                Coverage.COMPLETE,
                missing=True,
            ))
            continue
        results.append(measure_root(
            target.path,
            scan_id=scan_id,
            category=target.category,
            owners=target.owners,
            max_entries=max_entries,
            max_depth=max_depth,
            deadline=deadline,
            cancelled=cancelled,
            exclude=tuple(sorted(exclusions)),
        ))
    return tuple(results)
