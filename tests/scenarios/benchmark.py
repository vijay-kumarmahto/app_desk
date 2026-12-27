"""Run two fresh processes against the same isolated 10,000-record cache."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
with TemporaryDirectory() as directory:
    stage = Path(directory)
    env = dict(os.environ, XDG_CACHE_HOME=str(stage / "cache"), XDG_CONFIG_HOME=str(stage / "config"))
    subprocess.run(["dpkg-deb", "--extract", sys.argv[1], stage], check=True)
    subprocess.run(["/usr/bin/python3", "-IB", here / "seed.py", stage], env=env, check=True)
    for _ in range(2):
        subprocess.run(["/usr/bin/python3", "-IB", here / "preview.py", "benchmark", "--root", stage],
                       env=env, check=True, timeout=40)
