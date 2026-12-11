"""Flatout on GitHub: links to its releases and issues, and whether a release
is newer.

GitHub is asked only when an admin presses Check for updates in Settings >
About (or calls GET /api/v1/updates), never in the background. The
repository is the one SOURCE_URL names; with none, or one that isn't on
GitHub, About shows none of this.
"""
from __future__ import annotations

import re

import requests
from flask import current_app

from . import __version__

_REPO = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?")
_SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?")
HEADERS = {"User-Agent": f"Flatout/{__version__}", "Accept": "application/vnd.github+json"}


class Unavailable(Exception):
    """GitHub couldn't be asked, or didn't answer with a list of releases."""


def repo() -> str | None:
    """SOURCE_URL's "owner/name", if it is a GitHub repository."""
    match = _REPO.fullmatch(current_app.config["SOURCE_URL"])
    return match.group(1) if match else None


def repo_page(page: str) -> str | None:
    """The repository's "releases" or "issues" page. Releases are linked as the
    list rather than one version's page, which is missing for a version not
    released yet and for a beta once the next one replaces it."""
    name = repo()
    return f"https://github.com/{name}/{page}" if name else None


def _rank(version: str) -> tuple | None:
    """A sort key in SemVer's order, or None for a tag that isn't a version."""
    match = _SEMVER.fullmatch(version)
    if not match:
        return None
    *numbers, pre = match.groups()
    # A prerelease comes before its release; numbers in it before words.
    parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")] if pre else []
    return (*map(int, numbers), not pre, parts)


def newer_than(current: str, tags: list[str]) -> str | None:
    """The newest of the tags, if it is newer than the current version. A beta
    follows betas and stable releases; a stable version only stable ones."""
    ranked = [(rank, tag) for tag in tags if (rank := _rank(tag)) and ("-" in current or "-" not in tag)]
    if not ranked:
        return None
    rank, tag = max(ranked)
    return tag.removeprefix("v") if rank > _rank(current) else None


def check(name: str) -> str | None:
    """The newest release of owner/name newer than this one, or None."""
    try:
        resp = requests.get(f"https://api.github.com/repos/{name}/releases", headers=HEADERS, timeout=10)
        resp.raise_for_status()
        tags = [release["tag_name"] for release in resp.json()]
    except (requests.RequestException, ValueError, KeyError, TypeError) as err:
        raise Unavailable from err
    return newer_than(__version__, tags)
