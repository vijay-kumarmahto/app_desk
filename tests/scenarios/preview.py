"""Exercise a staged or installed AppDesk in a fresh GTK process, as a regular user."""

from time import perf_counter
started = perf_counter()

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cold", "cached", "benchmark"))
    parser.add_argument("--root", type=Path, default=Path("/"))
    parser.add_argument("--flatpak-ref", help="Expected user deployment in the populated guest")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Run as the VM desktop user")
    sys.path.insert(0, str(args.root.resolve() / "usr/share/appdesk"))
    from appdesk.bootstrap import build_inventory, build_sources
    from appdesk.infrastructure.persistence.preferences import Preferences
    from appdesk.infrastructure.persistence.sqlite import cache_path
    from appdesk.presentation.main_window import Adw, MainWindow
    from gi.repository import GLib

    app = Adw.Application()
    app.register()
    prefs = Preferences()
    benchmark = args.mode == "benchmark"
    inventory = build_inventory() if benchmark else build_sources()
    gate = Event()
    if args.mode == "cold":
        assert not cache_path().exists(), "Use an empty XDG cache for a cold launch"
    else:
        if benchmark:
            service = inventory
        else:
            assert cache_path().is_file() and prefs.load_dark(), "Missing retained user state"
            service = inventory[0].resolve(1, None)[0][0]
        # A fast live read can win the race against the lower-priority cache
        # idle callback. Pause only the dpkg reader after the real cache read.
        resolve = service.registry.resolve

        def delayed(*args):
            gate.wait(9)
            return resolve(*args)

        service.registry.resolve = delayed

    window = MainWindow(app, prefs, inventory)
    page = window.stack.get_child_by_name("installed")
    timings = {}

    def changed(*_):
        if page.rows.get_n_items() and page.get_mapped():
            timings.setdefault("first_rows_ms", round(1000 * (perf_counter() - started), 1))
            if any(key.partition.provider == "dpkg" for key in page.stale):
                timings.setdefault("cached_rows_ms", round(1000 * (perf_counter() - started), 1))
                if not benchmark:
                    gate.set()

    page.rows.connect("items-changed", changed)
    window.present()
    window.stack.set_visible_child_name("installed")
    loop = GLib.MainLoop()

    def ready():
        if benchmark:
            done = page._page.total == 10000 and bool(page.stale)
        else:
            done = all(source.report is not None for source in page.sources)
        if done and page.get_mapped():
            loop.quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    GLib.timeout_add(10, ready)
    GLib.timeout_add_seconds(30, loop.quit)
    loop.run()
    assert not ready(), "Inventory timed out"
    assert "first_rows_ms" in timings, page.warning.get_text()
    if args.mode != "cold":
        assert "cached_rows_ms" in timings, timings
    if not benchmark:
        deb, snap, flatpak = page.sources[:3]
        assert deb.report.complete, deb.summary
        expected = subprocess.check_output(
            ["dpkg-query", "-W", "-f=${Package}:${Architecture}\\n"], text=True).splitlines()
        actual = {f"{r.key.native_instance}:{r.key.architecture}" for r in deb.rows()[0]}
        assert actual == set(expected), actual.symmetric_difference(expected)
        assert "appdesk:all" in actual
        for source in (snap, flatpak):
            if source is flatpak and args.flatpak_ref:
                assert any(r.key.native_instance == args.flatpak_ref and r.key.partition.root_id == "user"
                           for r in source.rows()[0]), source.summary
            else:
                assert not source.report.complete and source.report.reason in page.warning.get_text()
        timings["coverage"] = {s.source.label: s.summary for s in page.sources}
        if args.mode == "cold":
            prefs.save_dark(True)
    timings["records"] = page._page.total
    samples = []
    for text in (("sample-000", "sample-099", "missing", "sample") if benchmark
                 else ("appdesk", "python", "missing", "lib")) * 5:
        before = perf_counter()
        window.search.set_text(text)
        window.search.emit("activate")
        samples.append((perf_counter() - before) * 1000)
        if text == "missing":
            assert page._page.total == 0
        else:
            assert page._page.total > 0, text
    timings["search_p95_ms"] = round(sorted(samples)[18], 1)
    print(json.dumps({"mode": args.mode, **timings}), flush=True)
    window.destroy()
    if benchmark:
        gate.set()


if __name__ == "__main__":
    main()
