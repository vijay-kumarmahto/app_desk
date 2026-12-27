"""Create one complete 10,000-row SQLite baseline in a disposable cache."""

import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "usr/share/appdesk"))
from appdesk.bootstrap import build_inventory
from appdesk.domain.evidence import Coverage, ReadPage
from appdesk.domain.identity import InstallKey
from appdesk.domain.software import Installation, InstallationState
from appdesk.infrastructure.persistence.sqlite import cache_path

if not os.path.isabs(os.environ.get("XDG_CACHE_HOME", "")) or cache_path().exists():
    raise SystemExit("Set XDG_CACHE_HOME to a new temporary directory")
service = build_inventory()
root = service.partition
generation = service.cache.begin(root, lambda: False, None)
rows = tuple(Installation(key=InstallKey(root, name, "amd64"), name=name, version="1",
                          revision="1", origin=None, input_format="deb", software_type="Library",
                          scope="system", state=InstallationState.INSTALLED, verified=True,
                          generation=generation)
             for name in (f"sample-{i:05}" for i in range(10000)))
assert service.cache.publish(ReadPage(root, generation, "all", Coverage.COMPLETE, rows),
                             generation, lambda: False)
