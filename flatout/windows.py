"""Windows apps and WinSparkle: what an upload says about itself, and the
appcast a Windows app checks.

WinSparkle (https://winsparkle.org) is Sparkle for Windows. It reads the
same appcast format and checks the same EdDSA signature, Ed25519 over the
whole file, so Flatout signs a Windows upload with the Sparkle key
(sparkle.py) and writes its feeds like the Mac ones:

    /winsparkle/appcast.xml        the stable channel
    /winsparkle/appcast-beta.xml   the stable and beta channels together

Each item's enclosure says which Windows it is for (sparkle:os), since
WinSparkle takes the first newest item for its own processor: windows-x64,
windows-arm64 or windows-x86. That is the app's processor, not the
installer's: an Inno Setup or NSIS installer is a 32-bit program whatever it
installs, so a name that says x64 or arm64 wins over an installer's own
machine.

An upload is an .exe (a PE executable: its VERSIONINFO resource gives the
version, its header the machine, both read here) or an .msi (a Windows
Installer database: msiinfo, from msitools, reads its Property table and
summary information).
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

from .repo import RepoError

FEEDS = {"stable": "appcast.xml", "beta": "appcast-beta.xml"}
ARCHES = ("x86_64", "aarch64", "i386")
# What WinSparkle calls each processor in sparkle:os, and what people do.
OS = {"x86_64": "windows-x64", "aarch64": "windows-arm64", "i386": "windows-x86"}
ARCH_NAMES = {"x86_64": "x64", "aarch64": "Arm64", "i386": "32-bit x86"}
MACHINES = {0x8664: "x86_64", 0xAA64: "aarch64", 0xA641: "aarch64", 0x14C: "i386"}
# An msi's Template names its platform.
PLATFORMS = {"x64": "x86_64", "amd64": "x86_64", "arm64": "aarch64", "intel": "i386"}
TYPES = {"exe": "application/vnd.microsoft.portable-executable", "msi": "application/x-msi"}
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
# The class of a Windows Installer database's root storage, {000C1084-0000-0000-C000-000000000046}.
MSI_CLSID = bytes.fromhex("84100c0000000000c000000000000046")
RT_VERSION = 16
VERSION_MAX = 1 << 16     # a VERSIONINFO resource bigger than this is no VERSIONINFO


# ———————————————————————————— What a file is ————————————————————————————

def kind_of(name: str) -> str:
    """exe or msi, by a file's name."""
    low = (name or "").lower()
    return "exe" if low.endswith(".exe") else "msi" if low.endswith(".msi") else ""


def _pe_header(f) -> dict | None:
    """A PE file's COFF header, or None for anything else: an MZ stub alone
    (a DOS program) is not one."""
    f.seek(0)
    dos = f.read(64)
    if len(dos) < 64 or dos[:2] != b"MZ":
        return None
    at = struct.unpack_from("<I", dos, 0x3C)[0]
    if at > 1 << 20:
        return None
    f.seek(at)
    head = f.read(24)
    if len(head) < 24 or head[:4] != b"PE\0\0":
        return None
    machine, sections, _, _, _, opt_size, flags = struct.unpack_from("<HHIIIHH", head, 4)
    return {"at": at, "machine": machine, "sections": sections, "opt_size": opt_size, "dll": bool(flags & 0x2000)}


def _is_msi(f, filename: str) -> bool:
    """A compound file whose root storage is a Windows Installer database,
    or one named .msi (a tool that leaves the class empty)."""
    f.seek(0)
    head = f.read(512)
    if len(head) < 512 or head[:8] != OLE:
        return False
    shift = struct.unpack_from("<H", head, 0x1E)[0]
    first = struct.unpack_from("<I", head, 0x30)[0]
    if 7 <= shift <= 16 and first < 0xFFFFFFFA:
        f.seek((first + 1) << shift)
        root = f.read(128)
        if len(root) == 128 and root[0x50:0x60] == MSI_CLSID:
            return True
    return kind_of(filename) == "msi"


def sniff(path: Path, filename: str = "") -> str:
    """exe, msi or "" for anything else. A DLL is no app to install."""
    with open(path, "rb") as f:
        head = f.read(8)
        if head[:2] == b"MZ":
            pe = _pe_header(f)
            return "exe" if pe and not pe["dll"] else ""
        if head == OLE and _is_msi(f, filename):
            return "msi"
    return ""


# — An executable: the version resource, through the section table.

def _sections(f, pe: dict) -> list[tuple[int, int, int]]:
    f.seek(pe["at"] + 24 + pe["opt_size"])
    out = []
    for _ in range(min(pe["sections"], 96)):
        raw = f.read(40)
        if len(raw) < 40:
            break
        vsize, va, rsize, roff = struct.unpack_from("<IIII", raw, 8)
        out.append((va, max(vsize, rsize), roff))
    return out


def _offset(sections, rva: int) -> int | None:
    for va, size, raw in sections:
        if va <= rva < va + size:
            return raw + rva - va
    return None


def _resource_root(f, pe: dict) -> int | None:
    """Where the resource directory starts in the file."""
    f.seek(pe["at"] + 24)
    opt = f.read(pe["opt_size"])
    if len(opt) < 2:
        return None
    magic = struct.unpack_from("<H", opt, 0)[0]
    dirs = {0x10B: 96, 0x20B: 112}.get(magic)
    if dirs is None or len(opt) < dirs + 3 * 8:
        return None
    rva, size = struct.unpack_from("<II", opt, dirs + 2 * 8)
    return _offset(_sections(f, pe), rva) if rva and size else None


def _entries(f, at: int) -> list[tuple[int, int]]:
    """A resource directory's entries: (name or id, offset)."""
    f.seek(at)
    head = f.read(16)
    if len(head) < 16:
        return []
    named, ids = struct.unpack_from("<HH", head, 12)
    raw = f.read(8 * min(named + ids, 256))
    return [struct.unpack_from("<II", raw, i) for i in range(0, len(raw) - 7, 8)]


def _version_resource(f, pe: dict) -> bytes:
    """The bytes of the first VERSIONINFO: type 16, its first name, its first language."""
    root = _resource_root(f, pe)
    if root is None:
        return b""
    entry = next((off for ident, off in _entries(f, root) if ident == RT_VERSION), None)
    for _ in range(2):   # the name, then the language
        if entry is None or not entry & 0x80000000:
            return b""
        found = _entries(f, root + (entry & 0x7FFFFFFF))
        entry = found[0][1] if found else None
    if entry is None or entry & 0x80000000:
        return b""
    f.seek(root + entry)
    raw = f.read(16)
    if len(raw) < 16:
        return b""
    rva, size = struct.unpack_from("<II", raw, 0)
    at = _offset(_sections(f, pe), rva)
    if at is None or not 0 < size <= VERSION_MAX:
        return b""
    f.seek(at)
    return f.read(size)


def _align(n: int) -> int:
    return (n + 3) & ~3


def _blocks(data: bytes, at: int, end: int):
    """The blocks of a VERSIONINFO, each (key, type, value start, value
    length, children start, end): a length, a value length, a type, a key in
    UTF-16, then the value and the children, each on four bytes."""
    while at + 6 <= end:
        length, value_len, kind = struct.unpack_from("<HHH", data, at)
        stop = min(at + length, end)
        if length < 6:
            return
        k = at + 6
        while k + 1 < stop and data[k:k + 2] != b"\0\0":
            k += 2
        key = data[at + 6:k].decode("utf-16-le", "replace")
        value = _align(k + 2)
        size = value_len * 2 if kind == 1 else value_len
        yield key, kind, value, size, _align(value + size), stop
        at = _align(stop)


def _strings(data: bytes) -> dict:
    """The StringFileInfo's strings (English first) and VS_FIXEDFILEINFO's versions."""
    out: dict = {}
    for key, _kind, value, size, children, end in _blocks(data, 0, len(data)):
        if key != "VS_VERSION_INFO":
            break
        if size >= 52 and struct.unpack_from("<I", data, value)[0] == 0xFEEF04BD:
            fms, fls, pms, pls = struct.unpack_from("<IIII", data, value + 8)
            out["fixed_file"] = _dotted(fms, fls)
            out["fixed_product"] = _dotted(pms, pls)
        tables = []
        for name, _, _, _, inner, stop in _blocks(data, children, end):
            if name == "StringFileInfo":
                tables += [(table[:4] != "0409", inner2, stop2)
                           for table, _, _, _, inner2, stop2 in _blocks(data, inner, stop)]
        for _, inner, stop in sorted(tables, key=lambda t: t[0]):
            for name, _, start, _, _, stop2 in _blocks(data, inner, stop):
                text = data[start:stop2].decode("utf-16-le", "ignore").split("\0", 1)[0].strip()
                out.setdefault(name, text)
        break
    return out


def _dotted(ms: int, ls: int) -> str:
    parts = (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
    return ".".join(map(str, parts)) if any(parts) else ""


def read_exe(path: Path) -> dict:
    with open(path, "rb") as f:
        pe = _pe_header(f)
        if pe is None:
            return {"problem": "it isn't a Windows program"}
        strings = _strings(_version_resource(f, pe))
    version = next((v for v in (_version(strings.get("ProductVersion")), _version(strings.get("FileVersion")),
                                 strings.get("fixed_product"), strings.get("fixed_file")) if v), "")
    out = {"version": version, "name": strings.get("ProductName", ""), "company": strings.get("CompanyName", ""),
           "arch": MACHINES.get(pe["machine"], "")}
    if not version:
        out["problem"] = "it has no version resource (VERSIONINFO) with a ProductVersion or FileVersion"
    return out


def _version(text: str | None) -> str:
    """A version string as WinSparkle compares it: 1, 4, 0, 0 is 1.4.0.0,
    and anything after the version itself (a space, a word) is left off."""
    text = re.sub(r"\s*,\s*", ".", (text or "").strip())
    match = re.match(r"[vV]?([0-9][A-Za-z0-9._+-]{0,59})", text)
    return match.group(1) if match else ""


# — An installer package: msiinfo reads the database.

def _msiinfo(*args: str) -> str:
    from . import repo
    return repo.run(["msiinfo", *args], stdout_only=True, timeout=300)


def read_msi(path: Path) -> dict:
    """ProductVersion and ProductName from the Property table, the platform
    from the summary information's Template (x64;1033)."""
    props = {}
    for line in _msiinfo("export", str(path), "Property").splitlines()[3:]:
        key, _, value = line.partition("\t")
        props[key.strip()] = value.strip()
    template = ""
    for line in _msiinfo("suminfo", str(path)).splitlines():
        if line.lower().startswith("template:"):
            template = line.split(":", 1)[1].strip()
    platform = template.split(";", 1)[0].strip().lower()
    out = {"version": _version(props.get("ProductVersion")), "name": props.get("ProductName", ""),
           "company": props.get("Manufacturer", ""), "arch": PLATFORMS.get(platform, "")}
    if not out["version"]:
        out["problem"] = "its Property table has no ProductVersion"
    return out


def read(path: Path, kind: str) -> dict:
    """What a Windows upload says about itself. Keys, each possibly empty:
    version, name, company, arch, and problem: why the version couldn't be
    read."""
    try:
        return read_exe(path) if kind == "exe" else read_msi(path)
    except (OSError, struct.error, ValueError) as err:
        return {"problem": f"it couldn't be read ({err})"}


def win_arch(given: str) -> str:
    """An architecture by Flatout's names, from what an upload or its name
    says, the way Windows names them too: x64 and amd64, arm64, x86 and
    win32. "" for unknown."""
    low = (given or "").lower()
    if re.search(r"arm64|aarch64", low):
        return "aarch64"
    if re.search(r"x86[_-]?64|x64|amd64|win64", low):
        return "x86_64"
    if re.search(r"(^|[^a-z0-9])(x86|i[3-6]86|win32|ia32)([^a-z0-9]|$)", low):
        return "i386"
    return ""


def download_name(filename: str, version: str, arch: str) -> str:
    """A Windows upload's download name: its file name without the version,
    any character a URL would escape made a dash, and the architecture
    added. My App Setup 1.2.0.exe becomes My-App-Setup-x86_64.exe."""
    kind = kind_of(filename)
    stem = filename[:-4] if kind else filename
    if version:
        stem = re.sub(r"[-_. ]?[vV]?" + re.escape(version), "", stem, count=1)
    stem = re.sub(r"[^A-Za-z0-9._+~-]+", "-", stem).strip("-._") or "App"
    if arch and not win_arch(stem):
        stem = f"{stem}-{arch}"
    return f"{stem}.{kind or 'exe'}"


def served_name(filename: str) -> str:
    """The file's own name, the version kept, made safe for a URL."""
    kind = kind_of(filename)
    stem = filename[:-4] if kind else filename
    return (re.sub(r"[^A-Za-z0-9._+~-]+", "-", stem).strip("-._") or "App") + f".{kind or 'exe'}"


def read_upload(pkg, src: Path, original: str, log: list) -> dict:
    """A Windows upload's version and machine, what the upload gave first,
    then what the file says, then its name. Its version is what WinSparkle
    compares, so it is the package's own (evr) as well."""
    from . import packages, sparkle
    kind = sniff(src, original)
    meta = read(src, kind)
    version = pkg.version or meta.get("version") or packages.guess_version(original)
    if not version:
        raise RepoError(f"Flatout couldn't read this installer's version: {meta.get('problem') or 'unknown'}. "
                        "Upload it again with the version the app reports to WinSparkle.")
    if not sparkle.BUILD_RE.match(version):
        raise RepoError(f"{version} isn't a version WinSparkle can compare. Give it as numbers and dots, "
                        "such as 1.4.2.")
    if not pkg.version and meta.get("version"):
        log.append(f"Read {meta.get('name') or 'the app'} {meta['version']} from its "
                   f"{'version resource' if kind == 'exe' else 'Property table'}.")
    arch = _arch(pkg.arch, meta.get("arch", ""), original, log)
    if not original or kind_of(original) != kind:
        original = f"{meta.get('name') or 'App'}-{version}.{kind}"
    name = pkg.name or download_name(original, version if version in original else packages.guess_version(original),
                                     arch)
    if not packages.NAME_RE.match(name):
        raise RepoError("Give the download a name of letters, digits, dots, dashes and underscores, such as "
                        "MyApp-x86_64.exe.")
    return {"name": name, "version": version, "evr": version, "arch": arch,
            "summary": " ".join(filter(None, (meta.get("company"), meta.get("name"))))[:500],
            "control": kind, "filename": served_name(original)}


def _arch(given: str, read_arch: str, original: str, log: list) -> str:
    if given:
        arch = win_arch(given) or (given if given in ARCHES else "")
        if not arch:
            raise RepoError(f"{given} isn't a Windows architecture. Give x86_64 (x64), aarch64 (arm64) or i386 "
                            "(x86).")
        return arch
    named = win_arch(original)
    if read_arch == "i386" and named and named != "i386":
        # The installer is 32-bit, the app it installs needn't be.
        return named
    if read_arch == "i386" and not named:
        log.append("The installer is a 32-bit program, so the appcast offers it to 32-bit apps. If the app it "
                   "installs is 64-bit, upload it again with its architecture, or with x64 in its name.")
    return read_arch or named or "x86_64"


# ———————————————————————————— The appcast ————————————————————————————

def feed_url(base: str, channel: str = "stable") -> str:
    return f"{base}/winsparkle/{FEEDS[channel]}"


def items(channels: tuple[str, ...]) -> list:
    """The published Windows builds the feed offers, newest first: of one
    version for one processor, a single file, the .exe before the .msi."""
    import functools
    from .models import Package
    rows = Package.query.filter(Package.format == "windows", Package.channel.in_(channels),
                                Package.status.in_(("live", "superseded"))).all()
    chosen: dict[tuple, object] = {}
    for row in rows:
        key = (row.evr, row.arch)
        rank = (row.control != "exe", row.channel != "stable", -row.id)
        best = chosen.get(key)
        if best is None or rank < (best.control != "exe", best.channel != "stable", -best.id):
            chosen[key] = row

    def cmp(x, y):
        from .sparkle import compare
        return compare(x.evr, y.evr) or (ARCHES.index(y.arch) if y.arch in ARCHES else 9) - \
            (ARCHES.index(x.arch) if x.arch in ARCHES else 9)

    return sorted(chosen.values(), key=functools.cmp_to_key(cmp), reverse=True)


def _item(pkg, base: str) -> tuple[list, dict]:
    """A build's own lines in the feed, and its enclosure."""
    filename = Path(pkg.path).name
    attrs = {"url": f"{base}/windows/{pkg.id}/{filename}", "type": TYPES.get(pkg.control, "application/octet-stream"),
             "sparkle:os": OS.get(pkg.arch, "windows")}
    if pkg.control == "msi":
        # Without a window to answer, but showing its progress.
        attrs["sparkle:installerArguments"] = "/passive"
    return [], attrs


def appcast(channel: str, base: str) -> str:
    from . import sparkle
    return sparkle.render_feed(channel, base, items(("stable", "beta") if channel == "beta" else ("stable",)),
                               lambda pkg: _item(pkg, base))


def info(base: str) -> dict:
    """What the admin and the API show: the feeds, and the lines a Windows
    app needs, in its resource file or in code, for WinSparkle."""
    from .sparkle import public_key
    public = public_key()
    resource = calls = None
    if public:
        resource = (f'FeedURL   APPCAST  {{"{feed_url(base)}"}}\n'
                    f'EdDSAPub  EDDSA    {{"{public}"}}')
        calls = (f'win_sparkle_set_appcast_url("{feed_url(base)}");\n'
                 f'win_sparkle_set_eddsa_public_key("{public}");\n'
                 "win_sparkle_init();")
    return {"public_key": public or None, "appcast_url": feed_url(base), "beta_appcast_url": feed_url(base, "beta"),
            "resource": resource, "calls": calls}
