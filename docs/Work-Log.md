# AppDesk work log

Short phase handoffs recorded per the Development Plan procedure.

## Phase 01 — Scope

```text
ID: 01
Status: PASS
Revision: Development Plan revision 1 (27 December 2026)

Behavior delivered: One Ubuntu LTS amd64 development baseline recorded in README.md with exact OS, Python, PyGObject, GTK4, Libadwaita, SQLite and provider versions, including absent components. Reproduction and verification commands included. All writes are explicitly recorded as untested and disabled.

Remaining limitation: The available reference host reports systemd-detect-virt=none rather than a hypervisor VM; userspace matches Ubuntu 26.04.1 LTS amd64 and can be reproduced on any VM. GTK4/Libadwaita runtimes and GIR files are present while development headers are absent; the existing local .venv was created without --system-site-packages, so Phase 03 must define the project environment so PyGObject is importable.

Changed paths:
- README.md
- docs/Work-Log.md

Reusable interfaces: None (documentation-only phase).

Tests run:
- Captured /etc/os-release, uname -a, /usr/bin/python3 --version, PyGObject/Gtk/Adw imports, Python sqlite3.sqlite_version, dpkg-query package versions, and provider command availability on the reference host.
- Verified the documented baseline matches observed values; GTK runtime 4.22.4, Libadwaita 1.9.1, SQLite 3.46.1, Python 3.14.4; dpkg/APT/snapd present; Flatpak/RPM/Pacman/pkcon/sqlite3 CLI absent.
- Environment: Ubuntu 26.04.1 LTS amd64, kernel 7.0.0-56-generic, Wayland session, no native writes executed.
- Evidence: README.md baseline table; terminal probe output captured 2026-12-27.

Next eligible ID: 02 (support matrix by build, provider, root and action)
```

## Phase 02 — Support matrix

**02 / PASS / Development Plan revision 1 (27 December 2026)**

Completed the existing draft in [Support-Matrix.md](Support-Matrix.md) and linked it from README.md. All 101 capability rows remain untested or unsupported. SRS §3 targets and F14a acceptance remain proposals. No runtime interface or native capability was added.

On Python 3.14.4, pytest was unavailable. Both `python3 -m unittest discover -s tests -p test_support_matrix.py` and `python3 -m unittest discover -s tests` passed (one test each). Evidence in `tests/test_support_matrix.py` covers unique rows, required provider roots, proposal labels, the LLD acceptance text and rejection of simulated read-only and validated claims. No native operations ran.

Next eligible ID is 03, package and shared entry points.

## Phase 03 — Package and startup

**03 / PASS / Development Plan revision 1 (27 December 2026)**

Added pyproject.toml and src/appdesk/{__init__,__main__,bootstrap}.py.
The installed GUI script and module call `appdesk.bootstrap.main() -> int`.
README.md documents setup and .gitignore excludes build outputs. PyGObject
is required, graphify is optional and no provider bindings are needed.
The default command reports the UI as unavailable. No actions are enabled.

Python 3.14.4 with system PyGObject 3.56.2 passed the README commands.
`python -m unittest discover -s tests -p test_startup.py` passed one test.
Both launchers printed `AppDesk startup OK` and rejected unknown arguments.
tests/test_startup.py verifies the import guard with a deliberate gi import.
The full suite passed 2/2 for both editable and regular installs
(`python -m pip install --no-index --no-build-isolation .` in a second
system-site-packages environment).

Next eligible ID is 04, import boundary checks.

## Phase 04 — Import boundaries

**04 / PASS / Development Plan revision 1 (27 December 2026)**

Added tests/test_architecture.py. `violations(path, source)` reports static
imports by package-relative path and line. The package passed. Fixtures
rejected GTK in domain, direct infrastructure access from presentation
and application, cross-provider imports and bypassing bootstrap. Static
checks cannot distinguish request and result types from other symbols
in the same module or detect dynamic imports.

With Python 3.14.4, `python -m unittest discover -s tests -p
test_architecture.py` passed 3/3 and `python -m unittest discover -s tests -v`
passed 5/5. No capabilities changed.

Next eligible ID is 05, the main window shell.

## Phase 05 — Main window

**05 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/bootstrap.py starts presentation/main_window.py via `run() -> int`
after the smoke and root checks. `MainWindow(application)` centers Explore,
Installed and Updates. No providers are called. Search and advanced menu
actions are disabled. Settings explains that preferences are unavailable.
README.md documents launch and tests.

On Python 3.14.4 with gtk4-broadwayd on :17, all 6 tests passed including
tests/test_gui.py (GTK focus traversal, activation, unavailable states and
Settings). PyGObject deprecation and IBus connection warnings were nonfatal.

```bash
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory timeout 10 .venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 06, per-tab query, focus and search routing.

## Development environment consolidation

Reused .venv with system site packages for GTK and installed AppDesk in
editable mode alongside Graphify. Both smoke commands and the Phase 05
Broadway command above passed in .venv (6/6). Removed the separate
AppDesk environment. Phase 06 remains pending.

## Phase 06 — Per-tab search and focus

**06 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/presentation/main_window.py keeps TabState(query, focus_key)
per module. ModulePage.search(query) receives only visible-page queries.
Typing waits 200 ms. Enter and clear dispatch immediately. Switching cancels
pending work and restores the destination before dispatch. README.md notes
that providers are still unavailable. State lasts for the window lifetime.

tests/test_gui.py checks focus, restored queries, clearing, immediate Enter,
delayed typing and hidden-page isolation. All 7 tests passed in .venv on
GTK Broadway :17 with a nonfatal IBus warning.

```bash
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 07, theme preferences under XDG config.

## Phase 07 — Theme preferences

**07 / PASS / Development Plan revision 1 (27 December 2026)**

bootstrap.py injects infrastructure/persistence/preferences.py Preferences
(load_dark, save_dark) into MainWindow. presentation/settings.py applies
light or dark from the header and Settings without rebuilding the page.
README.md documents the XDG path. Missing or invalid files default to light.
An unsuccessful save leaves the session theme active and shows a warning.

tests/test_preferences.py and tests/test_gui.py cover invalid files, XDG,
reopening and retained search state. Python 3.14.4 on GTK Broadway :17
passed 10/10 with a nonfatal IBus warning. Two separate bootstrap.main()
processes using one temporary XDG_CONFIG_HOME also saved and restored dark.

```bash
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Foundation complete. Next eligible ID is 08, installation identity.

## Phase 08 — Installation identity

**08 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/domain/identity.py adds immutable Partition(environment,
provider, root_id, scope_owner), InstallKey(partition, native_instance,
architecture, parallel_slot) and TargetStamp(key, revision, origin,
incarnation, lifecycle_token). TargetStamp.after_reinstall() advances
the local counter after confirmed removal and reappearance. Rescans
preserve it. No provider detection or continuous identity guarantee yet.

On Python 3.14.4 in .venv, tests/test_identity.py passed 5/5 including
same-version replacement and invalid inputs. Full GTK Broadway suite
passed 15/15 with no skips.

```bash
.venv/bin/python -m unittest discover -s tests -p test_identity.py
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 09, installation states and paged results.

## Phase 09 — Installation states and paged results

**09 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/domain/software.py defines Installation and InstallationState.
Broken packages count as present. Residual configuration does not.
domain/evidence.py adds ReadPage[T](partition, generation, predicate,
coverage, ...) with explicit Coverage, records, cursor, snapshot token,
reason and diagnostics. A stopped incomplete or inaccessible read requires
a reason. No reader or provider is connected yet.

tests/test_inventory_models.py passed 5/5 on Python 3.14.4. The full
GTK Broadway suite passed 20/20 with a nonfatal IBus warning.

```bash
.venv/bin/python -m unittest discover -s tests -p test_inventory_models.py
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 10, the inventory reader contract and fixture reader.

## Phase 10 — Inventory reader contract

**10 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/application/ports/discovery.py defines InventoryScope and
InventoryReader.inventory(scope, cursor). application/inventory.py exposes
read_inventory(reader, scope, *, max_pages=1000). Cursor cycles, exhausted
budgets, changed snapshots, stale pages and conflicting records produce
incomplete coverage. Only tests/contracts/test_inventory.py uses a fixture
reader. No native provider, publication or package changes are enabled.

Python 3.14.4 passed 5/5 contract tests and 25/25 tests with GTK Broadway.

```bash
.venv/bin/python -m unittest discover -s tests/contracts -v
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 11, reader availability by visible root and operation.

## Phase 11 — Environment and reader availability

**11 / PASS / Development Plan revision 1 (27 December 2026)**

Under src/appdesk, infrastructure/environment.py probe_environment(environment,
generation, probes) checks supplied roots for the current environment and UID.
domain/capabilities.py defines immutable access facts and read operations.
application/capabilities.py CapabilityRegistry.resolve(snapshot, operation,
partition) returns Binding or Unavailable with a reason. Factories load on
demand. Build identity and passive provider probes are caller inputs.
Tests use fixtures. No native bindings or host access are enabled by default.

Python 3.14.4 passed 5/5 tests in tests/test_capabilities.py covering
isolation, retry, lazy selection and confinement. GTK Broadway passed 30/30.

```bash
.venv/bin/python -m unittest discover -s tests -p test_capabilities.py
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 12, bounded background reads and GUI-thread delivery.

## Phase 12 — Background reads

**12 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/presentation/jobs.py adds ReadJobs.submit(view, scope, read,
receive, timeout_ms=...) and detach(view). GIO tasks run up to ten reads
by default and retain one waiting refresh per view and partition. GTK
receives only current results. Deadlines report incomplete coverage.
application/inventory.py checks cancelled between pages. An uncooperative
native call holds its worker until it returns. UI binding follows in 13.

Python 3.14.4 passed 4/4 focused tests and 36/36 with GTK Broadway.
tests/test_jobs.py covers late reads, thread affinity, failures, deadlines
and coalescing. tests/test_gui.py switched tabs during a stalled fixture.
tests/contracts/test_inventory.py verified cancellation between pages.

```bash
.venv/bin/python -m unittest discover -s tests -p test_jobs.py -v
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 13, the Installed inventory table.

## Phase 13 — Installed inventory interface

**13 / PASS / Development Plan revision 1 (27 December 2026)**

Under src/appdesk, presentation/installed/page.py provides InstalledPage(service,
jobs) with a virtual Gtk.ColumnView, refresh and local search. It distinguishes
empty, inaccessible, incomplete and filtered results. application/inventory.py
InventoryService.discover(scope, cancelled) resolves the reader on a worker.
bootstrap.py and presentation/main_window.py pass no native service yet.
Storage is unknown. Only tests/test_gui.py injects fixture records into the UI.

Python 3.14.4 on GTK Broadway passed 37/37 including the Installed fixture
states, partial results, distinct architectures, search and no-provider shell.
A nonfatal IBus warning occurred.

```bash
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 14, dpkg probing and captured record parsing.

## Phase 14 — Independent dpkg probe and record parser

**14 / PASS / Development Plan revision 1 (27 December 2026)**

Under src/appdesk/infrastructure/providers/debian, probe.py checks dpkg-query
and readable status via probe_dpkg(). dpkg_inventory.py exposes QUERY_FORMAT
and parse_record(line, scope). Package and architecture identify the slot.
No live enumeration or UI wiring yet. Support matrix qualification awaits 15.

tests/test_dpkg_inventory.py passed 5/5 on Python 3.14.4. Native dpkg-query
with empty PATH reproduced tests/fixtures/debian/query.tsv from the isolated
status fixture. Tests covered multiarch, holds, broken and residual records,
absent selections, malformed data and missing prerequisites. GTK passed 42/42.

```bash
.venv/bin/python -m unittest discover -s tests -p test_dpkg_inventory.py -v
APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 15, bounded live dpkg inventory and automatic first load.

## Phase 15 — First live dpkg inventory

**15 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/bootstrap.py build_inventory() wires the host system dpkg
partition to infrastructure/providers/debian/dpkg_inventory.py. DpkgReader
runs dpkg-query with a fixed database and environment, an 8 second deadline
and 16 MiB output limit. presentation/installed/page.py starts the first
read on map. Refresh repeats the read. No package changes or cache writes.

Ubuntu 26.04.1 LTS amd64, Python 3.14.4, dpkg 1.23.7ubuntu1.1.
tests/test_dpkg_inventory.py passed 6/6 including timeout and output limits.
The full GTK suite passed 44/44. tests/test_gui.py compared the table against
/var/lib/dpkg/status with PATH empty. All 2,024 keys and states matched
(2,011 installed, 13 residual). APT is present on the VM but is not invoked.
README.md documents native tests. docs/Support-Matrix.md and
tests/test_support_matrix.py allow only this read-only inventory row.

```bash
.venv/bin/python -m unittest discover -s tests -p test_dpkg_inventory.py -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:26 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

First real inventory milestone complete. Next eligible ID is 16, XDG cache schema.

## Phase 16 — Versioned inventory cache

**16 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/infrastructure/persistence/sqlite.py open_cache() returns a
caller-owned SQLite connection at $XDG_CACHE_HOME/appdesk/cache.db
(default ~/.cache/appdesk/cache.db). migrations/cache/001_initial.sql
creates installation and 002_inventory_indexes.sql adds lookup indexes.
Upgrades back up existing versions. Corruption is quarantined separately
from state. Busy and newer databases are preserved. Startup wiring waits
for 18. pyproject.toml includes SQL files in the wheel.

Python 3.14.4 and SQLite 3.46.1 passed 9/9 tests/test_cache.py cases in
isolated XDG roots, including rollback, recovery and unchanged state.
A temporary wheel install opened schema version 2. GTK and native suite
passed 53/53 on Ubuntu 26.04.1.

```bash
.venv/bin/python -m unittest discover -s tests -p test_cache.py
.venv/bin/python -m pip wheel --no-index --no-deps --no-build-isolation --no-cache-dir -w "$work" .
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:26 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 17, atomic publication of complete partitions.

## Phase 17 — Atomic inventory publication

**17 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/infrastructure/persistence/projections.py start_scan(db, partition)
reserves a generation. publish_inventory(db, page) commits only the current
complete full scan. Failed, partial and filtered scans preserve the baseline.
sqlite.py applies migrations/cache/003_inventory_publication.sql to retain
generation and incarnation history across empty results and restarts.
No live refresh integration yet.

Python 3.14.4 and SQLite 3.46.1 passed 6/6 tests/test_projections.py cases
including stale resurrection, interrupted writes and a deferred failure at
COMMIT. tests/test_cache.py verified version 2 generation migration. The
full GTK and native suite passed 60/60 on Ubuntu 26.04.1.

```bash
.venv/bin/python -m unittest discover -s tests -p test_projections.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:26 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 18, cached startup and full inventory refresh.

## Phase 18 — Cached startup and full inventory refresh

**18 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/bootstrap.py injects infrastructure/persistence/projections.py
InventoryCache into application/inventory.py InventoryService.discover().
presentation/installed/page.py displays a stale preview on first load,
reapplies the current search and labels failed sources. Complete scans
replace the partition. Incomplete reads preserve the baseline. Cache
failure permits live reads with a warning. README.md documents the path.

On Ubuntu 26.04.1, Python 3.14.4 and GTK Broadway, 61/61 tests passed.
tests/test_gui.py used native dpkg-query with an isolated database and
XDG cache to verify delayed startup, external additions and removals,
failed reads and unavailable cache storage. The separate native comparison
read the host inventory. No host packages were installed or removed.

```bash
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:26 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 19, discovery of Flatpak deployments across roots.

## Phase 19 — Flatpak deployment reader

**19 / PASS (fixture contract) / Development Plan revision 1 (27 December 2026)**

src/appdesk/infrastructure/providers/flatpak/probe.py probe_flatpak(environment,
cancellable) discovers user, default and named system installations.
inventory.py FlatpakReader(root, cancellable).inventory(scope, cursor)
reads local app and runtime refs including architecture, branch and commit.
It requires no remote lookup. API reference used for installation IDs and
local enumeration is the [libflatpak manual](https://docs.flatpak.org/en/latest/libflatpak-api-reference.html).

tests/test_flatpak_inventory.py passed 7/7 including equal refs across roots,
missing origins, denied roots and cancellation. Python 3.14.4 passed 68/68
with GTK and native dpkg. This host lacks Flatpak 1.0 introspection and the
CLI. The live probe reported binding unavailable. Native Flatpak enumeration
remains unqualified and the support matrix unchanged. Registration and
root-by-root reconciliation are scheduled for 22.

```bash
.venv/bin/python -m unittest discover -s tests -p test_flatpak_inventory.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:26 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 20, bounded snapd connectivity.

## Phase 20 — Local snapd connectivity

**20 / PASS / Development Plan revision 1 (27 December 2026)**

src/appdesk/infrastructure/providers/snap/client.py SnapdClient.list_snaps()
uses a read-only GET /v2/snaps on /run/snapd.socket with a three-second
transport deadline and 8 MiB body limit. probe.py probe_snapd() distinguishes
empty success, absence, denial, timeout, invalid response and transport
failure. No registration, normalization or writes. API reference is the
[Snapcraft REST API](https://snapcraft.io/docs/snapd-api).

On Ubuntu 26.04.1 with Python 3.14.4 the sandbox denied socket access.
The host probe with empty PATH returned AVAILABLE and 21 records.
tests/test_snap_client.py passed 9/9 using temporary Unix sockets, including
slow headers, empty and chunked replies and malformed data. GTK and native
regressions passed 77/77.

```bash
PATH="" .venv/bin/python -c 'from appdesk.infrastructure.providers.snap.probe import probe_snapd; print(probe_snapd())'
.venv/bin/python -m unittest discover -s tests -p test_snap_client.py -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:26 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 21, Snap instance and revision normalization.
