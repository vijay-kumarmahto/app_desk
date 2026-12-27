import unittest
from pathlib import Path


DOCS = Path(__file__).resolve().parents[1] / "docs"


def check(data):
    rows = {}
    for line in data.splitlines():
        if line.startswith("| B") and not line.startswith("| Build "):
            b,p,r,a,s,e = map(str.strip,line.strip("|").split("|"))
            key = b,p,r,a
            assert all(key) and key not in rows and e
            if key in {
                ("B1", "dpkg", "system", "Installed inventory"),
                ("B1", "snapd", "snap-host", "Installed inventory"),
                ("B1", "Flatpak", "user", "Installed inventory"),
            }:
                assert s == "read-only"
            else:
                assert s in {"untested", "unsupported"}
            rows[key] = s
    for p,r in [('dpkg','system'),('APT','system'),('snapd','snap-host')]+[('Flatpak',r) for r in ('user','system','named-system')]:
        for a in ('Installed inventory','Details','Check updates','Apply selected updates','Catalog install'):
            assert ('B1',p,r,a) in rows
    assert data.count('Proposed, not approved') >= 7
    assert (DOCS / "LLD.md").read_text().split('#### F14a')[1].split('**Acceptance** — ')[1].splitlines()[0] in data
    return len(rows)

class SupportMatrixTest(unittest.TestCase):
    def test_phase28_snapshot(self):
        """Only the three preview inventory combinations have passed the packaging checks."""
        doc = (DOCS / "Support-Matrix.md").read_text()
        self.assertGreaterEqual(check(doc), 101)
        for status in ("validated", "read-only"):
            with self.subTest(status=status), self.assertRaises(AssertionError):
                check(doc.replace("| untested |", f"| {status} |", 1))
