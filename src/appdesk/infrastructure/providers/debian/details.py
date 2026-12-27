"""One bounded dpkg-query read for a fully qualified local installation."""

import re
from time import monotonic

from appdesk.domain.software import Metadata
from appdesk.domain.identity import Partition
from .dpkg_inventory import DpkgReader
from .probe import DPKG_DATABASE


_FIELDS = ("Package", "Architecture", "Version", "db:Status-Status", "binary:Summary",
           "Maintainer", "Section", "Homepage", "Depends", "Pre-Depends", "Essential", "Protected")
_FORMAT = "".join("${" + field + r"}\n" for field in _FIELDS)


def read_details(item, cancelled, database=DPKG_DATABASE):
    key = item.key
    if (key.partition != Partition("host", "dpkg", "system", "system") or key.parallel_slot
            or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", key.native_instance)
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key.architecture)):
        raise ValueError("Unexpected dpkg identity")
    reader = DpkgReader(database, timeout=3, max_bytes=256 * 1024)
    target = f"{key.native_instance}:{key.architecture}"
    output = reader.query(monotonic() + reader.timeout, cancelled, _FORMAT, "--", target)
    if not output or cancelled():
        raise ValueError("No current dpkg evidence")
    fields = dict(zip(_FIELDS, output.splitlines(), strict=True))
    if (fields["Package"] != key.native_instance or fields["Architecture"] != key.architecture
            or fields["Version"] != (item.version or "")
            or fields["db:Status-Status"] in ("not-installed", "")
            or (fields["db:Status-Status"] == "config-files") == item.is_installed):
        raise ValueError("Installation changed")
    flags = [field for field in ("Essential", "Protected") if fields[field] == "yes"]
    return Metadata(description=fields["binary:Summary"], maintainer=fields["Maintainer"],
                    category=fields["Section"], website=fields["Homepage"],
                    dependencies=fields["Depends"], pre_dependencies=fields["Pre-Depends"],
                    protection="Protected · dpkg " + ", ".join(flags) if flags else None)
