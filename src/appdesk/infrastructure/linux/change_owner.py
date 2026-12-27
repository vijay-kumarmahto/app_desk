"""Nonblocking per-user ownership for the lifetime of an AppDesk session."""

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat


def _claim() -> tuple[int, Path]:
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    if not runtime.is_absolute():
        raise PermissionError("No session runtime directory")
    directory = os.open(runtime, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("Unsafe runtime directory")
        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open("appdesk-changes.lock", flags, 0o600, dir_fd=directory)
    finally:
        os.close(directory)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise PermissionError("Unsafe session lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd, runtime / "appdesk-changes.lock"
    except BaseException:
        os.close(fd)
        raise


@contextmanager
def change_owner():
    """Claim once. A failed claimant stays read-only even if the owner exits."""
    pid = os.getpid()
    try:
        fd, path = _claim()
    except OSError:
        fd = None

    def owns_session() -> bool:
        nonlocal valid
        if not valid or fd is None or os.getpid() != pid:
            return False
        try:
            info = os.fstat(fd)
            valid = (info.st_nlink == 1 and not info.st_mode & 0o077
                     and os.path.samestat(info, path.lstat()))
        except OSError:
            valid = False
        return valid

    valid = fd is not None
    try:
        yield owns_session
    finally:
        if fd is not None:
            # Never unlink a lock file: another opener may already hold its inode.
            owned, fd = fd, None
            os.close(owned)
