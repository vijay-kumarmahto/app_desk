"""Independent disposable inventory cache and durable operation state."""

from contextlib import ExitStack, closing
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
from uuid import uuid4
from threading import Lock
from tempfile import TemporaryDirectory, mkdtemp


_MIGRATIONS = Path(__file__).parent / "migrations" / "cache"
_SCRIPTS = ("001_initial.sql", "002_inventory_indexes.sql", "003_inventory_publication.sql")
_SIDECARS = ("-journal", "-wal", "-shm")


def cache_path() -> Path:
    root = Path(os.environ.get("XDG_CACHE_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".cache"
    return root / "appdesk" / "cache.db"


def _check_files(path: Path):
    for suffix in ("", *_SIDECARS):
        file = path.with_name(path.name + suffix)
        try:
            info = file.lstat()
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise PermissionError(f"Unsafe database file: {file}")


def _backup(path: Path, version: int):
    # A separate reader sees the last commit while the migration holds a reserved lock.
    with TemporaryDirectory(dir=path.parent) as directory:
        copy = Path(directory) / "backup.db"
        with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(copy)) as target:
            source.backup(target)
        copy.chmod(0o600)
        copy.replace(path.with_suffix(f".v{version}.bak"))


# First schema version requiring each table and its persisted columns.
_REQUIRED = {
    "installation": (1, """install_key partition app_key name normalized_name normalized_native_id
                         software_type scope input_format origin version revision state incarnation
                         verified generation observed_at_utc stale"""),
    "inventory_scan": (3, "partition generation pending published"),
    "retired_installation": (3, "install_key incarnation"),
}


def _check_schema(db, version):
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    for table, (introduced, columns) in _REQUIRED.items():
        if version < introduced:
            continue
        if table not in tables:
            raise _CorruptCache
        actual = {row[1] for row in db.execute("SELECT * FROM pragma_table_info(?)", (table,))}
        if not actual.issuperset(columns.split()):
            raise _CorruptCache


def _open(path: Path) -> sqlite3.Connection:
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(path, timeout=1, autocommit=True)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if not 0 <= version <= len(_SCRIPTS):
            raise ValueError(f"Unsupported cache schema version {version}")
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise _CorruptCache
        _check_schema(db, version)
        if 0 < version < len(_SCRIPTS):
            _backup(path, version)
        for index in range(version, len(_SCRIPTS)):
            sql = (_MIGRATIONS / _SCRIPTS[index]).read_text(encoding="utf-8")
            db.executescript(sql)
            db.execute(f"PRAGMA user_version = {index + 1}")
        db.execute("COMMIT")
        db.autocommit = sqlite3.LEGACY_TRANSACTION_CONTROL
        return db
    except BaseException:
        db.close()
        raise


class _CorruptCache(Exception):
    pass


_open_lock = Lock()


def open_cache() -> sqlite3.Connection:
    # Serialize local opens so concurrent providers do not contend on LOCK_NB.
    with _open_lock:
        return _open_cache()


def _open_cache() -> sqlite3.Connection:
    """Return a caller-owned connection. Only confirmed corruption triggers recovery."""
    path = cache_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("Cache directory must be private and owned by this user")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _check_files(path)
        try:
            return _open(path)
        except (_CorruptCache, sqlite3.DatabaseError) as error:
            if isinstance(error, sqlite3.DatabaseError):
                code = getattr(error, "sqlite_errorcode", 0) & 0xff
                if code not in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT):
                    raise
        quarantine = Path(mkdtemp(prefix="corrupt-", dir=path.parent))
        for suffix in (*_SIDECARS, ""):
            file = path.with_name(path.name + suffix)
            if file.exists():
                file.rename(quarantine / file.name)
        return _open(path)
    finally:
        os.close(fd)


_STATE_MIGRATIONS = _MIGRATIONS.parent / "state"
_STATE_SCRIPTS = ("001_initial.sql", "002_journal.sql")


class StateUnavailable(RuntimeError):
    """Pause changes and retain read-only browsing until state is reconciled."""


def state_path() -> Path:
    root = Path(os.environ.get("XDG_STATE_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".local" / "state"
    return root / "appdesk" / "state.db"


def _state_marker() -> Path:
    root = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".config"
    return root / "appdesk" / "state-id"


def has_state_evidence() -> bool:
    """Distinguish no journal yet from an incomplete or inaccessible store."""
    for path in (state_path(), _state_marker()):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        return True
    return False


def _filesystem(fd: int) -> str:
    """Use Linux mount IDs so bind mounts and escaped paths are unambiguous."""
    fields = Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
    mount = next((line.split()[1] for line in fields if line.startswith("mnt_id:")), None)
    with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as mounts:
        for line in mounts:
            if line.partition(" ")[0] == mount:
                return line.split(" - ", 1)[1].split()[0]
    raise StateUnavailable("Cannot establish the state filesystem type.")


def _directory(path: Path, *, private: bool, initialize: bool) -> int:
    if initialize:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & (0o077 if private else 0o022):
            raise StateUnavailable(f"Unsafe directory ownership or access: {path}")
        if _filesystem(fd) not in {"ext4", "xfs", "btrfs"}:
            raise StateUnavailable(f"Trusted local storage required: {path}")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _connect_state(path: Path, store_id: str, *, initialize: bool, read_only: bool) -> sqlite3.Connection:
    # mode=rw prevents SQLite from silently creating a replacement during reopen.
    mode = "ro" if read_only else "rw"
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=1, autocommit=True)
    try:
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA synchronous = FULL")
        if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise StateUnavailable("Unsupported state journal mode.")
        db.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if read_only and version != len(_STATE_SCRIPTS):
            raise StateUnavailable("State requires a compatible schema.")
        if version < 0 or version > len(_STATE_SCRIPTS) or (version == 0) != initialize:
            raise StateUnavailable(f"Unsupported state schema version {version}.")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise StateUnavailable("State integrity check failed.")
        if not initialize:
            rows = db.execute("SELECT singleton, store_id FROM state_identity").fetchall()
            if rows != [(1, store_id)]:
                raise StateUnavailable("State identity changed. Reconciliation required.")
            if version < len(_STATE_SCRIPTS):
                _backup(path, version)
        for index in range(version, len(_STATE_SCRIPTS)):
            script = _STATE_MIGRATIONS / _STATE_SCRIPTS[index]
            db.executescript(script.read_text(encoding="utf-8"))
            db.execute(f"PRAGMA user_version = {index + 1}")
        if len(_STATE_SCRIPTS) >= 2:
            db.execute("SELECT operation_id, step_no, phase, generation FROM step LIMIT 0")
            db.execute("SELECT operation_id, step_no, target_id FROM target LIMIT 0")
            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise StateUnavailable("Invalid journal references.")
            if db.execute("""
                SELECT 1 FROM step LEFT JOIN target USING (operation_id, step_no)
                WHERE target_id IS NULL LIMIT 1
            """).fetchone():
                raise StateUnavailable("Incomplete journal manifest.")
        if initialize:
            db.execute("INSERT INTO state_identity VALUES (1, ?)", (store_id,))
        db.execute("COMMIT")
        db.autocommit = sqlite3.LEGACY_TRANSACTION_CONTROL
        return db
    except BaseException:
        db.close()
        raise


def open_state(*, initialize: bool = False, read_only: bool = False) -> sqlite3.Connection:
    """Return caller-owned state. Only explicitly confirmed first use may initialize.

    Never retry a failed open with initialize=True. Missing or inconsistent
    evidence (including a partially completed setup) requires reconciliation.
    """
    if type(initialize) is not bool:
        raise TypeError("initialize must be explicit")
    if type(read_only) is not bool or (initialize and read_only):
        raise ValueError("Read-only state cannot be initialized")
    path, marker = state_path(), _state_marker()
    try:
        with ExitStack() as stack:
            directory = _directory(path.parent, private=True, initialize=initialize)
            stack.callback(os.close, directory)
            config = _directory(marker.parent, private=False, initialize=initialize)
            stack.callback(os.close, config)
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _check_files(path)
            _check_files(marker)
            if initialize:
                if (any(Path(str(path) + suffix).exists() for suffix in ("", *_SIDECARS))
                        or any(path.parent.glob("state.v*.bak"))):
                    raise StateUnavailable("Existing state evidence prevents initialization.")
                store_id = uuid4().hex
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                with os.fdopen(os.open(marker, flags, 0o600), "wb") as output:
                    output.write(store_id.encode("ascii"))
                    output.flush()
                    os.fsync(output.fileno())
                os.fsync(config)
                path.touch(mode=0o600, exist_ok=False)
                os.fsync(directory)
            else:
                if marker.stat().st_size != 32 or not path.stat().st_size:
                    raise StateUnavailable("Incomplete state. Reconciliation required.")
                store_id = marker.read_text(encoding="ascii")
            # A mounted file can differ from its otherwise trusted parent.
            for file, parent in ((path, directory), (marker, config)):
                if file.stat().st_dev != os.fstat(parent).st_dev:
                    raise StateUnavailable(f"Unexpected storage location: {file}")
            return _connect_state(path, store_id, initialize=initialize, read_only=read_only)
    except (OSError, sqlite3.Error, UnicodeError) as error:
        raise StateUnavailable("State unavailable. Pause changes and verify storage.") from error
