"""Windows apps and WinSparkle: reading an .exe's version resource and an
.msi's properties, publishing them, the appcasts and the addresses
WinSparkle fetches.

The programs here are built below: a PE header, a section table and a
.rsrc section with a VERSIONINFO resource, the parts Flatout reads. An
installer package is a compound file whose root says it is one; msiinfo's
answers are stood in for, and a real package is built with msibuild where
msitools is installed (the Docker image).
"""
import base64
import io
import shutil
import struct
import subprocess
import uuid
from xml.etree import ElementTree

import pytest

from flatout import packages, sparkle, windows
from flatout.models import Package, db

NS = {"sparkle": sparkle.NS}
AMD64, ARM64, I386 = 0x8664, 0xAA64, 0x14C


def h(csrf):
    return {"X-CSRF": csrf}


# ———————————————————————————— Building files ————————————————————————————

def block(key: str, value: bytes = b"", children=(), kind: int = 0) -> bytes:
    """One VERSIONINFO block: its length, its value's length (in characters
    for text), its type, its key in UTF-16, then the value and the children,
    each on four bytes."""
    data = (key + "\0").encode("utf-16-le")
    data += b"\0" * ((-(6 + len(data))) % 4) + value
    if children:
        data += b"\0" * ((-(6 + len(data))) % 4)
        for child in children:
            data += child + b"\0" * ((-len(child)) % 4)
    value_len = len(value) // 2 if kind == 1 else len(value)
    return struct.pack("<HHH", 6 + len(data), value_len, kind) + data


def version_info(strings: dict | None, fixed=(1, 4, 0, 0)) -> bytes:
    a, b, c, d = fixed
    ms, ls = (a << 16) | b, (c << 16) | d
    fixed_info = struct.pack("<13I", 0xFEEF04BD, 0x10000, ms, ls, ms, ls, 0x3F, 0, 4, 1, 0, 0, 0)
    children = []
    if strings:
        table = block("040904b0", children=[block(k, (v + "\0").encode("utf-16-le"), kind=1)
                                            for k, v in strings.items()], kind=1)
        children.append(block("StringFileInfo", children=[table], kind=1))
    children.append(block("VarFileInfo", children=[block("Translation", struct.pack("<HH", 0x409, 1200))], kind=1))
    return block("VS_VERSION_INFO", fixed_info, children)


def pe(machine=AMD64, strings=None, fixed=(1, 4, 0, 0), resource=True, dll=False) -> bytes:
    """A Windows program: a DOS header, the PE header, an optional header
    with the resource directory, and a .rsrc section holding the resource
    tree (type 16, name 1, language 0x409) and its VERSIONINFO."""
    if strings is None:
        strings = {"CompanyName": "Example", "ProductName": "My App", "ProductVersion": "1.4.0",
                   "FileVersion": "1.4.0.0"}
    va, raw = 0x1000, 0x200
    if resource:
        info = version_info(strings, fixed)
        directory = struct.pack("<IIHHHH", 0, 0, 0, 0, 0, 1)
        rsrc = (directory + struct.pack("<II", 16, 0x80000018) +
                directory + struct.pack("<II", 1, 0x80000030) +
                directory + struct.pack("<II", 0x409, 0x48) +
                struct.pack("<IIII", va + 0x58, len(info), 0, 0) + info)
    else:
        rsrc = b"\0" * 16
    pe32 = machine == I386
    opt = bytearray(224 if pe32 else 240)
    struct.pack_into("<H", opt, 0, 0x10B if pe32 else 0x20B)
    dirs = 96 if pe32 else 112
    struct.pack_into("<I", opt, dirs - 4, 16)
    if resource:
        struct.pack_into("<II", opt, dirs + 16, va, len(rsrc))
    size = len(rsrc) + (-len(rsrc)) % 0x200
    coff = struct.pack("<HHIIIHH", machine, 1, 0, 0, 0, len(opt), 0x2022 if dll else 0x22)
    section = struct.pack("<8sIIIIIIHHI", b".rsrc", len(rsrc), va, size, raw, 0, 0, 0, 0, 0x40000040)
    dos = bytearray(64)
    dos[:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 64)
    head = bytes(dos) + b"PE\0\0" + coff + bytes(opt) + section
    return head + b"\0" * (raw - len(head)) + rsrc + b"\0" * (size - len(rsrc))


def msi(clsid=windows.MSI_CLSID) -> bytes:
    """The start of a compound file: its header, and a directory sector
    whose root entry carries the class of a Windows Installer database."""
    header = bytearray(512)
    header[:8] = windows.OLE
    struct.pack_into("<HHHH", header, 0x18, 0x3E, 3, 0xFFFE, 9)
    struct.pack_into("<I", header, 0x30, 0)
    root = bytearray(512)
    root[:20] = "Root Entry".encode("utf-16-le")
    root[0x50:0x60] = clsid
    return bytes(header) + bytes(root) + b"\0" * 1024


@pytest.fixture()
def msiinfo(monkeypatch):
    """msiinfo, stood in for: the Property table and summary information it
    would print, which a test can change."""
    answers = {"version": "2.0.1", "template": "x64;1033", "name": "My App"}

    def fake(*args):
        if args[0] == "export":
            return (f"Property\tValue\ns72\tl0\nProperty\tProperty\nProductName\t{answers['name']}\n"
                    f"ProductVersion\t{answers['version']}\nManufacturer\tExample\n")
        return f"Title: Installation Database\nAuthor: Example\nTemplate: {answers['template']}\n"

    monkeypatch.setattr(windows, "_msiinfo", fake)
    real = packages.tools
    monkeypatch.setattr(packages, "tools", lambda: dict(real(), msi=True))
    return answers


def upload(client, csrf, data: bytes, filename: str, **fields):
    form = {"file": (io.BytesIO(data), filename), **fields}
    return client.post("/api/v1/packages", data=form, headers=h(csrf), content_type="multipart/form-data")


@pytest.fixture()
def run_jobs(app):
    from flatout import jobs
    return lambda: jobs.run_all_queued(app)


def published(client, csrf, run_jobs, data, filename, **fields):
    resp = upload(client, csrf, data, filename, **fields)
    assert resp.status_code == 202, resp.get_json()
    run_jobs()
    pkg = client.get(f"/api/v1/packages/{resp.get_json()['package']['id']}").get_json()["package"]
    assert pkg["status"] in ("live", "superseded"), pkg
    return pkg


def failed(client, csrf, run_jobs, data, filename, **fields):
    resp = upload(client, csrf, data, filename, **fields)
    assert resp.status_code == 202, resp.get_json()
    run_jobs()
    pkg = client.get(f"/api/v1/packages/{resp.get_json()['package']['id']}").get_json()["package"]
    assert pkg["status"] == "failed", pkg
    return pkg


def feed(client, channel="stable"):
    resp = client.get(f"/winsparkle/{windows.FEEDS[channel]}")
    assert resp.status_code == 200
    assert resp.headers["Cache-Control"] == "no-store"
    return ElementTree.fromstring(resp.data).find("channel")


def versions(channel_el):
    return [i.findtext("sparkle:version", namespaces=NS) for i in channel_el.findall("item")]


def attr(enclosure, name):
    return enclosure.get(f"{{{sparkle.NS}}}{name}")


# ———————————————————————————— What a file is ————————————————————————————

def test_programs_and_installer_packages_are_known_from_inside(tmp_path):
    cases = {"Setup.exe": (pe(), "exe"), "app.bin": (pe(ARM64), "exe"),
             "MyApp.msi": (msi(), "msi"), "download": (msi(), "msi"),
             # A tool that leaves the class empty: the name says what it is.
             "Other.msi": (msi(clsid=bytes(16)), "msi")}
    for name, (data, kind) in cases.items():
        f = tmp_path / name
        f.write_bytes(data)
        assert packages.sniff(f, name) == "windows", name
        assert windows.sniff(f, name) == kind, name
    others = {
        # A DOS program: MZ, but no PE header where it points.
        "OLD.EXE": b"MZ" + bytes(62) + b"\0" * 64,
        # A library is no app to install.
        "helper.dll": pe(dll=True),
        # A compound file that isn't an installer, such as an old Word document.
        "letter.doc": msi(clsid=bytes(16)),
    }
    for name, data in others.items():
        f = tmp_path / name
        f.write_bytes(data)
        assert packages.sniff(f, name) == "file", name


def test_the_version_resource_and_machine_are_read(tmp_path):
    f = tmp_path / "a.exe"
    f.write_bytes(pe())
    assert {k: v for k, v in windows.read(f, "exe").items()} == \
        {"version": "1.4.0", "name": "My App", "company": "Example", "arch": "x86_64"}
    # The old way of writing a version, with commas; a FileVersion alone.
    f.write_bytes(pe(ARM64, strings={"FileVersion": "1, 4, 2, 0"}))
    meta = windows.read(f, "exe")
    assert (meta["version"], meta["arch"]) == ("1.4.2.0", "aarch64")
    # Words after the version are left off.
    f.write_bytes(pe(strings={"ProductVersion": "3.1.0 (beta)"}))
    assert windows.read(f, "exe")["version"] == "3.1.0"
    # No strings: the fixed version; a 32-bit program.
    f.write_bytes(pe(I386, strings={}, fixed=(2, 0, 1, 0)))
    meta = windows.read(f, "exe")
    assert (meta["version"], meta["arch"]) == ("2.0.1.0", "i386")
    # No version resource at all.
    f.write_bytes(pe(resource=False))
    meta = windows.read(f, "exe")
    assert meta["version"] == "" and "VERSIONINFO" in meta["problem"] and meta["arch"] == "x86_64"
    # A damaged one says why, never raises.
    f.write_bytes(pe()[:300])
    assert windows.read(f, "exe")["problem"]


def test_an_installer_package_is_read_with_msiinfo(tmp_path, msiinfo):
    f = tmp_path / "a.msi"
    f.write_bytes(msi())
    assert windows.read(f, "msi") == {"version": "2.0.1", "name": "My App", "company": "Example", "arch": "x86_64"}
    for template, arch in (("Arm64;1033", "aarch64"), ("Intel;1033", "i386"), ("x64", "x86_64")):
        msiinfo["template"] = template
        assert windows.read(f, "msi")["arch"] == arch
    msiinfo["version"] = ""
    assert "ProductVersion" in windows.read(f, "msi")["problem"]


MSITOOLS = pytest.mark.skipif(not (shutil.which("msibuild") and shutil.which("msiinfo")), reason="needs msitools")


def real_msi(path, version="3.2.1", template="x64;1033"):
    """A Windows Installer database made by msibuild, with a Property table."""
    idt = path.with_name("Property.idt")
    idt.write_text("Property\tValue\ns72\tl0\nProperty\tProperty\nProductName\tMy App\n"
                   f"ProductVersion\t{version}\nProductCode\t{{{str(uuid.uuid4()).upper()}}}\nManufacturer\tExample\n")
    # msibuild takes the summary and a table in two runs, not one.
    subprocess.run(["msibuild", str(path), "-s", "My App", "Example", template, "{" + str(uuid.uuid4()).upper() + "}"],
                   check=True, capture_output=True)
    subprocess.run(["msibuild", str(path), "-i", str(idt)], check=True, capture_output=True)
    return path.read_bytes()


@MSITOOLS
def test_a_real_installer_package_is_read(app, tmp_path):
    f = tmp_path / "MyApp.msi"
    real_msi(f)
    assert windows.sniff(f, "renamed.bin") == "msi"
    with app.app_context():   # msiinfo runs as every tool does, through repo.run
        meta = windows.read(f, "msi")
    assert (meta["version"], meta["name"], meta["arch"]) == ("3.2.1", "My App", "x86_64")


@MSITOOLS
def test_a_real_installer_package_is_published(client, csrf, admin, run_jobs, tmp_path):
    data = real_msi(tmp_path / "MyApp.msi", "3.3.0", "Arm64;1033")
    pkg = published(client, csrf, run_jobs, data, "MyApp-3.3.0.msi")
    assert (pkg["name"], pkg["version"], pkg["arch"], pkg["winsparkle"]["kind"]) == \
        ("MyApp-aarch64.msi", "3.3.0", "aarch64", "msi")
    enclosure = feed(client).find("item/enclosure")
    assert attr(enclosure, "os") == "windows-arm64"
    assert client.get(enclosure.get("url")[len("http://localhost"):]).data == data


@pytest.mark.parametrize("given,expected", [
    ("x64", "x86_64"), ("amd64", "x86_64"), ("arm64", "aarch64"), ("x86", "i386"), ("win32", "i386"),
    ("MyApp-1.0-win64.exe", "x86_64"), ("MyApp-1.0-x86.exe", "i386"), ("MyApp-1.0-x86_64.exe", "x86_64"),
    ("MyApp.exe", ""),
])
def test_windows_names_its_machines_its_own_way(given, expected):
    assert windows.win_arch(given) == expected


@pytest.mark.parametrize("filename,version,arch,expected", [
    ("My App Setup 1.4.0.exe", "1.4.0", "x86_64", "My-App-Setup-x86_64.exe"),
    ("MyApp-1.4.0-x64.msi", "1.4.0", "x86_64", "MyApp-x64.msi"),
    ("MyApp_v2.0_arm64.exe", "2.0", "aarch64", "MyApp_arm64.exe"),
])
def test_a_windows_app_is_named_without_its_version(filename, version, arch, expected):
    assert windows.download_name(filename, version, arch) == expected


# ———————————————————————————— Publishing and the appcast ————————————————————————————

def test_an_uploaded_program_is_in_the_appcast(client, csrf, admin, run_jobs, app):
    data = pe()
    pkg = published(client, csrf, run_jobs, data, "MyApp-Setup-1.4.0.exe", notes="**Faster** sync.")
    assert (pkg["format"], pkg["name"], pkg["version"], pkg["evr"], pkg["arch"], pkg["summary"]) == \
        ("windows", "MyApp-Setup-x86_64.exe", "1.4.0", "1.4.0", "x86_64", "Example My App")
    assert pkg["winsparkle"]["kind"] == "exe" and pkg["winsparkle"]["os"] == "windows-x64"
    assert "Made a Sparkle signing key" in pkg["job"]["log"] and "EdDSAPub" in pkg["job"]["log"]
    assert "Read My App 1.4.0 from its version resource" in pkg["job"]["log"]
    repo = client.get("/api/v1/repo").get_json()
    public = repo["winsparkle"]["public_key"]
    assert public == repo["sparkle"]["public_key"]
    assert repo["winsparkle"]["appcast_url"].endswith("/winsparkle/appcast.xml")
    assert f'EdDSAPub  EDDSA    {{"{public}"}}' in repo["winsparkle"]["resource"]
    assert 'FeedURL   APPCAST  {"http://localhost/winsparkle/appcast.xml"}' in repo["winsparkle"]["resource"]
    assert f'win_sparkle_set_eddsa_public_key("{public}");' in repo["winsparkle"]["calls"]
    assert repo["packages"]["windows"]["stable"][0]["arch_name"] == "x64"

    item = feed(client).find("item")
    assert item.findtext("sparkle:version", namespaces=NS) == "1.4.0"
    assert "<strong>Faster</strong>" in item.findtext("description")
    enclosure = item.find("enclosure")
    assert attr(enclosure, "os") == "windows-x64"
    assert attr(enclosure, "installerArguments") is None
    assert enclosure.get("type") == "application/vnd.microsoft.portable-executable"
    assert int(enclosure.get("length")) == len(data)
    url = enclosure.get("url")
    assert url.endswith(f"/windows/{pkg['id']}/MyApp-Setup-1.4.0.exe")
    signature = attr(enclosure, "edSignature")
    assert signature == pkg["winsparkle"]["ed_signature"]
    with app.app_context():
        assert sparkle.verify(packages.root() / f"windows/stable/{pkg['id']}/MyApp-Setup-1.4.0.exe", signature,
                              sparkle.public_key())

    # The file at the feed's address is the one signed, and never changes.
    resp = client.get(url[url.index("/windows/"):])
    assert resp.status_code == 200 and resp.data == data
    assert resp.headers["Content-Type"] == "application/vnd.microsoft.portable-executable"
    assert "immutable" in resp.headers["Cache-Control"]
    assert client.get(f"/windows/{pkg['id']}/other.exe").status_code == 404
    assert client.get(f"/macos/{pkg['id']}/MyApp-Setup-1.4.0.exe").status_code == 404
    # And the site's address always gives the newest, under a name without the version.
    resp = client.get("/download/MyApp-Setup-x86_64.exe")
    assert resp.data == data and resp.headers["Cache-Control"] == "no-cache"
    assert resp.headers["Content-Type"] == "application/vnd.microsoft.portable-executable"
    assert "MyApp-Setup-1.4.0.exe" in resp.headers["Content-Disposition"]
    assert [p["id"] for p in client.get("/api/v1/packages?format=windows").get_json()["packages"]] == [pkg["id"]]


def test_what_the_upload_says_wins(client, csrf, admin, run_jobs):
    pkg = published(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe", version="1.4.0.7", arch="arm64",
                    name="MyApp-Preview.exe")
    assert (pkg["version"], pkg["evr"], pkg["arch"], pkg["name"]) == ("1.4.0.7", "1.4.0.7", "aarch64",
                                                                      "MyApp-Preview.exe")
    assert "Read My App" not in pkg["job"]["log"]
    # A 32-bit installer of a 64-bit app: the name's x64 wins.
    pkg = published(client, csrf, run_jobs, pe(I386), "MyApp-1.4.0-x64-setup.exe")
    assert (pkg["arch"], pkg["name"], pkg["winsparkle"]["os"]) == ("x86_64", "MyApp-x64-setup.exe", "windows-x64")
    # With nothing to say otherwise, a 32-bit installer is for 32-bit Windows, and the log says how to change it.
    pkg = published(client, csrf, run_jobs, pe(I386, strings={"ProductVersion": "1.5.0"}), "Other-1.5.0.exe")
    assert (pkg["arch"], pkg["name"], pkg["winsparkle"]["os"]) == ("i386", "Other-i386.exe", "windows-x86")
    assert "32-bit program" in pkg["job"]["log"]
    pkg = failed(client, csrf, run_jobs, pe(), "MyApp-1.6.0.exe", arch="universal")
    assert "isn't a Windows architecture" in pkg["error"]


def test_a_program_without_a_version_needs_one(client, csrf, admin, run_jobs):
    pkg = failed(client, csrf, run_jobs, pe(resource=False), "MyApp.exe")
    assert "VERSIONINFO" in pkg["error"] and "version" in pkg["error"]
    # Its name may say it, or the upload.
    assert published(client, csrf, run_jobs, pe(resource=False), "MyApp-2.1.0.exe")["version"] == "2.1.0"
    assert published(client, csrf, run_jobs, pe(resource=False), "MyApp.exe", version="2.2.0")["name"] == \
        "MyApp-x86_64.exe"
    pkg = failed(client, csrf, run_jobs, pe(resource=False), "MyApp.exe", version="two point three")
    assert "WinSparkle can compare" in pkg["error"]


def test_an_installer_package_installs_without_questions(client, csrf, admin, run_jobs, msiinfo):
    pkg = published(client, csrf, run_jobs, msi(), "MyApp-2.0.1.msi")
    assert (pkg["format"], pkg["name"], pkg["version"], pkg["arch"], pkg["winsparkle"]["kind"]) == \
        ("windows", "MyApp-x86_64.msi", "2.0.1", "x86_64", "msi")
    enclosure = feed(client).find("item/enclosure")
    assert attr(enclosure, "installerArguments") == "/passive"
    assert enclosure.get("type") == "application/x-msi"
    resp = client.get("/download/MyApp-x86_64.msi")
    assert resp.status_code == 200 and resp.headers["Content-Type"] == "application/x-msi"
    # The same version as a program beside it: the feed offers one of them, the program.
    published(client, csrf, run_jobs, pe(strings={"ProductVersion": "2.0.1"}), "MyApp-2.0.1.exe")
    items = feed(client).findall("item")
    assert len(items) == 1 and attr(items[0].find("enclosure"), "installerArguments") is None


def test_an_installer_package_needs_msiinfo(client, csrf, admin, run_jobs, monkeypatch):
    real = packages.tools
    monkeypatch.setattr(packages, "tools", lambda: dict(real(), msi=False))
    resp = upload(client, csrf, msi(), "MyApp-2.0.1.msi")
    assert resp.status_code == 503 and "msiinfo" in resp.get_json()["error"]
    # A program needs nothing.
    assert upload(client, csrf, pe(), "MyApp-1.4.0.exe").status_code == 202


def test_a_version_already_there_is_refused(client, csrf, admin, run_jobs):
    published(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe")
    pkg = failed(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe")
    assert "WinSparkle only installs a higher version" in pkg["error"]
    # Another machine's build of the same version is another file.
    assert published(client, csrf, run_jobs, pe(ARM64), "MyApp-1.4.0-arm64.exe")["name"] == "MyApp-arm64.exe"


def test_the_feed_offers_newest_first_for_each_windows(client, csrf, admin, run_jobs):
    published(client, csrf, run_jobs, pe(strings={"ProductVersion": "1.10.0"}), "MyApp-1.10.0.exe")
    published(client, csrf, run_jobs, pe(strings={"ProductVersion": "1.9.0"}), "MyApp-1.9.0.exe")
    published(client, csrf, run_jobs, pe(ARM64, strings={"ProductVersion": "1.10.0"}), "MyApp-1.10.0-arm64.exe")
    items = feed(client).findall("item")
    assert [(i.findtext("sparkle:version", namespaces=NS), attr(i.find("enclosure"), "os")) for i in items] == \
        [("1.10.0", "windows-x64"), ("1.10.0", "windows-arm64"), ("1.9.0", "windows-x64")]
    # The site offers the newest of each.
    live = client.get("/api/v1/repo").get_json()["packages"]["windows"]["stable"]
    assert [(f["name"], f["version"], f["arch_name"]) for f in live] == \
        [("MyApp-x86_64.exe", "1.10.0", "x64"), ("MyApp-arm64.exe", "1.10.0", "Arm64")]


def test_the_beta_feed_has_both_channels_and_the_stable_one_only_stable(client, csrf, admin, run_jobs):
    published(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe")
    beta = published(client, csrf, run_jobs, pe(strings={"ProductVersion": "1.5.0-beta.1"}),
                     "MyApp-1.5.0-beta.1.exe", channel="beta")
    assert versions(feed(client)) == ["1.4.0"]
    beta_feed = feed(client, "beta")
    assert beta_feed.findtext("title").endswith("(beta)")
    assert versions(beta_feed) == ["1.5.0-beta.1", "1.4.0"]
    assert client.get("/download/beta/MyApp-x86_64.exe").status_code == 200
    # Promoted, the build is on stable too, signed the same, and listed once in the beta feed.
    resp = client.post("/api/v1/packages/promote", json={"from": "beta", "to": "stable", "format": "windows"},
                       headers=h(csrf))
    assert resp.status_code == 202
    run_jobs()
    assert versions(feed(client)) == ["1.5.0-beta.1", "1.4.0"]
    assert versions(feed(client, "beta")) == ["1.5.0-beta.1", "1.4.0"]
    promoted = client.get(f"/api/v1/packages/{resp.get_json()['promoted'][0]['package']['id']}").get_json()["package"]
    assert promoted["winsparkle"]["ed_signature"] == beta["winsparkle"]["ed_signature"]
    assert client.post("/api/v1/packages/promote", json={"from": "beta", "to": "stable"},
                       headers=h(csrf)).status_code == 409


def test_withdrawing_takes_a_build_out_of_the_feed(client, csrf, admin, run_jobs):
    published(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe")
    newer = published(client, csrf, run_jobs, pe(strings={"ProductVersion": "1.4.1"}), "MyApp-1.4.1.exe")
    assert client.post(f"/api/v1/packages/{newer['id']}/withdraw", headers=h(csrf)).status_code == 202
    run_jobs()
    log = client.get(f"/api/v1/packages/{newer['id']}").get_json()["package"]["job"]["log"]
    assert "WinSparkle never goes back" in log and "New downloads get 1.4.0." in log
    assert versions(feed(client)) == ["1.4.0"]
    assert client.get(f"/windows/{newer['id']}/MyApp-1.4.1.exe").status_code == 404
    assert client.get("/download/MyApp-x86_64.exe").status_code == 200


def test_a_new_key_signs_the_windows_builds_again(client, csrf, admin, run_jobs, app):
    data = pe()
    published(client, csrf, run_jobs, data, "MyApp-1.4.0.exe")
    seed = base64.b64encode(bytes(range(32))).decode()
    resp = client.post("/api/v1/sparkle/key", json={"action": "import", "key": seed, "replace": True}, headers=h(csrf))
    assert resp.status_code == 200 and resp.get_json()["job"]["kind"] == "sparkle-sign"
    public = resp.get_json()["sparkle"]["public_key"]
    run_jobs()
    job = client.get(f"/api/v1/jobs/{resp.get_json()['job']['id']}").get_json()["job"]
    assert "Signed 1 Windows build with the Sparkle key." in job["log"]
    signature = attr(feed(client).find("item/enclosure"), "edSignature")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    Ed25519PublicKey.from_public_bytes(base64.b64decode(public)).verify(base64.b64decode(signature), data)
    assert client.get("/api/v1/repo").get_json()["winsparkle"]["public_key"] == public


def test_feeds_and_downloads_count_installs(app, client, csrf, admin, run_jobs):
    from flatout.models import StatDay
    pkg = published(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe")
    feed(client)
    feed(client)
    path = f"/windows/{pkg['id']}/MyApp-1.4.0.exe"
    client.get(path)
    client.get(path, headers={"Range": "bytes=100-"})   # a download resumed: not another one
    with app.app_context():
        row = StatDay.query.filter_by(metric="pkgcheck", target="windows-stable").one()
        assert (row.uniques, row.hits) == (1, 2)
        pull = StatDay.query.filter_by(metric="pkgpull", target=str(pkg["id"])).one()
        assert pull.hits == 1
    stats = client.get("/api/v1/stats").get_json()
    assert any(f["format"] == "windows" and f["installs"] == 1 for f in stats["formats"])
    assert any(r["format"] == "windows" and r["channel"] == "stable" for r in stats["packages"]["repositories"])


def test_the_feeds_and_files_are_not_the_site(client, admin):
    assert client.get("/winsparkle/other.xml").status_code == 404
    assert client.get("/windows/999/App.exe").status_code == 404
    assert client.get("/winsparkle/appcast.xml").status_code == 200
    assert client.get("/winsparkle/appcast-beta.xml").status_code == 200


# ———————————————————————————— The site ————————————————————————————

def site_page(client, csrf):
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    client.patch("/api/v1/site/status", json={"status": "published"}, headers=h(csrf))
    return client.get("/").get_data(as_text=True)


def section(page, method):
    out = page[page.index(f'data-method="{method}"'):]
    return out[:out.index("</section>")]


def test_the_install_dialog_offers_the_windows_app(app, client, csrf, admin, run_jobs, msiinfo):
    published(client, csrf, run_jobs, pe(), "MyApp-1.4.0.exe")
    published(client, csrf, run_jobs, pe(ARM64), "MyApp-1.4.0-arm64.exe")
    # An RPM beside it, so the dialog lists its formats.
    from flatout.models import utcnow
    with app.app_context():
        db.session.add(Package(format="rpm", channel="stable", name="myapp", version="1.4.0", evr="1.4.0-1",
                               arch="x86_64", status="live", path="rpm/stable/packages/myapp-1.4.0-1.x86_64.rpm",
                               published_at=utcnow()))
        db.session.commit()
    page = site_page(client, csrf)
    windows_section = section(page, "windows")
    assert "/download/MyApp-x86_64.exe" in windows_section and "/download/MyApp-arm64.exe" in windows_section
    assert "follow the installer" in windows_section
    assert "Which one?" not in windows_section   # only programs, nothing to choose between
    chips = page[page.index('value="windows"'):]
    chips = chips[:chips.index("</label>")]
    assert ('<span class="method__arches"><span class="arch-chip" data-arch="x86_64">x64</span>'
            '<span class="arch-chip" data-arch="aarch64">Arm64</span></span>') in chips
    # An installer package beside them: a line says which is which.
    msiinfo["version"] = "1.4.0"
    published(client, csrf, run_jobs, msi(), "MyApp-1.4.0.msi")
    page = client.get("/").get_data(as_text=True)
    windows_section = section(page, "windows")
    assert "/download/MyApp-x86_64.msi" in windows_section
    assert "Which one?" in windows_section
    # Switched off, the dialog leaves it out.
    resp = client.patch("/api/v1/site", json={"install": {"windows_method": False}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    assert 'data-method="windows"' not in site_page(client, csrf)


def test_windows_is_not_a_page_address(client, csrf, admin):
    resp = client.patch("/api/v1/site", json={"pages": [{"slug": "winsparkle", "title": "Feeds", "body": "x"}]},
                        headers=h(csrf))
    assert resp.status_code == 422
    assert any("used by Flatout itself" in e["message"] for e in resp.get_json()["errors"])
