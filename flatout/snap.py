"""Snaps: what one says about itself, how it is installed, and its feed.

snapd takes updates from Canonical's store and from nowhere else, so there is
no repository to add for a snap served here: it is downloaded and installed
with ``snap install --dangerous``, the flag that stands for "not checked by
the store", and the next version is installed over it the same way, keeping
its data and its connected interfaces. Nothing in a snap can be signed for
that either; the feed gives each file's SHA-256.

So that an app can say a newer version is out, each channel has a small feed,
``/snap/<remote>.json`` and ``/snap/<remote>-beta.json``, written on each
request from what is published. The app asks it; snapd never does.

A snap is a squashfs image that holds meta/snap.yaml. ``unsquashfs`` reads
that one file without unpacking the rest.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from . import repo
from .repo import RepoError

# snapd's own rules for names (snap/naming) and versions (snap/validate.go).
NAME_RE = re.compile(r"^(?=.{2,40}$)(?=.*[a-z])[a-z0-9]+(-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9:.+~-]{0,30}[A-Za-z0-9+~])?$")
PLUG_RE = re.compile(r"^[a-z](?:-?[a-z0-9])*$")
ARCHES = ("amd64", "arm64", "armhf", "i386", "ppc64el", "riscv64", "s390x", "all")
# What `uname -m` says, for a download address that fits either machine.
MACHINES = {"x86_64": "amd64", "aarch64": "arm64", "armv7l": "armhf", "i686": "i386", "ppc64le": "ppc64el"}
CONFINEMENTS = ("strict", "classic", "devmode")
YAML_LIMIT = 1 << 20


def sniff(head: bytes, filename: str) -> bool:
    """A squashfs image named .snap. The name decides because the same image
    could be anything else; read() then insists on a snap.yaml."""
    return head[:4] == b"hsqs" and filename.lower().endswith(".snap")


def read(path: Path) -> dict:
    """A snap's name, version, architecture and confinement, from its
    snap.yaml, as packages.py wants them."""
    try:
        text = repo.run(["unsquashfs", "-cat", str(path), "meta/snap.yaml"], stdout_only=True)
    except RepoError as err:
        raise RepoError("This isn't a snap: Flatout found no meta/snap.yaml in it.") from err
    try:
        # BaseLoader makes nothing but text, lists and mappings: an unquoted
        # version 1.20 stays 1.20, as snapd reads it.
        meta = yaml.load(text, Loader=yaml.BaseLoader) if len(text) <= YAML_LIMIT else None
    except (yaml.YAMLError, RecursionError):
        meta = None
    if not isinstance(meta, dict):
        raise RepoError("Flatout couldn't read the snap's meta/snap.yaml.")
    name, version = str(meta.get("name") or ""), str(meta.get("version") or "")
    if meta.get("type", "app") != "app":
        raise RepoError(f"This snap is a {meta['type']}, not an app.")
    if not NAME_RE.match(name) or not VERSION_RE.match(version):
        raise RepoError("The snap's meta/snap.yaml has no name or version snapd would accept.")
    given = meta.get("architectures") or ["all"]
    if not isinstance(given, list) or len(given) != 1 or given[0] not in ARCHES:
        raise RepoError("Build the snap for one architecture at a time, such as amd64 or arm64.")
    confinement = str(meta.get("confinement") or "strict")
    if confinement not in CONFINEMENTS:
        raise RepoError(f"{confinement} isn't a confinement snapd knows.")
    return {"name": name, "version": version, "evr": version, "arch": given[0],
            "summary": str(meta.get("summary") or "")[:500], "control": confinement,
            "filename": f"{name}_{version}_{given[0]}.snap"}


def sort_key(version: str) -> str:
    """A snap's version as Debian compares it. snapd doesn't rank versions,
    and 1.4.0-beta.1 is how a snap writes what Debian writes 1.4.0~beta.1."""
    return re.sub(r"-(?=[A-Za-z])", "~", version)


def install_command(base: str, rows: list) -> str:
    """The commands that download and install the newest of a snap. One line
    fits every machine when there is a build for more than one."""
    from .packages import download_name
    names = [download_name(r) for r in rows]
    if len(rows) > 1:
        # /download/ knows a snap by the machine's name too (packages.find_download).
        name = names[0].removesuffix(f"-{rows[0].arch}.snap") + "-$(uname -m).snap"
    else:
        name = names[0]
    # Every channel and version installs the same way, over the last.
    flags = "--dangerous" + {"classic": " --classic", "devmode": " --devmode"}.get(rows[0].control, "")
    return f"curl -fLO {base}/download/{name}\nsudo snap install {flags} ./{name}"


def connect_commands(name: str, plugs: str) -> list[str]:
    """`snap connect` for each plug the site's owner names, one per line:
    without the store's word for it, snapd connects only the harmless ones."""
    return [f"sudo snap connect {name}:{plug}" for plug in plugs.split() if PLUG_RE.match(plug)]


def feed_name(remote: str, channel: str = "stable") -> str:
    return f"{remote}{'-beta' if channel == 'beta' else ''}.json"


def feed(channel: str, base: str) -> dict | None:
    """What an installed app reads to learn of a newer version: the newest
    snap for each architecture. The beta's gives the release once that is
    newer, as every other format's does. None with nothing published."""
    from .models import Package
    from .packages import newest_first
    channels = ("stable", "beta") if channel == "beta" else ("stable",)
    live = newest_first(Package.query.filter(Package.format == "snap", Package.status == "live",
                                             Package.channel.in_(channels)).all())
    if not live:
        return None
    # The one uploaded most recently, when several snaps are published.
    name = max(live, key=lambda r: (r.published_at or r.created_at, r.id)).name
    newest: dict = {}
    for pkg in live:
        if pkg.name == name:
            newest.setdefault(pkg.arch, pkg)
    return {"name": name, "channel": channel, "files": [
        {"arch": pkg.arch, "version": pkg.version, "channel": pkg.channel, "confinement": pkg.control,
         "url": f"{base}/snap/{pkg.id}/{Path(pkg.path).name}", "size": pkg.size, "sha256": pkg.sha256,
         "published_at": (pkg.published_at or pkg.created_at).isoformat() + "Z"}
        for _, pkg in sorted(newest.items())]}
