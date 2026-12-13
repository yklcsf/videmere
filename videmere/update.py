"""Asks GitHub for the latest release. Sends nothing about the user."""
from __future__ import annotations

import json
import re
import urllib.request

from . import APP_NAME, __version__

GITHUB_REPO = "yklcsf/videmere"
VERSION = re.compile(r"v?(\d+)\.(\d+)(?:\.(\d+))?")


def version_key(version: str) -> tuple[int, ...] | None:
    """Sort key for YY.N.D versions, where a missing fix number means 0 (27.1 == 27.1.0)."""
    m = VERSION.fullmatch(version.strip())
    if not m:
        return None
    year, number, fix = m.groups()
    return int(year), int(number), int(fix or 0)


def is_newer(candidate: str, current: str = __version__) -> bool:
    new, old = version_key(candidate), version_key(current)
    return bool(new and old and new > old)


def check(timeout: float = 5.0) -> tuple[str, str] | None:
    """Returns (version, release page) if a newer release exists; None otherwise or when offline."""
    api = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": APP_NAME}
    request = urllib.request.Request(api, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
        tag, url = data["tag_name"], data["html_url"]
    except (OSError, ValueError, KeyError):
        return None
    return (tag.lstrip("v"), url) if is_newer(tag) else None
