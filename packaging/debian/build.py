"""Assemble a reproducible, unprivileged preview package from the source tree."""

import argparse
import os
from pathlib import Path
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DEBIAN = ROOT / "packaging/debian"


def build(output, version=None):
    control = (DEBIAN / "control").read_text()
    original = next(line.split()[1] for line in control.splitlines() if line.startswith("Version:"))
    if version is None:
        version = original
    subprocess.run(["dpkg", "--validate-version", version], check=True)
    output.mkdir(exist_ok=True, parents=True)
    package = output / f"appdesk_{version}_all.deb"
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        (stage / "DEBIAN").mkdir()
        (stage / "DEBIAN/control").write_text(control.replace(f"Version: {original}", f"Version: {version}"))
        files = {DEBIAN / "appdesk": "usr/bin/appdesk",
                 ROOT / "packaging/desktop/appdesk.desktop": "usr/share/applications/appdesk.desktop"}
        for pattern in ("**/*.py", "infrastructure/persistence/migrations/cache/*.sql"):
            for source in (ROOT / "src/appdesk").glob(pattern):
                files[source] = Path("usr/share/appdesk") / source.relative_to(ROOT / "src")
        for source, relative in files.items():
            target = stage / relative
            target.parent.mkdir(exist_ok=True, parents=True)
            copyfile(source, target)
        for path in [stage, *stage.rglob("*")]:
            path.chmod(0o755 if path.is_dir() or path == stage / "usr/bin/appdesk" else 0o644)
        subprocess.run(["dpkg-deb", "--root-owner-group", "--build", stage, package],
                       env={"SOURCE_DATE_EPOCH": "1704067200", **os.environ}, check=True)
    return package


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/debian")
    parser.add_argument("--version", help="Alternate version for disposable upgrade tests")
    args = parser.parse_args()
    build(args.output, args.version)
