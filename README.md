# App Desk

**App Desk** is a modern, unified Linux application manager designed to simplify how users discover, install, update, and manage applications across multiple formats (Flatpak, Snap, AppImage, and native package managers like APT, DNF, and Pacman).

## Read-only preview

Build the Ubuntu 26.04 amd64 preview with `python3 packaging/debian/build.py`.
The DEB is written to `build/debian/`. See the [build and VM checks](packaging/debian/README.md)
and [qualified provider combinations](docs/Support-Matrix.md). AppDesk can
inspect local inventory. Package changes, Explore and Updates remain disabled.

### Activity and interrupted changes

Open **Main menu → Activity** to see unfinished operations and the 50 most
recent completed operations. Each operation groups its steps in order.
Dismissing a notification leaves the journal and change lock untouched.
**Retry verification** checks all unfinished requests with their original
providers. It never submits a package operation. The read-only preview has
no native transaction readers, so some records will remain unverified.

If **Needs verification** persists, keep changes paused. For a manual
investigation, record the following in a private incident note.

- Record the operation ID, step number, timestamp, action, target and provider.
  Confirm the original installation root, architecture and origin.
- Identify the native transaction using its provider records. Record the
  terminal status, when it finished, and evidence that no related job remains
  active. A version match or an idle package manager alone is insufficient.
- Independently check the affected installation, dependencies and data against
  the reviewed effects. Note partial changes and pending activation or restart.
- Record who checked the evidence, when, and which provider records support
  the conclusion. Omit credentials, private paths and raw logs.

The preview has no manual override. Preserve the journal for investigation.
Do not delete state, remove locks or repeat the change to clear a warning.

### Desktop launchers in the development build

Search Installed by a verified desktop name or desktop file ID to find the
owning Debian package or Snap instance. Details lists its aliases. Select
**Launchers** in the source filter to inspect unmatched candidates. These
entries have no verified installation or deletion rights. Discovery reads
regular desktop files directly inside XDG application directories. It skips
symlinks and never executes launcher commands.

The row menu and details drawer offer **Open** for a verified system copy of
GNOME Text Editor on Ubuntu 26.04 amd64 (Debian package version
`50.1-0ubuntu0.1`). AppDesk checks the target again before starting a
standalone editor as the signed-in user. **Retry** repeats the request for
the same copy. Refresh Installed if the target has changed. Other versions,
ambiguous matches and stale rows have no Open action.

## Documentation
- [Software Requirements Specification (SRS)](docs/Software%20requirements.md)
- [High-Level Design](docs/HLD.md)
- [Low-Level Design](docs/LLD.md)
- [Project Structure](docs/Project-Structure.md)
- [UI/UX Design](docs/UI-UX%20Design.md)
- [Development Plan](docs/Development-Plan.md)
- [Support Matrix](docs/Support-Matrix.md)
- [Work Log](docs/Work-Log.md)

## Development baseline (Phase 01)

This project targets one **Ubuntu 26.04 LTS amd64** desktop environment. The table below records the exact baseline captured on **27 December 2026** from the reference development host (`ubuntu`, kernel `7.0.0-56-generic`, Wayland session). The host reports `systemd-detect-virt` as `none`; a contributor can reproduce the same userspace on any Ubuntu 26.04.1 LTS amd64 machine or VM.

| Component | Version / status | Source |
|---|---|---|
| OS | Ubuntu 26.04.1 LTS ("Resolute Raccoon"), x86_64 | `/etc/os-release` |
| Python | 3.14.4 (`python3` package 3.14.3-0ubuntu2) | `/usr/bin/python3 --version` |
| PyGObject | 3.56.2 | `python3-gi` 3.56.2-1 |
| GTK4 runtime / GIR | 4.22.4 (`4.22.4+ds-0ubuntu0.2`) | `libgtk-4-1`, `gir1.2-gtk-4.0` |
| Libadwaita runtime / GIR | 1.9.1 (`1.9.1-0ubuntu0.2`) | `libadwaita-1-0`, `gir1.2-adw-1` |
| SQLite | 3.46.1 | `libsqlite3-0` 3.46.1-9ubuntu0.5 and Python `sqlite3` |
| dpkg | 1.23.7 (`1.23.7ubuntu1.1`) | `dpkg --version` |
| APT | 3.2.2 (`3.2.2ubuntu0.1`) | `apt --version` |
| snapd / snap | 2.78 (`2.78+ubuntu26.04`) | `snap version` |
| AppStream | 1.1.2 (`1.1.2-1`) | `appstreamcli` |
| PackageKit | Library/package 1.3.4 (`1.3.4-3ubuntu1.2`); `pkcon` CLI absent | `dpkg-query` |
| Flatpak | **Absent** (command and dpkg package) | baseline probe |
| RPM | **Absent** | baseline probe |
| Pacman | **Absent** | baseline probe |
| GTK4 / Libadwaita development headers | **Absent** (`libgtk-4-dev`, `libadwaita-1-dev`) | `dpkg-query` |
| `sqlite3` CLI | **Absent** | baseline probe |
| `python3-gi-cairo` | **Absent** | `dpkg-query` |

### Reproduce the baseline

```bash
# Ubuntu 26.04.1 LTS amd64, desktop session
sudo apt-get update
sudo apt-get install \
  python3 python3-venv python3-gi \
  gir1.2-gtk-4.0 gir1.2-adw-1 libgtk-4-1 libadwaita-1-0 libsqlite3-0

# The venv must see the system PyGObject bindings until pyproject packaging (Phase 03).
python3 -m venv --system-site-packages .venv
.venv/bin/python -c "import sqlite3; print(sqlite3.sqlite_version)"
/usr/bin/python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); from gi.repository import Gtk, Adw; print(Gtk.get_major_version(), Gtk.get_minor_version(), Adw.get_minor_version())"
dpkg-query -W -f='${Package} ${Version}\n' dpkg apt snapd packagekit appstream
```

Verify the recorded provider state with:

```bash
for tool in dpkg apt-get snap flatpak rpm pacman pkcon; do
  if command -v "$tool" >/dev/null; then echo "$tool: $("$tool" --version 2>&1 | head -n1)"; else echo "$tool: absent"; fi
done
```

If a package version has moved in the Ubuntu archive, install the captured versions explicitly or record a new baseline in the work log.

## Safety baseline

**All writes start untested and disabled.** At this phase AppDesk has no enabled package mutation path: no install, update, uninstall, cache cleanup, reset, force stop, or file deletion capability. The Installed tab reads dpkg without APT, Snap through the local snapd socket, and Flatpak through the optional Flatpak 1.0 introspection binding. Every write remains unavailable until its phase in the [Development Plan](docs/Development-Plan.md) passes and the corresponding support-matrix row is updated; unsupported providers and operations must stay disabled with a reason.

## Getting Started

Run `appdesk` to open the desktop shell. Search remembers text and focus by tab. Opening Installed starts independent Debian, Snap and Flatpak scans. Each source lists its own progress and errors. Settings shows coverage by installation root. Retry a failed source from either view or use Refresh to scan roots matching the selected sources and scopes. Each scan checks the entire root for new matches and restores the visible installation when possible. Cached rows for discovered roots are marked stale until refreshed. A failed scan keeps the last complete rows for that root visible. AppDesk stores this disposable cache in `$XDG_CACHE_HOME/appdesk/cache.db` (default `~/.cache/appdesk/cache.db`). Search by name or native ID. In Installed, select one or more sources, software types and scopes. Choices within each menu match any selected value. The menus and search must all match. Choose All in a menu to reset just that filter. APT identifies a managed database or known APT source, while DEB identifies package format. Selecting both shows each installation once. Select an Installed row to open its read-only details drawer. In the development build, right-click a row, use its ellipsis button, or press Shift+F10 or the Menu key on a focused row and choose Details. The menu keeps the selected installation even if the list is reordered. Press Escape or use the close button to return. Debian details show declared dependency constraints and positive dpkg protection flags where available. Unknown protection does not imply a package is safe to remove. For Flatpak apps, the Access section shows deployment requests, the merged static policy and individual overrides. Effective policy and overrides require the local Flatpak CLI. Portal grants and runtime access remain unknown. Residual rows represent leftover configuration. Open **Storage analysis** from the main menu for an on-demand, filtered, read-only breakdown of joined storage evidence: per-installation totals, largest consumers, source and software-type bars, shared references, coverage and recoverable-cache estimates. Selecting a row opens its details drawer. Partial scans are clearly labeled and claim no exact savings. Open **Duplicate applications** from the main menu to compare confirmed upstream matches and separate possible matches. Rows show each copy's version, source, scope, root and storage, and mark unknown running state and copies outside the current filters. Removal actions remain disabled. Use **← Installed** to return with the current search, filters and focus restored. Explore and Updates remain unavailable. Toggle dark mode in the header or Settings. AppDesk saves the theme in `$XDG_CONFIG_HOME/appdesk/preferences.json` (default `~/.config/appdesk/preferences.json`). Set `APPDESK_GUI_TESTS=1` on a GTK display to include window tests. Add `APPDESK_NATIVE_TESTS=1` on the reference Ubuntu host to compare the table against `/var/lib/dpkg/status`, local snapd and available Flatpak roots.
Use Ubuntu's Python with the Phase 01 runtime, python3-venv, python3-setuptools
and python3-wheel. System site packages expose the distribution's PyGObject.
Run from the repository root as a regular user.

```bash
/usr/bin/python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install --no-index --no-build-isolation -e .
appdesk
appdesk --smoke-test
python -m appdesk --smoke-test
python -m unittest discover -s tests -v
```

Both launchers print `AppDesk startup OK`. The test checks startup only.
Native providers remain disabled and require no bindings for this check.
The optional `dev` extra supplies graphify. Tests use the standard library.
