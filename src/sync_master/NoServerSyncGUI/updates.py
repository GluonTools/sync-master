"""Whether there is a newer version: asked to GitHub at most once a day, and only if Settings allows it.

The request says nothing about the user, the version used or the files. Nothing is downloaded or installed: the
window links to the releases page.
"""
import json
import os
import re
import urllib.request
from importlib.metadata import PackageNotFoundError, version

LATEST = "https://api.github.com/repos/GluonTools/sync-master/releases/latest"     # without pre-releases
DOWNLOAD_PAGE = "https://github.com/GluonTools/sync-master/releases/latest"
EVERY = 24 * 3600           # seconds
OFF = "SYNC_MASTER_NO_UPDATE_CHECK"     # environment variable, for automatic runs


def app_version() -> str:
    try:
        return version("automatall-sync-master")
    except PackageNotFoundError:
        return ""


def _parts(text):
    """(1, 2, 3) for "1.2.3" or "v1.2.3", None for anything else."""
    found = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})", text) if isinstance(text, str) else None
    return tuple(map(int, found.groups())) if found else None


def is_newer(found, current) -> bool:
    found, current = _parts(found), _parts(current)
    return bool(found and current and found > current)


def _fetch() -> bytes:
    request = urllib.request.Request(LATEST, headers={"User-Agent": "sync-master",
                                                      "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read(1024 * 1024)


def latest_version() -> str:
    """The version of the latest release. Raises OSError or ValueError when it cannot be known."""
    tag = json.loads(_fetch()).get("tag_name")
    if _parts(tag) is None:
        raise ValueError(f"not a version: {tag!r}")
    return tag.removeprefix("v")


def is_due(checked_at, now) -> bool:
    """Not asked in the last day. A date in the future (the clock was wrong) does not stop it."""
    return OFF not in os.environ and not (isinstance(checked_at, (int, float)) and 0 <= now - checked_at < EVERY)
