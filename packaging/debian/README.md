# AppDesk read-only preview

The qualification target is Ubuntu 26.04 amd64. The payload is architecture-independent Python.
Use a regular user and the distribution Python. Building requires dpkg and Python 3.14.
From the checkout root run

```sh
python3 packaging/debian/build.py
desktop-file-validate packaging/desktop/appdesk.desktop
dpkg-deb --info build/debian/appdesk_0.1.0~dev0+preview28.1_all.deb
python3 tests/scenarios/benchmark.py build/debian/appdesk_0.1.0~dev0+preview28.1_all.deb
```

The last command needs a GTK display and the runtime dependencies in
[control](control). It extracts the package into a temporary directory. Two
fresh processes open the same synthetic SQLite cache while live discovery
is stalled. Each measures time from script start through imports, window
creation and first cached rows in the mapped Installed table. Search p95 is
the 19th sorted duration of 20 synchronous search dispatches, including
table updates. These measurements exclude interpreter startup, typing
debounce and compositor presentation. They do not measure a cold disk boot.

## Disposable VM checks

Use two fresh Ubuntu guests with the runtime dependencies, a desktop user
and GTK display. Leave Snap absent on both. Leave Flatpak absent on the
clean guest. On the second guest provide the optional Flatpak binding,
one local user deployment and an unrelated Debian package such as tree.
Use separate guest snapshots. Never run AppDesk as root.

For an upgrade fixture, build the same source at a lower version on the host.

```sh
python3 packaging/debian/build.py --version 0.1.0~dev0+preview28.0 --output build/upgrade
```

Copy both DEBs and [preview.py](../../tests/scenarios/preview.py) to each
guest. In a shell belonging to the guest desktop user, run the following
commands. For the populated guest replace `set --` with
`set -- --flatpak-ref app/org.example.AppDeskTest/x86_64/stable` or the
full ref of the deployed test app. Use a clean dpkg database without
residual configuration records for the exact installed-key comparison.

```sh
set -eu
set --
state=$(mktemp -d)
export XDG_CACHE_HOME="$state/cache" XDG_CONFIG_HOME="$state/config"
dpkg-query -W > "$state/before"
sudo dpkg -i appdesk_0.1.0~dev0+preview28.0_all.deb
appdesk --smoke-test
/usr/bin/python3 -IB preview.py cold "$@"
sudo dpkg -i appdesk_0.1.0~dev0+preview28.1_all.deb
appdesk --smoke-test
/usr/bin/python3 -IB preview.py cached "$@"
sudo dpkg -r appdesk
test ! -e /usr/bin/appdesk
test -f "$XDG_CONFIG_HOME/appdesk/preferences.json"
test -f "$XDG_CACHE_HOME/appdesk/cache.db"
dpkg-query -W > "$state/after"
diff "$state/before" "$state/after"
```

The launcher checks exercise the installed entry point. The scenario uses
the installed MainWindow with the native inventory sources, switches to
Installed, checks provider diagnostics and verifies the second process sees
the saved theme and cached rows. During the cached launch the scenario
holds the live dpkg read for up to nine seconds until the first stale dpkg
rows appear. This isolates cache timing from a fast live scan. It then waits
for actual provider results and compares identities. The lower version tests package replacement
and state retention. Schema migration has separate coverage in test_cache.py.
Keep package changes confined to the disposable guests.
