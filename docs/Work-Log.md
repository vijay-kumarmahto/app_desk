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

## Phase 20.1 — Stabilization and quality assurance

**27 December 2026 · Six defect regressions PASS · Unchanged audit replay FAIL (47/48)**

Base da4d0e7. The independent audit and the copy inside AppDesk-Audit-Evidence.zip matched. Before production edits the original check.py reproduced five failed assertions across four findings. races.py reproduced the other two. Seven new test methods failed on the old implementation (red.log). The initial GTK test needed to process mapping events before its first focus assertion. The corrected test failed on return to Installed against the archived base (focus-red.log). Three further tests cover dpkg and publication outcomes. No existing assertions were changed.

### Repairs in implementation order

| Finding | Root cause and repair | Regression evidence |
|---|---|---|
| F1 | projections.py preserved incarnation for every retained key. Count a transition from residual to active once. | Reopened connections, repeated residual observations, reinstallation, broken recovery and purge in test_projections.py. |
| F5 | Publication checked cancellation only before claiming the generation. Check after row writes and immediately before commit, explicitly rolling back the transaction. | SQLite trace injection at insertion, deletion and publication preserves installation, retirement and scan metadata. races.py reports False with one baseline row. |
| F2 | sqlite.py checked only installation existence. Validate all required tables and column names by schema version, using existing quarantine and recovery. | test_cache.py removes tables and columns and reserves two consecutive scans after recovery. Busy and future schemas still fail safely. |
| F3 | Flatpak checked cancellation only before calls and inside iteration. Recheck at completion, including empty and last-item returns. Carry the deadline-aware cancellation callback through InventoryScope, readers and collection. | test_flatpak_inventory.py and contracts/test_inventory.py cover terminal cancellation. test_dpkg_inventory.py covers the same final-record boundary and exact output cap ±1 byte. |
| F6 | Probe and factory exceptions were interpolated into reasons. Return stable messages by error category. | test_capabilities.py checks private marker absence at service boundary. Both races.py outputs are sanitized. |
| F4 | Tab memory only tracked header controls. Remember the last module focus target and validate attachment, visibility and sensitivity before restoration. | test_gui.py covers Refresh restoration and disabled-control fallback under GTK Broadway. |

### Validation and evidence

Ubuntu 26.04.1 LTS, Python 3.14.4, regular user, Broadway :83. With the audit archive extracted to the directory named by AUDIT, start a private Broadway display and run the following from the checkout. The supplemental fallback.py is in the Phase 20.1 evidence archive.

```bash
gtk4-broadwayd -a 127.0.0.1 :83 &
pid=$!
trap 'kill "$pid"' EXIT
sleep 0.3
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway
export BROADWAY_DISPLAY=:83 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python "$AUDIT/check.py"
.venv/bin/python "$AUDIT/races.py"
.venv/bin/python "$AUDIT/fallback.py"
.venv/bin/python "$AUDIT/lines.py"
```

- 87/87 passed in 4.088 s, including all original 77. No skips. Instrumented repeat 87/87 in 4.078 s. The same line monitor measured 1,274/1,370 (93.0%), previously 1,199/1,298 (92.4%). This excludes subprocesses, SQL and independent probes and does not measure branches.
- Original BVA/EP check.py improved from 43/48 to 47/48. Its final cache assertion requires nonempty diagnostics after successful schema recovery and reservation. The healthy service returned complete coverage with no warnings. Reporting an outage here would be inaccurate.
- Supplemental fallback.py retains all 48 assertions. It also verifies the recovered database contains all 2,024 live records at the reserved generation, then uses a regular file as XDG_CACHE_HOME to cause genuine failure. 48/48 passed, including the fallback warning. Native snapd returned 21 records. Neither audit input was edited.
- SRS F01/F10, HLD 129–138 and 310, LLD 117–121, 205 and 301 guided the changes. Single responsibility improved by extracting pure visible-row selection. Open/closed and interface segregation remain intact with provider-neutral workflows and a read-only port. Liskov substitution passed the tested cancellation cases. Dependency inversion improved through an injected InventoryStore protocol. Dynamic registry lookup still checks callability only and relies on adapter contract tests for signatures.
- Unverified scenarios include native Flatpak (binding unavailable), real Wayland and assistive technology, clean-VM packaging, destructive package changes, power loss and exhaustive races. Cancellation is cooperative up to the final check before commit. No retroactive cancellation of a committed transaction is claimed. No Phase 21 behavior was added.

## Phase 21 — Snap instance and revision normalization

**21 / PASS / Development Plan revision 1 (27 December 2026)**

`src/appdesk/infrastructure/providers/snap/inventory.py` implements
`SnapReader(client=None).inventory(scope, cursor)` for the host snapd partition
`SNAP_HOST`. It uses the bounded Phase 20 client. The full instance name
distinguishes parallel installations. SnapInstallation carries revision,
effective channel, revision channel and activation status. Missing architecture
is explicitly unknown. A unique active revision takes precedence over history.
Conflicting candidates and malformed rows mark coverage incomplete. A single
disabled current installation remains installed. No registration or writes.

On Ubuntu 26.04.1 with Python 3.14.4, 17/17 Snap tests passed, including
8/8 in `tests/test_snap_inventory.py`. The host probe returned 21 records.
With PATH empty the native test compared instance names, revisions and active
flags against the local API. Parallel installations, retained revisions and
disabled local revisions were tested with fixtures. Full regression passed
95/95 with no skips under GTK Broadway. Commands with display :83 running:

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway
export BROADWAY_DISPLAY=:83 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -p 'test_snap*.py' -v
.venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 22, registration and per-provider coverage and retry.
Channel and activation are live Snap facts. The existing generic stale cache
has no dedicated fields for them.

## Phase 22 — Combined Installed inventory

**22 / PASS / Development Plan revision 1 (27 December 2026)**

`bootstrap.build_sources()` composes Debian, Snap and Flatpak readers.
`application/sources.py` provides `InventorySource.scan(scope, cancelled,
token, preview)`. Each provider has one bounded job in presentation/jobs.py.
Flatpak resolves installations on its worker each time. Results and cached
baselines remain separate by root. Infrastructure persistence serializes
local cache opens to avoid competing nonblocking directory locks.
Presentation installed/page.py, main_window.py and settings.py display
progress, coverage, stale data and independent retry. No package mutations.

Ubuntu 26.04.1, Python 3.14.4, GTK Broadway. Tests in tests/test_gui.py
verified other rows while Snap stalled, targeted retry with search retained,
failed named-root retention and recovery, live Settings and confinement.
Native comparisons checked dpkg-query keys, snapd names/revisions and
libflatpak refs by partition. The same full command passed twice with zero
skips, 98/98 in 4.874 s on the normal host (Flatpak unavailable) and 98/98
in 4.831 s with temporary native Flatpak 1.16.6 libraries and roots.

```bash
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:83 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
```

For the second configuration, Ubuntu packages flatpak, gir1.2-flatpak-1.0,
libflatpak0, libostree-1-1 and libcomposefs1 were extracted under /tmp.
PATH, LD_LIBRARY_PATH and GI_TYPELIB_PATH selected those binaries and libraries.
FLATPAK_USER_DIR, FLATPAK_SYSTEM_DIR and FLATPAK_CONFIG_DIR pointed at isolated
directories with a named installation "work". A local data-only test runtime
was exported and deployed into each temporary root. Both the reader and
`flatpak list --columns=ref,installation` returned org.example.TestPlatform
x86_64 stable in user, system and system (work). No host Flatpak package was
installed. Host-wide Flatpak permissions and packaged builds remain unqualified.

Next eligible ID is 23, combined filters. This phase retains name and native ID search.

## Phase 23 — Installed inventory filters

**23 / PASS / Development Plan revision 1 (27 December 2026)**

`application/inventory.py` adds InventoryCriteria and filter_inventory(records,
criteria). `presentation/shared/filters.py` supplies multi-select source, type
and scope controls to `presentation/installed/page.py`. The view applies the
criteria to the merged inventory without altering cache coverage or starting
a scan. Each menu accepts any selected value. Search and all three menus
intersect. All resets its own menu. Selections survive refresh, retries and
tab changes. Search normalizes case and Unicode on names, native identifiers
and verified aliases supplied on domain/software.py Installation records.

APT matches explicit manager evidence or an installed, verified apt package
in the same dpkg partition. It does not assert which tool originally installed
each package. DEB uses input format. A Flatpak remote called apt cannot match
the APT filter. Debian dpkg_inventory.py reads Section for libraries and
development tools, with System package as the fallback. Other types depend on
provider evidence. Live providers do not yet supply verified aliases.

Ubuntu 26.04.1, Python 3.14.4, GTK Broadway :83. tests/test_inventory_filters.py
passed 7/7. tests/test_gui.py covered selection, retry, tab state, no matches
and native comparisons. tests/test_dpkg_inventory.py covered section mapping.
The complete suite passed 108/108 on the host and 108/108 with the temporary
Phase 22 native Flatpak roots. A separate dpkg-query comparison found 45
system names containing Java among 2,024 records. APT, DEB and their union
each returned those same 45 unique keys.

```bash
.venv/bin/python -m unittest discover -s tests -p test_inventory_filters.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:83 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 24, stable sorting, paging and Clear Filters.

## Phase 24 — Stable sorting, paging and Clear Filters

**24 / PASS / Development Plan revision 1 (27 December 2026)**

Verification against da4d0e7 found the Phase 20.1 repairs and phases 21–24
together in the working tree. The focused run rechecked Snap instances and
history, stalled Snap isolation and retry, native combined inventory, and
APT/DEB filter intersections. The separate Phase 20.1 audit was not rerun.

InventoryView in application/inventory.py pages a filtered snapshot and rejects
cursors from a changed view. Equal values retain ascending installation keys.
Unknown installed sizes follow known sizes in either direction. The Installed
page preserves the search query when clearing filters. Tests in
test_inventory_paging.py and test_gui.py cover these behaviors.

With GTK Broadway on :17 and local socket access, 25 focused tests and all
115 suite tests passed without skips. No package changes were made.

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -k inventory_filters -k snap_inventory -k stalled_snap -k native_combined -k native_filters -k inventory_paging -k paging_sort
.venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 25, refreshing the matching scope and preserving the view anchor.

## Phase 25 — Context-aware Installed refresh

**25 / PASS / Development Plan revision 1 (27 December 2026)**

InstalledPage in presentation/installed/page.py captures source and scope
on Refresh. InventoryCriteria.includes_partition(root) in application/inventory.py
and InventorySource.scan(..., criteria, previous) in application/sources.py
resolve relevant roots even without cached matches. Each selected root requests
a full scan. Existing projections publish only complete full partitions before
local filtering. Initial or interrupted loads can read the whole provider to
establish a baseline. InventoryView.restore(previous, position) rebuilds cursors
by key, falling back to the next surviving row. Scroll position assumes uniform
single-line rows. Search and sort changes use the latest criteria.

On GTK Broadway :84, four focused tests passed in test_gui, test_inventory_filters,
test_inventory_paging and test_projections. Fixtures cover unseen matches,
renames, missing roots, late scans and page boundaries. The native and GTK
suite passed 119/119. No packages were changed.

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v -k matching_refresh -k scoped_refresh -k refresh_renamed -k restore_uses
.venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 26, read-only installation details.

## Phase 26 — Read-only installation details

**26 / PASS / Development Plan revision 1 (27 December 2026)**

Activating an Installed row opens presentation/installed/details.py. Identity
and payload appear immediately. application/details.py exposes
DetailsService.load(item, request_id, cancelled) with a captured installation
so the key, observed version and generation travel together. ReadJobs cancels
obsolete reads. DetailsModel.matches checks key, generation and request ID.
A missing installation or failed lookup offers Refresh inventory.

domain/software.py holds optional Metadata. providers/debian/details.py uses
the bounded dpkg reader with the exact architecture, validates the observed
version and shows declared dependencies, pre-dependencies and positive
Essential or Protected flags. Snap and Flatpak use local inventory metadata.
Dependency satisfaction, broader protection, unobserved locations and
permissions remain unknown. Package changes remain disabled.

GTK Broadway :84 and native tests passed 18/18 focused and 125/125 overall.
tests/test_details.py and tests/test_gui.py cover parallel copies, a delayed
response, unavailable evidence, disappearance and tab dismissal. Provider
tests include Snap and Flatpak fixtures. Flatpak introspection was unavailable
on this host. Direct read_details checks succeeded on dpkg, apt, base-files
and tzdata, including architecture all.

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v -k details -k architecture -k dpkg_inventory
.venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 27, Flatpak declared and effective permission evidence.

## Phase 27 — Flatpak permission evidence

**27 / PASS / Development Plan revision 1 (27 December 2026)**

bootstrap.py registers flatpak/permissions.py read_permissions(item, cancelled)
with DetailsService. The reader validates installation, full ref and commit,
reads deployment metadata through libflatpak and checks the ref and commit
returned with the CLI's merged static policy. It reads applicable global and
per-app overrides separately. domain/software.py stores PermissionEvidence.
presentation/installed/details.py labels the sources and retains conflicting
directives. Missing evidence, portal grants and runtime access stay unknown.
The reader does not modify permissions or launch apps.

Ubuntu 26.04.1, GTK Broadway :84. tests/test_flatpak_permissions.py and
tests/test_gui.py cover conflicts, missing and malformed evidence, cancellation,
wrong roots, changed commits and the drawer. Focused tests passed 15/15.
The full suite passed 131/131 on the host and 131/131 with isolated Flatpak
1.16.6 libraries and a populated user root. The temporary system root was
absent. Named system targeting was checked with fixtures.

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v -k flatpak_permissions -k details -k architecture
.venv/bin/python -m unittest discover -s tests -v
```

Ubuntu packages were extracted under /tmp/appdesk27-native using the Phase 22
environment layout. A data-only org.example.AppDeskTest user deployment
requested network and home:ro. A temporary user override removed network
and set home to read-write. Direct checks with the extracted executable
confirmed all three observations. With an absent executable the declaration
remained and effective access was unknown. No host packages were installed.

Next eligible ID is 28, the read-only preview packaging and VM verification gate.

## Phase 28 — Read-only Debian preview

**28 / PASS / Development Plan revision 1 (27 December 2026)**

B1 `appdesk_0.1.0~dev0+preview28.1_all.deb` has SHA-256
`27d58810ce757aa216abba59b9dbb9573d83eda160887443ce5446ddd8dc0336`.
The reproducible builder under packaging/debian includes the desktop entry,
isolated launcher, Python payload and three migrations. No maintainer scripts,
privileged helper or package mutation controls. Build outputs stay under
build/debian. [Reproduction steps](../packaging/debian/README.md).

Two offline QEMU 10.2 TCG guests used Ubuntu 26.04.1 amd64 kernel
7.0.0-56-generic, two virtual CPUs, 4 GiB RAM and GTK Broadway. These were
minimal RAM-backed guest images assembled from the distribution runtime
files and matching dpkg records. They did not run full desktop sessions.
The populated image added tree and one local Flatpak user app. Both
lacked snapd. The clean image lacked the Flatpak binding. The populated
image reported the inaccessible system Flatpak root separately from the
working user deployment. Both compared dpkg identities against dpkg-query.

The launch checks exercised the installed command with --smoke-test and
opened the installed MainWindow in a separate process as UID 1000. The
upgrade fixture was built from the same application code at preview28.0.
An initial populated run displayed live data before the cache callback.
The repeatable cached scenario holds live dpkg discovery until cached rows
appear and then checks the complete live result. The package itself does
not delay live results.

Both guests installed, upgraded and removed the package successfully.
The theme and cache survived, the final package lists matched the original
lists, and tree 2.3.1 still ran in the populated guest.

| Guest | Rows | Cold first rows | Cached dpkg rows | Search p95 cold / cached |
|---|---:|---:|---:|---:|
| Clean | 251 | 12,273 ms | 13,815 ms | 5,376 / 5,673 ms |
| Populated | 253 | 10,000 ms | 15,306 ms | 5,224 / 5,558 ms |

These software-emulated guest times exceed the proposed targets. On the
development host, two fresh GTK processes reading 10,000 synthetic SQLite
records after guest shutdown reached cached rows in 404.1 and 424.3 ms.
Search p95 over 20 dispatches per process was 157.1 and 121.0 ms. Under
concurrent VM load the earlier search p95 values were 198.8 and 209.9 ms.
These are development measurements. Reference hardware, full Wayland
desktop integration and screen-reader qualification remain unverified.

```bash
python3 packaging/debian/build.py
desktop-file-validate packaging/desktop/appdesk.desktop
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v
python3 tests/scenarios/benchmark.py build/debian/appdesk_0.1.0~dev0+preview28.1_all.deb
```

The full suite passed 133/133 including the reproducible DEB, packaged v1
cache migration, SQLite full-disk rollback, partial reads and corrupt cache.
Five focused GTK tests passed at 2× scaling. Another 21 checks loaded the
extracted package directly, including comparison with dpkg, snapd and the
Flatpak user root. See the Phase 28 support matrix for qualified scope.

Next eligible ID is 29, Details-only actions bound to the captured installation key.

## Phase 29 — Installation-specific quick actions

**29 / PASS / Development Plan revision 1 (27 December 2026)**

application/details.py exposes actions_for(key, snapshot). Only Details
is available, including for protected or unverified observations.
presentation/installed/page.py captures the InstallKey on right-click,
Shift+F10, Menu key or ellipsis. Row activation and the menu share the
same dispatcher. It resolves the key against the latest inventory before
opening the drawer, or shows a toast if the installation disappeared.
presentation/installed/details.py explains the read-only limitation.

Tests in test_gui.py activate the focused GTK menu item after sorting
same-name copies on different architectures, then repeat after removal.
This caught early menu cleanup during activation. The handler now stays
attached until GTK finishes dispatching the event. test_details.py checks
missing, mismatched and unverified identities. No package actions enabled.

Ubuntu 26.04.1, GTK Broadway :84. Focused tests passed 8/8 and the full
native and GTK suite passed 135/135. The Phase 28 DEB remains unchanged.

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v -k actions -k details
.venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 30, verified desktop launcher aliases and ambiguous candidates.

## Phase 30 — Verified launcher aliases and unverified candidates

**30 / PASS / Development Plan revision 1 (27 December 2026)**

bootstrap.py registers a separate Launchers scan. The local provider
desktop_entries.py reads regular top-level XDG application files in
precedence order. Hidden entries mask lower copies. Symlinks and nested
directories are skipped. Native evidence comes from dpkg_inventory.py
desktop_owners(cancelled) for exact system paths and the instance marker
and filename of system Snap launchers. A matching name or command alone
never establishes ownership. No launcher command runs.

application/inventory.py link_launchers(records, stale) projects names and
desktop IDs onto one current verified installation. Provider baselines
remain separate. domain/software.py DesktopEntry represents an unverified
candidate, excluded from installed state and persisted package inventories.
Installed search, filters and Details show the distinction. Candidates
offer Details only. This phase does not qualify an Open route, a writer,
or a new packaged build.

Ubuntu 26.04.1, GTK Broadway :84. tests/test_desktop_entries.py and
tests/test_gui.py cover aliases alongside two Flatpak roots, ambiguous
architectures, shared ownership, shadowing, failed reads, refresh and
candidate inspection. The focused run passed 10/10 and the complete
suite passed 143/143. Another 10/10 focused checks passed with the
temporary Phase 27 Flatpak libraries and user deployment.

```bash
export APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory
.venv/bin/python -m unittest discover -s tests -v -k desktop -k native_combined_inventory -k stalled_snap
.venv/bin/python -m unittest discover -s tests -v
```

A live comparison preserved all 2,072 dpkg and 21 Snap keys, with
aliases on 66 Debian packages and 7 Snap instances. Six standalone
candidates remained unverified. dpkg-query independently confirmed
gnome-calculator ownership of org.gnome.Calculator.desktop.

Next eligible ID is 31, a verified launch route as the signed-in user.

## Phase 31 — Verified signed-in user launch route

**31 / PASS / Development Plan revision 1 (27 December 2026)**

application/ports/desktop.py defines Launcher, LaunchRoute and LaunchResult.
infrastructure/linux/launcher.py implements LinuxLauncher.resolve(item, stale=...)
and launch(item, route, stale=...) for workers. Both recheck the host dpkg key,
installation state, current UID, desktop precedence, exact package ownership
and reviewed file identities. The Debian reader now shares unique_owners
between discovery and launch verification. The route uses a checked executable
descriptor and a fixed argument vector. It bypasses generic D-Bus activation
and never interprets desktop commands.

Scope is Ubuntu amd64 gnome-text-editor 50.1-0ubuntu0.1 with the reviewed
binary and desktop file hashes. A package upgrade needs fresh qualification.
The standalone option starts a separate instance without restoring the prior
session. Acceptance leaves running state unknown. No UI action or support
matrix promotion occurs until Phase 32.

Ubuntu 26.04.1, GTK Broadway :84. tests/test_launcher.py covers forwarding
to the wrong root, stale and unverified rows, account and ownership changes,
file replacement, cancellation, rejection and timeout. Focused tests passed
18/18. The full suite passed 149/149. tests/scenarios/launch.py held the
usual editor bus name on a private session, launched with a disposable
profile and observed the separate process with the expected executable
and UID for two seconds. It closed only the test child. The repeat with
launch-bus.conf disabled unrelated desktop service activation.

```bash
.venv/bin/python -m unittest discover -s tests -k launcher -k desktop_entries -k architecture
GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 dbus-run-session --config-file=tests/scenarios/launch-bus.conf -- .venv/bin/python tests/scenarios/launch.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 32, expose Open through the shared dispatcher with
failure feedback and verify the selected copy in a disposable VM.

## Phase 32 — Open from Installed

**32 / PASS / Development Plan revision 1 (27 December 2026)**

MaintenanceService and OpenController resolve the Phase 31 route in the
background. The row menu and drawer share the Installed dispatcher. Retry
preserves the selected key and route. Duplicate requests are suppressed.
Blocked targets lose Open. Stale, ambiguous and unverified candidates are
excluded. Only the system dpkg GNOME Text Editor 50.1-0ubuntu0.1 amd64
route qualifies. The B1 preview support matrix remains unchanged.

All 152 tests passed including GTK, native inventory, failure feedback,
retry and wrong-copy checks. Built 0.1.0~dev0+phase32 and installed it in
a disposable offline QEMU Ubuntu 26.04 amd64 guest. Ran the scenario below
as UID 1000 with the installed Python modules and GTK Broadway on :11.
The drawer started a separate editor with the expected executable inode
and UID throughout ten seconds while the test retained the editor bus name.
Guest reported GATE_OK. Optional Aspell and Hunspell libraries were absent.
Spelling functionality was outside the check.

```bash
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:84 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
python3 packaging/debian/build.py --version 0.1.0~dev0+phase32 --output /tmp/appdesk32
PYTHONPATH=/usr/share/appdesk dbus-run-session --config-file=/launch-bus.conf -- python3 -B /launch.py --ui
```

Next eligible ID is 33, vetted upstream mappings with provenance,
review version and revocation.

## Phase 33 — Vetted upstream mappings

**33 / PASS / Development Plan revision 1 (27 December 2026)**

domain/matching.py defines immutable MappingProvenance, MappingRevocation,
UpstreamMapping, IdentityEvidence, MatchKind, MatchEvidence and MappingIndex.
A verified present installation resolves its stable app_key first or an active
reviewed mapping for provider and native ID. Equal stable identities confirm
two distinct keys across roots and providers. Same-name copies with different
or missing identities remain POSSIBLE with explicit reasons. Revoking a mapping
retains its audit record and review version while removing confirmation.
Conflicting mappings, invalid versions and mixed active/revoked evidence are
rejected. Residual, candidate and unverified rows never match, and a key never
matches itself.

Remaining limitation: this phase supplies domain rules only. Duplicate groups,
UI comparison, mapping persistence and removal actions are not implemented.

Changed paths: src/appdesk/domain/matching.py, tests/test_matching.py and
docs/Work-Log.md. Reusable interfaces: MappingIndex(mappings).identity(item),
MappingIndex.compare(first, second), MappingIndex.lookup(provider, native_id),
UpstreamMapping.revoke(reason, review_version).

Ubuntu 26.04.1, kernel 7.0.0-56-generic, Python 3.14.4. Focused tests passed
9/9. The complete suite passed 161/161 with zero skips under GTK Broadway :86
and native providers, including architecture and existing duplicate-adjacent
inventory/identity fixtures. No package changes or UI capability were added.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_matching.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:86 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 34, grouping distinct active keys in duplicates.py with
labeled out-of-filter copies and weak matches kept separate.

## Phase 34 — Duplicate grouping and weak matches

**34 / PASS / Development Plan revision 1 (27 December 2026)**

application/duplicates.py exposes DuplicateCopy, DuplicateGroup, PossibleMatch,
DuplicateReport and DuplicateService(mappings).compare(records, criteria).
Confirmed groups contain at least two distinct active keys sharing a stable
upstream identity or active reviewed mapping across roots, providers, branches
and parallel slots. Filtered keys are entry points; related copies outside the
criteria remain in the group with in_filter=False. Same-name units with
different or missing identities become separate PossibleMatch advisories with
their reasons and mapping evidence. A weak link references the confirmed
groups as subjects and never merges them. Copy running state is explicitly
unknown until independent process evidence exists.

Inactive residual, candidate and unverified rows are excluded; duplicate keys
must agree. Mapping revocation removes confirmed grouping and leaves a possible
match with the revocation reason. Ordering is deterministic and comparison
writes nothing. Remaining limitation: no presentation view or menu route, no
storage footprint union, no running-state provider and no removal choices.

Changed paths: src/appdesk/application/duplicates.py, tests/test_duplicates.py
and docs/Work-Log.md. Reusable interfaces: DuplicateService(mappings), compare(
records, criteria), DuplicateReport.groups, DuplicateReport.possible_matches,
DuplicateCopy.in_filter/out_of_filter, DuplicateGroup.kind, PossibleMatch.kind.

Ubuntu 26.04.1, Python 3.14.4, GTK Broadway :88 with native providers. Focused
tests passed 10/10. The complete suite passed 171/171 with zero skips.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_duplicates.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:88 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests
```

Next eligible ID is 35, opening duplicate comparison from the menu and
restoring the prior Installed view with filters and focus.

## Phase 35 — Duplicate comparison subview

**35 / PASS / Development Plan revision 1 (27 December 2026)**

presentation/installed/duplicates.py adds DuplicatesView, CopyRow,
DuplicateGroupCard and PossibleMatchCard. The main menu now exposes the
enabled "Duplicate applications" action and switches from any primary tab to
the Installed comparison subview while Installed remains active. Confirmed
groups show their upstream identity, reasons, mapping provenance and every
active copy. Each copy shows version, state, source, provider, scope, root,
environment, architecture, native ID, storage, an explicit unknown running
state and whether it is outside the current filters. Possible matches remain
separate advisories with their reasons, mapping evidence and preserved
subject boundaries.

The shared search and filter bar remains active for the comparison. Removal
actions are not offered and the view says they are disabled. Activating a
copy reuses the existing details drawer; no mapping persistence, combined
storage union or uninstall route is added. Back returns to Installed with the
current search, filters and previously focused inventory control restored.
Switching to Installed from another primary tab resets the advanced subview.
Focus is tracked only within the inventory and shared filter controls.

Changed paths: src/appdesk/presentation/installed/duplicates.py,
src/appdesk/presentation/installed/page.py,
src/appdesk/presentation/main_window.py, tests/test_gui.py, README.md and
docs/Work-Log.md. Reusable interfaces: MainWindow menu action
win.duplicates; InstalledPage.show_duplicates(), back_to_inventory();
DuplicatesView.render(report, notice=..., pending=..., unavailable=...),
group_cards, possible_cards, copy_rows; CopyRow.out_of_filter.

Ubuntu 26.04.1, Python 3.14.4, GTK Broadway :95. The focused duplicate menu,
view and Back test passed 1/1. Complete suite passed 172/172 with zero skips
under native providers and GTK Broadway. Architecture import checks passed.
No package mutation capability or support-matrix row changed.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_gui.py' -k duplicate_comparison -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:95 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 36, stable resource unions with separate exclusive,
shared and estimated storage buckets in accounting.py.

## Phase 36 — Shared resource accounting

**36 / PASS / Development Plan revision 1 (27 December 2026)**

domain/accounting.py defines ResourceCategory, MeasurementMethod,
MeasurementQuality, ResourceEvidence, StorageAmounts, StorageView and
StorageAccount. account_resources() unions evidence by scan-local resource ID
and measurement basis before summing, merging owner sets. Exclusive resources
belong to exactly one known owner. Resources with multiple owners, unknown or
empty ownership remain shared. Verified and estimated bytes stay in separate
buckets; unknown byte counts increment unmeasured_resources. for_keys() and
for_owner() compute selection footprints from the complete stored owner set,
so hidden owners preserve shared classification. Category totals reconcile to
the overall totals. Conflicting duplicate evidence is rejected.

The acceptance fixture produces 120 MiB + 90 MiB exclusive plus 50 MiB shared
as 260 MiB total, not 310 MiB, including when the runtime is listed separately.
The filtered first-copy view reports 120 MiB exclusive and 50 MiB shared.

Remaining limitation: no filesystem or provider measurement, shared-profile
discovery, inventory join, storage view, reclaimable-cache estimate or removal
path is added.

Changed paths: src/appdesk/domain/accounting.py, tests/test_accounting.py and
docs/Work-Log.md. Reusable interfaces: ResourceEvidence(scan_id, resource_id,
category, owners, allocated_bytes, method, quality); account_resources(resources)
-> StorageAccount; StorageAccount.totals, by_category, resources;
StorageAccount.for_keys(keys), for_owner(key) -> StorageView.

Ubuntu 26.04.1, kernel 7.0.0-56-generic, Python 3.14.4, GTK Broadway :86 under
native providers. Focused tests passed 9/9. Complete suite passed 181/181 with
zero skips. Architecture import checks passed. No package mutation capability
or support-matrix row changed.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_accounting.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:86 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -m unittest discover -s tests -v
```

Next eligible ID is 37, measuring one approved root read-only in
linux/storage.py with bounded traversal and cancellation.

## Phase 37 — Read-only root storage measurement

**37 / PASS / Development Plan revision 1 (27 December 2026)**

`src/appdesk/infrastructure/linux/storage.py` adds
`measure_root(root, *, scan_id, category, owners, max_entries=100_000,
max_depth=64, deadline=None, cancelled=...) -> RootMeasurement`. Traversal uses
directory descriptors opened read-only, requires an absolute non-link root,
never follows links and skips unexpected devices, differing Linux mount IDs
and repeated directories. Non-directory entries are deduplicated by device and
inode so hard links count once, and allocated bytes use `st_blocks * 512`.
Entry/depth budgets, deadlines, cancellation and denied or skipped subtrees
return `Coverage.INCOMPLETE` with estimated partial evidence and stable
diagnostics. Root failures return `Coverage.INACCESSIBLE` with unknown bytes.
Complete measurements emit verified `ResourceEvidence` with the filesystem
method, caller category and owner set for `domain/accounting.py`.

Remaining limitation: no provider root locator, shared-profile ownership
mapping, inventory join, storage view or package change is added. Mount IDs
require `/proc/self/fdinfo`; without it only device boundaries are checked.
Directories themselves are not included in allocated bytes.

Changed paths: `src/appdesk/infrastructure/linux/storage.py`,
`tests/test_storage.py` and `docs/Work-Log.md`. Reusable interfaces:
`measure_root(...) -> RootMeasurement`; `RootMeasurement.evidence`,
`.coverage`, `.reason`, `.diagnostics`, `.files`, `.directories`,
`.hard_links`, `.skipped_mounts`, `.elapsed_seconds`, `.complete` and
`.allocated_bytes`.

`tests/test_storage.py` passed 8/8 covering hard links, sparse files, link
targets, unchanged contents, denied subtrees, missing/link/denied roots,
device and mount-ID boundaries, entry/depth/deadline/cancellation bounds,
accounting integration and invalid inputs. The complete suite passed 189/189
without skips on Ubuntu 26.04.1, Python 3.14.4, GTK Broadway :97 with native
providers. Architecture import checks passed.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_storage.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:97 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 38, mapping Flatpak current-user data, cache and config
roots with shared-profile ownership.

## Phase 38 — Flatpak profiles and resource ownership

**38 / PASS / Development Plan revision 1 (27 December 2026)**

`domain/ownership.py` adds `OwnershipState` (`EXCLUSIVE`, `SHARED`,
`UNKNOWN`), immutable `Ownership` and `classify_ownership(owners)`. Exactly one
known installation key is exclusive. Several owners, an empty set and unknown
ownership never claim exclusive deletion rights; `allows_deletion_by(key)`
requires one matching owner.

`infrastructure/providers/flatpak/data.py` adds `map_profiles(records, home=)`
returning `FlatpakDataMap`, `FlatpakProfile`, and `FlatpakDataRoot`. Active,
verified Flatpak application refs are grouped by application ID across
branches, architectures and installation roots. Each profile maps its single
current-user directory under `~/.var/app/<app-id>` to data, cache and
configuration roots with the complete owner set. Shared profiles appear once
with shared ownership, so Phase 39 can measure each root once and Phase 36
accounting produces a shared charge with no exclusive deletion claim.
Runtimes, inactive, unverified and non-Flatpak rows are ignored; malformed
references produce stable diagnostics. No inventory join, scan scheduling,
UI view, package change or support-matrix promotion is added.

Changed paths: `src/appdesk/domain/ownership.py`,
`src/appdesk/infrastructure/providers/flatpak/data.py`,
`tests/test_ownership.py`, `tests/test_flatpak_data.py` and
`docs/Work-Log.md`. Reusable interfaces: `classify_ownership(owners)`,
`Ownership.state/.exclusive/.shared/.unknown/.exclusive_owner/
.allows_exclusive_deletion/.allows_deletion_by(key)`;
`map_profiles(records, *, home=None) -> FlatpakDataMap`;
`FlatpakDataMap.profiles/.roots/.complete/.profile_for(key)/
.roots_for(key)`; `FlatpakProfile.roots/.ownership/.shared`;
`FlatpakDataRoot.category/.path/.owners/.ownership`.

`tests/test_ownership.py` passed 3/3 and `tests/test_flatpak_data.py` passed
4/4. The shared-profile acceptance joined two installation roots and branches
through Phase 37 measurements and Phase 36 accounting: one data/cache/config
set was measured once, every byte stayed in the shared bucket and filtered
ownership had zero exclusive bytes. The complete suite passed 196/196 without
skips on Ubuntu 26.04.1, Python 3.14.4, GTK Broadway :97 with native providers.
Architecture import checks passed.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_ownership.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_flatpak_data.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:97 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Remaining limitation: the locator assumes Flatpak's `~/.var/app/<app-id>`
profile layout and does not verify native Flatpak directories or permissions
on this host. It maps paths without traversing them; missing optional roots
are left for Phase 39 measurement handling. No inventory join, storage report,
or UI is implemented yet.

Next eligible ID is 39, joining payload evidence and data measurements in
`storage.py` and `details.py`.

## Phase 39 — Joined payload and data storage evidence

**39 / PASS / Development Plan revision 1 (27 December 2026)**

`application/storage.py` adds `payload_evidence(records, *, scan_id)`,
`join_storage(records, measurements=(), *, scan_id) -> StorageJoin`,
`InstallationStorage` and `StorageService`. Active verified installations
contribute provider-reported payload estimates and missing sizes remain
unmeasured. Filesystem measurements join through Phase 36 accounting, with
coverage and sanitized diagnostics preserved. Filesystem measurements of
installed payloads stay in `StorageJoin.alternatives` as separate alternative
estimates and never enter the attributable total. `StorageService` publishes
the latest joined result for details and comparable sorting sizes.

`infrastructure/linux/storage.py` adds validated root-relative exclusions to
`measure_root`, plus `RootTarget` and `measure_roots`. Mapped cache and
configuration roots nested inside a data root are excluded from that data
traversal so nested cache is counted once in its own category. Absent optional
roots produce complete verified zero-byte measurements with `missing=True`,
while denied or link roots remain inaccessible.

`application/details.py` attaches the matching `InstallationStorage` to
`DetailsModel`, and the details drawer shows installed payload, data, cache,
configuration, attributable total, shared dependencies and separate payload
alternatives. `application/inventory.py` accepts optional comparable sizes for
storage sorting; Installed passes the published comparable sizes to sorting
and the storage column. Bootstrap shares one `StorageService` between details
and Installed.

Changed paths: `src/appdesk/application/storage.py`,
`src/appdesk/application/details.py`, `src/appdesk/application/inventory.py`,
`src/appdesk/infrastructure/linux/storage.py`,
`src/appdesk/presentation/installed/details.py`,
`src/appdesk/presentation/installed/page.py`,
`src/appdesk/presentation/main_window.py`, `src/appdesk/bootstrap.py`,
`tests/test_storage_join.py`, `tests/test_gui.py` and `docs/Work-Log.md`.
Reusable interfaces: `join_storage(...)->StorageJoin`;
`StorageJoin.resources/.alternatives/.account/.coverage/.complete/.for_key(key)
/.comparable_sizes`; `InstallationStorage.view/.resources/.alternatives/
.category_bytes/.installed_payload_bytes/.data_bytes/.cache_bytes/
.configuration_bytes/.attributable_bytes/.shared_bytes/.comparable_bytes`;
`StorageService.publish/.clear/.current/.for_key/.comparable_sizes`;
`measure_root(..., exclude=...)`; `RootTarget`; `measure_roots(...)`.

`tests/test_storage_join.py` passed 4/4 covering provider and data joins,
overlapping payload estimates kept separate, details and sorting use, nested
cache/config counted once, absent optional roots, partial coverage and
validation. `tests/test_storage.py` passed 8/8 and the focused GUI storage
details/sorting test passed. The complete suite passed 201/201 without skips
on Ubuntu 26.04.1, Python 3.14.4, GTK Broadway :97 with native providers.
Architecture import checks passed.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_storage_join.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_storage.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:97 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Remaining limitation: no on-demand storage scan scheduling, persistent report
cache, storage-analysis view, filtered breakdown, largest-consumer list or
recoverable-cache action is added. Mapped roots are measured only when a
caller invokes `measure_roots`; the application still has no UI trigger that
publishes a new join. No package mutation capability or support-matrix row
changed.

Next eligible ID is 40, adding the on-demand filtered storage breakdown,
largest consumers, coverage and detail links in installed/storage.py.

## Phase 40 — On-demand filtered storage analysis

**40 / PASS / Development Plan revision 1 (27 December 2026)**

`application/storage.py` adds `analyze(records, criteria, joined, *,
scan_id=None, measured_at=None) -> StorageReport`, `StorageService.analyze(...)`
and `StorageService.measured_at`. `StorageReport` exposes exclusive and shared
known bytes, verified and estimated buckets, unmeasured resources, category
totals, coverage, scan ID and measurement time. Source and software-type
breakdowns recompute totals from resource membership and assign shared
resources to one explicit shared bucket per breakdown, so group totals
reconcile with the filtered overall total without double counting.
`StorageConsumer` provides per-installation totals sorted largest first with
unknowns last.

Potentially recoverable cache includes only disjoint, exclusively owned cache
resources. It is always labeled as an estimate until cleanup is verified, and
an incomplete or interrupted scan reports a partial result with no
recoverable-cache amount and no exact-savings claim.

`presentation/installed/storage.py` adds the read-only Storage analysis
subview opened only from the hamburger menu. It is seeded with Installed
search, filters and scopes, recomputes on demand while visible, shows summary
cards, a segmented category bar with accessible legend, source and software
type bars, coverage and as-of time, diagnostics, largest consumers and row
activation opening the existing details drawer. Back restores the previous
Installed filters and focus. No cleanup action is exposed. Bootstrap already
shared the `StorageService` with Installed and details; no native write path
or support-matrix qualification changed.

Changed paths: `src/appdesk/application/storage.py`,
`src/appdesk/presentation/installed/storage.py`,
`src/appdesk/presentation/installed/page.py`,
`src/appdesk/presentation/main_window.py`, `tests/test_storage_report.py`,
`tests/test_gui.py`, `README.md` and `docs/Work-Log.md`. Reusable interfaces:
`analyze(...)`, `StorageService.analyze(...)`, `StorageService.measured_at`,
`StorageReport.exclusive_bytes/.shared_bytes/.verified_bytes/.estimated_bytes/
.unmeasured_resources/.by_category/.by_source/.by_type/.consumers/.coverage/
.complete/.partial/.scan_id/.measured_at/.recoverable_cache_bytes/
.recoverable_cache_is_estimate/.recoverable_cache_reason`; `StorageGroup`;
`StorageConsumer`.

`tests/test_storage_report.py` passed 3/3 covering filtered reconciliation by
source and type, shared resources retained under filters, largest-consumer
ordering, details linkage, complete cache estimates excluding shared cache,
partial interrupted scans, no-scan state and validation. The focused storage
analysis GUI test passed, and the complete suite passed 205/205 without skips
on Ubuntu 26.04.1, Python 3.14.4, GTK on DISPLAY :0 with native providers.
Architecture import checks passed.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_storage_report.py' -v
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 DISPLAY=:0 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Remaining limitation: the runtime still relies on the latest `StorageJoin`
published to `StorageService`; no background storage scan scheduling,
persistent report cache, native cache-clear/reset action or automatic provider
root mapping beyond the Phase 38/39 primitives is added. No package mutation
capability or support-matrix row changed.

Next eligible ID is 41, adding combined footprint and expected savings to
duplicate comparison from the resource union.

## Phase 41 — Duplicate footprint and savings

**41 / PASS / Development Plan revision 1**

`application/duplicates.py` extends `DuplicateService.compare(records, criteria, storage=None)`
with a StorageJoin or StorageService. `presentation/installed/{page,duplicates}.py`
shows the confirmed group's resource union and separate per-copy estimates.
Only exclusive installed payload counts toward savings. Local data may survive
removal. Missing payload or incomplete coverage leaves savings unknown.
Comparison stays read-only and relies on published scans.

`tests/test_duplicates.py` and `tests/test_gui.py` verify that 120 and 90 MiB
copies sharing 50 MiB occupy 260 MiB. The focused suite passed 13 tests.
Sandbox access failed. On DISPLAY=:0 two focus checks failed (matching refresh
and tab switching). All 209 tests passed on isolated GTK Broadway with native
checks enabled. Evidence in /tmp/appdesk41-gtk.log for this session.

```bash
.venv/bin/python -m unittest discover -s tests -p test_duplicates.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 42, single-target operation contracts and approval validity.

## Phase 42 — Single-target transaction contracts

**42 / PASS / Development Plan revision 1**

`domain/operations.py` adds immutable Intent, Effect, Plan, ApprovedPlan,
Receipt and outcome values. `ApprovedPlan.valid_for(current, *, session_id, now)`
requires the exact reviewed plan and live monotonic window. The caller must
provide fresh resolved state, a per-launch session ID and monotonic seconds.
`application/ports/transactions.py` defines TransactionPort.plan/apply/observe
and a separate CancellationPort.cancel. No writer, authorization or dispatch
is enabled. Enforcement by native providers remains untested.

`tests/contracts/test_transactions.py` covers changed origin, revision, owner,
expiry, session and effects, plus rejection of preview consent and mutable
inputs. Five contract and five identity tests passed. Sandbox socket checks
failed. All 214 tests passed with native access and isolated GTK Broadway
(session log /tmp/appdesk42-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_transactions.py
.venv/bin/python -m unittest discover -s tests -p test_identity.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 43, protection and planning checks against fixture plans.

## Phase 43 — Protection checks before review

**43 / PASS / Development Plan revision 1**

`application/operations/planning.py` exposes
`prepare_review(intent, resolved, *, scope, evidence) -> Plan | Block`.
`domain/protection.py` checks exact scope, native enforcement and per-effect
protection evidence, including Phase 26 metadata. Fixture package resources
use native instance IDs, with installation keys supplied separately. Dependencies
must match their resource and partition. Data cleanup requires exclusive ownership.
The checks rely on correctly classified provider effects. No native resolver,
writer or UI action is enabled.

Eight tests in `tests/test_protection.py` passed, including added essential
removal, unrelated removals, full-upgrade-only scope and mismatched evidence.
The five transaction and three details tests passed. All 222 tests passed
on GTK Broadway with native checks enabled (session log /tmp/appdesk43-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_protection.py
.venv/bin/python -m unittest discover -s tests -p test_transactions.py
.venv/bin/python -m unittest discover -s tests -p test_details.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 44, private durable state and lost-state handling.

## Phase 44 — Durable state initialization and loss detection

**44 / PASS / Development Plan revision 1**

`infrastructure/persistence/sqlite.py` adds state_path() and caller-owned
open_state(*, initialize=False). Use initialize=True only for confirmed first use.
Never retry StateUnavailable as setup. The state identity in migrations/state
must match the private XDG config marker. Missing, mismatched, unsafe or newer
state pauses writes without rebuilding. If both locations disappear, only
external confirmation can distinguish first use from loss. Browsing remains
independent. No journal, native writer or startup initialization was enabled.

Linux mount checks allow ext4, XFS and Btrfs for state and config. Only ext4
was exercised directly (temporary workspace setup and reopen, quick_check OK).
Tests simulate other mount types. SQLite uses FULL synchronization, rollback
journaling, foreign keys, bounded busy handling and backups before upgrades.
pyproject.toml and packaging/debian/build.py include the state migration.

Eight state tests and 11 cache tests passed. Updated test_preview_package.py
to verify both migration sets and select the cache fixture explicitly after
the old SQL count failed. All 230 tests passed on isolated GTK Broadway with
native checks enabled (session log /tmp/appdesk44-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_state.py
.venv/bin/python -m unittest discover -s tests -p test_cache.py
.venv/bin/python -m unittest discover -s tests -p test_preview_package.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 45, atomic journal persistence and guarded transitions.

## Phase 45 — Atomic operation journal

**45 / PASS / Development Plan revision 1**

`application/ports/persistence.py` defines Journal and immutable step values.
`infrastructure/persistence/journal.py` implements SQLiteJournal(db) with
save_review(steps, approved_utc=...), advance(step, expected_phase, result)
and load_unfinished(). Use a dedicated open_state() connection. Migration
`state/002_journal.sql` adds ordered steps, target manifests and an unfinished
index. sqlite.py checks for broken references and missing targets on open.
Phase and generation comparisons reject stale transitions, including retries
after returning to the same phase. Results and closure commit together.

Only typed outcomes and bounded identifiers are accepted for durable evidence.
Session IDs, authorization fields and raw diagnostics are excluded. Providers
must supply nonsecret identifiers, including lifecycle IDs and reconnectable
job references. Opaque credentials cannot be distinguished from ordinary IDs
by syntax alone. No dispatch or automatic recovery is enabled.

Eight journal, eight state and three architecture tests passed. The SQLite
page limit produced SQLITE_FULL after the first target insert and both tables
rolled back. Tests also cover receipt reopen, duplicate transitions, excluded
secrets and state upgrades. Updated preview package checks for schema v2.
All 238 tests passed with GTK Broadway and native checks (session log
/tmp/appdesk45-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_journal.py
.venv/bin/python -m unittest discover -s tests -p test_state.py
.venv/bin/python -m unittest discover -s tests -p test_architecture.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 46, exclusive change ownership and duplicate click handling.

## Phase 46 — Exclusive session ownership

**46 / PASS / Development Plan revision 1**

`bootstrap.change_session()` yields one shared ChangeGate from
`application/operations/reservations.py`. try_acquire(operation_id) returns
ACQUIRED, DUPLICATE, BUSY or READ_ONLY with the relevant operation ID.
Only ACQUIRED permits work. release(operation_id) checks ownership. IDs
already acquired remain duplicates for the session. Conflicts never queue.

`infrastructure/linux/change_owner.py` holds a nonblocking flock under the
private XDG runtime directory across operations. Losing the lock path or
failing the initial claim leaves the gate read-only. Scope is one shared
runtime directory. Native locking and durable replay checks remain necessary.
The read-only preview does not claim ownership. Coordinator use starts in 47.

Seven tests in tests/test_reservations.py passed, including separate Python
processes, eight concurrent clicks, lock replacement and exception cleanup.
Five transaction and three architecture tests passed. All 245 tests passed
with native checks and GTK Broadway (session log /tmp/appdesk46-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_reservations.py
.venv/bin/python -m unittest discover -s tests -p test_transactions.py
.venv/bin/python -m unittest discover -s tests -p test_architecture.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 47, a single fake writer through the coordinator.

## Phase 47 — Single-step transaction coordinator

**47 / PASS / Development Plan revision 1**

`application/operations/coordinator.py` adds Coordinator.run(intent, confirm)
and poll() for one binding on a serialized worker. The caller supplies live
effect assessments, authorization, postcondition verification and invalidation.
`reservations.py` adds ChangeGate.holds(operation_id) for ownership rechecks.
Reviewed intent and pending dispatch commit before apply. Receipt persistence
precedes observation. Lost replies become unresolved and keep the gate held.
Storage errors propagate with changes paused. A returned handle remains in
memory if saving it fails. No native writer, UI dispatch, multi-step cleanup
or startup recovery is enabled.

All 13 tests in tests/test_coordinator.py passed using a simulated writer,
real SQLite journal and independent reader. Rejection produced zero effects.
Timeout after one effect did not replay. Tests cover late expiry, ownership
loss, previous unfinished work, polling and failed journal transitions.
Three architecture tests passed. All 258 tests passed with GTK Broadway and
native checks (session log /tmp/appdesk47-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_coordinator.py
.venv/bin/python -m unittest discover -s tests -p test_architecture.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 48, read-only startup reconciliation and fresh consent
for unstarted work.

## Phase 48 — Startup reconciliation without replay

**48 / PASS / Development Plan revision 1**

`bootstrap.recover_state(readers)` opens only existing state under exclusive
session ownership. `application/operations/recovery.py` adds Recovery.reconcile()
and shares verified_result() with coordinator.py. Reviewed steps close skipped
and require fresh consent. Pending work needs native correlation for the
operation, step, binding and target. Accepted work uses the original receipt.
Terminal results require independent verification. Missing evidence keeps
changes paused. Closed rows are left untouched. The read-only RecoveryReader
in ports/transactions.py has no submit method. Persistence journal.py permits
a late proven pre-effect rejection for unresolved work without a receipt.

`tests/test_recovery.py` interrupts child processes at reviewed, before and
after simulated submission, accepted and reconciling boundaries. SQLite
reopens and repeated recovery left zero calls before and one after submission.
All eight recovery tests, 13 coordinator tests, eight journal tests and the
startup test passed. All 266 tests passed with native checks and GTK Broadway
(session log /tmp/appdesk48-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_recovery.py
.venv/bin/python -m unittest discover -s tests -p test_coordinator.py
.venv/bin/python -m unittest discover -s tests -p test_journal.py
.venv/bin/python -m unittest discover -s tests -p test_startup.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

The preview registers no native transaction readers or writers. Provider
evidence was simulated. Unverifiable work remains pending manual investigation
or a supported reader. Next eligible ID is 49, Activity and retry verification.

## Phase 49 — Activity and verification retries

**49 / PASS / Development Plan revision 1**

`presentation/shared/activity.py` and `presentation/main_window.py` add
Main menu → Activity and a dismissible startup notification. Steps show
time, target, provider, architecture, outcome, verification diagnostics and
activation or restart requirements. All unfinished operations stay visible
ahead of the latest 50 completed operations. README.md lists the evidence
needed for manual investigation. There is no manual override.

`application/ports/persistence.py` defines ActivityEntry. Persistence
journal.read_activity(db) projects records through sqlite.open_state(read_only=True).
bootstrap.load_activity() does not initialize or migrate state. Retry runs
recover_state(readers) off the GTK thread and reloads the journal. The preview
has no native transaction readers. Successful retry used a simulated reader.

Three tests in tests/test_activity.py cover read-only access, missing state,
history retention, toast dismissal with a held gate, blocked retries and a
verified result after reopening. A GTK registration collision in the first
full run was fixed with a distinct test application ID. All 269 tests passed
on isolated GTK Broadway with native checks (session log /tmp/appdesk49-native.log).

```bash
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v -p test_activity.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 50, the shared review dialog for exact change scope.

## Phase 50 — Shared change review dialog

**50 / PASS / Development Plan revision 1**

`presentation/shared/review_dialog.py` adds ReviewDialog(plan, on_confirm,
*, cleanup=(), exclusive_owner=False, rebuild=None, clock=monotonic).
The dialog shows the exact installation, scope, source, revision, content,
dependencies, permission and data effects. Cancel has default focus. Destructive
actions use danger styling. Optional uninstall cleanup starts unchecked and
requires exclusive ownership. Each toggle disables confirmation until the
latest rebuild returns a plan matching the captured intent and options.

`application/operations/coordinator.py` exposes review(intent) and
run_reviewed(plan). A worker must re-resolve the confirmed plan before
journaling. Cancellation emits no confirmation and creates no durable intent.
No native actions are wired into the preview. The single-step coordinator
still blocks optional cleanup pending a separate authorized step.

Seven GTK tests in tests/test_review_dialog.py and 16 coordinator tests in
tests/test_coordinator.py passed in the full suite. Coverage includes late
replies, deselection, expiry, cancellation, policy blocks and changed plans.
All 279 tests passed on GTK Broadway with native checks enabled (session log
/tmp/appdesk50-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_coordinator.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v -p test_review_dialog.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 51, authorization boundary with a fake service.

## Phase 51 — Service-side authorization checks

**51 / PASS / Development Plan revision 1**

`application/ports/transactions.py` adds AuthorizedTransactions. The coordinator
in `application/operations/coordinator.py` accepts a bound service and advisory
preflight. Only after committing dispatch pending does it call submit(approved).
`infrastructure/linux/authorization.py` supplies SimulatedAuthorizationService.
The service checks its own peer, operation resolution, protection evidence,
ownership, session and expiry before and after a potentially blocking policy
decision. Submission exceptions still require reconciliation.

This in-process fixture models authenticated identity and independent provider
resolution. It provides no OS privilege boundary. No native writer, password
prompt or authorization token storage was added. Presentation source inspection
found no password-entry references.

All 26 coordinator, eight recovery, five transaction and eight protection tests
passed. tests/test_coordinator.py covers service denial, a forged desktop allow,
changed peer, protected removal, changed protection or content, lost ownership,
expiry and unavailable policy with zero effects. tests/test_recovery.py runs
its crash fixture through the service. All 289 tests passed on GTK Broadway
with native read checks enabled (session log /tmp/appdesk51-native.log).

```bash
.venv/bin/python -m unittest discover -s tests -p test_coordinator.py
.venv/bin/python -m unittest discover -s tests -p test_recovery.py
.venv/bin/python -m unittest discover -s tests -p test_transactions.py
.venv/bin/python -m unittest discover -s tests -p test_protection.py
APPDESK_NATIVE_TESTS=1 APPDESK_GUI_TESTS=1 GDK_BACKEND=broadway BROADWAY_DISPLAY=:17 GTK_A11Y=none GSETTINGS_BACKEND=memory .venv/bin/python -W ignore::DeprecationWarning -m unittest discover -s tests -v
```

Next eligible ID is 52, milestone crash, denial and cancellation scenarios.
