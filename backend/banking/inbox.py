"""Bank notices delivered as files.

In production Amazon SES receives mail for <token>@INBOUND_EMAIL_DOMAIN and stores each message
in S3; a timer on the server (infra/server/inbound-sync.sh) moves new messages into
BANK_INBOX_DIR/new. Locally any raw .eml file put into new/ works the same way.

Each file is claimed by renaming it into processing/ (atomic, so overlapping runs never take the
same file), then moved to done/ when stored (or already known) or to failed/ when it is not a
notice of a supported bank or not for any organization. A file left in processing/ by a crash is
returned to new/ after an hour; reading a notice twice is harmless.
"""

import logging
import os
import time
from pathlib import Path

from django.conf import settings

from . import services

log = logging.getLogger(__name__)

STALE_AFTER = 3600  # seconds in processing/ before a file is retried
KEEP = {"done": 30 * 86400, "failed": 90 * 86400}  # the notice itself is kept in the database


def _dirs(root: Path) -> dict[str, Path]:
    dirs = {name: root / name for name in ("new", "processing", "done", "failed")}
    for path in dirs.values():
        path.mkdir(parents=True, exist_ok=True)
    return dirs


def _housekeeping(dirs: dict[str, Path], now: float) -> None:
    for path in dirs["processing"].iterdir():
        if now - path.stat().st_mtime > STALE_AFTER:
            os.replace(path, dirs["new"] / path.name)
    for name, keep in KEEP.items():
        for path in dirs[name].iterdir():
            if now - path.stat().st_mtime > keep:
                path.unlink(missing_ok=True)


def fetch(directory: str | Path | None = None) -> dict[str, int]:
    """Process every file in new/. Returns counts for the log."""
    counts = {"new": 0, "known": 0, "failed": 0}
    root = directory or settings.BANK_INBOX_DIR
    if not root:
        return counts
    dirs = _dirs(Path(root))
    now = time.time()
    _housekeeping(dirs, now)
    for path in sorted(dirs["new"].iterdir()):
        claimed = dirs["processing"] / path.name
        try:
            os.replace(path, claimed)
        except FileNotFoundError:  # Another run took it.
            continue
        os.utime(claimed)
        try:
            _, created = services.ingest(claimed.read_bytes())
        except services.BankError as exc:
            log.warning("Bank notice %s not processed: %s", path.name, exc)
            services.record_rejected(claimed.read_bytes(), "inbox", str(exc))
            counts["failed"] += 1
            os.replace(claimed, dirs["failed"] / path.name)
            continue
        counts["new" if created else "known"] += 1
        os.replace(claimed, dirs["done"] / path.name)
    return counts
