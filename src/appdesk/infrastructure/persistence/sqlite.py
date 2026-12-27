"""Open the disposable inventory cache independently of durable application state."""

from contextlib import closing
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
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
            raise PermissionError(f"Unsafe cache file: {file}")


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
