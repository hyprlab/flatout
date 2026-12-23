"""Snaps: reading one, publishing it, the addresses it is fetched from and
the feed an installed one asks for a newer version.

A real snap is a squashfs image, so the tests that read one need mksquashfs
and unsquashfs (squashfs-tools), which the Docker image has
(tools/test-in-docker.sh). The rest stand in for the reading.
"""
import io
import shutil
import subprocess

import pytest

from flatout import packages, snap
from flatout.models import Package, db
from flatout.repo import RepoError

SQUASHFS = pytest.mark.skipif(not (shutil.which("mksquashfs") and shutil.which("unsquashfs")),
                              reason="needs squashfs-tools (tools/test-in-docker.sh)")
MAGIC = b"hsqs" + b"\0" * 60


def h(csrf):
    return {"X-CSRF": csrf}


@pytest.fixture()
def run_jobs(app):
    from flatout import jobs
    return lambda: jobs.run_all_queued(app)


@pytest.fixture()
def pretend(monkeypatch):
    """A snap is its file name: gnomish_1.2.0_amd64.snap. The upload keeps
    that name to itself, so the content repeats it after the magic."""
    def read(path):
        name, version, arch = path.read_bytes()[len(MAGIC):].decode().split("_")
        return {"name": name, "version": version, "evr": version, "arch": arch, "summary": "", "control": "strict",
                "filename": f"{name}_{version}_{arch}.snap"}
    monkeypatch.setattr(snap, "read", read)
    have = packages.tools()
    monkeypatch.setattr(packages, "tools", lambda: {**have, "snap": True})


def upload(client, csrf, version, arch="amd64", channel="stable", name="gnomish"):
    body = MAGIC + f"{name}_{version}_{arch}".encode()
    return client.post("/api/v1/packages", headers=h(csrf), content_type="multipart/form-data",
                       data={"file": (io.BytesIO(body), f"{name}_{version}_{arch}.snap"), "channel": channel})


# ———————————————————————————— What a snap is ————————————————————————————

def test_a_snap_is_a_squashfs_image_named_so(tmp_path):
    image = tmp_path / "x"
    image.write_bytes(MAGIC)
    assert packages.sniff(image, "app_1.0_amd64.snap") == "snap"
    assert packages.sniff(image, "disk.squashfs") == "file"
    image.write_bytes(b"not an image")
    assert packages.sniff(image, "app_1.0_amd64.snap") == "file"


@pytest.mark.parametrize("older,newer", [
    ("1.9.0", "1.10.0"), ("1.4.0-beta.1", "1.4.0"), ("1.4.0-beta.2", "1.4.0-beta.10"), ("1.4.0~rc1", "1.4.0"),
    ("1.3.9", "1.4.0-beta.1"), ("1.4.0", "1.4.0-2"),
])
def test_a_beta_ranks_before_its_release(older, newer):
    assert packages.compare_deb(snap.sort_key(older), snap.sort_key(newer)) < 0


def meta(tmp_path, monkeypatch, text):
    monkeypatch.setattr(snap.repo, "run", lambda *a, **k: text)
    return snap.read(tmp_path / "x.snap")


def test_its_snap_yaml_says_what_it_is(tmp_path, monkeypatch):
    info = meta(tmp_path, monkeypatch, "name: gnomish\nversion: 1.20\nsummary: Little helper\n"
                                       "architectures: [arm64]\nconfinement: strict\n")
    assert info == {"name": "gnomish", "version": "1.20", "evr": "1.20", "arch": "arm64", "summary": "Little helper",
                    "control": "strict", "filename": "gnomish_1.20_arm64.snap"}


@pytest.mark.parametrize("text,said", [
    ("- not\n- a mapping\n", "couldn't read"),
    ("name: [", "couldn't read"),
    ("!!python/object/apply:os.system ['true']", "couldn't read"),
    ("name: gnomish\n", "no name or version"),
    ("name: ../../etc\nversion: '1'\n", "no name or version"),
    ("name: gnomish\nversion: ../1\n", "no name or version"),
    ("name: core99\nversion: '1'\ntype: base\n", "is a base"),
    ("name: gnomish\nversion: '1'\narchitectures: [amd64, arm64]\n", "one architecture"),
    ("name: gnomish\nversion: '1'\narchitectures: [../x]\n", "one architecture"),
    ("name: gnomish\nversion: '1'\nconfinement: loose\n", "isn't a confinement"),
])
def test_a_snap_yaml_snapd_would_refuse_is_refused(tmp_path, monkeypatch, text, said):
    with pytest.raises(RepoError, match=said):
        meta(tmp_path, monkeypatch, text)


# ———————————————————————————— Publishing ————————————————————————————

def test_a_snap_is_published_and_fetched(client, csrf, admin, run_jobs, pretend):
    resp = upload(client, csrf, "1.2.0")
    assert resp.status_code == 202, resp.get_json()
    assert upload(client, csrf, "1.2.0", "arm64").status_code == 202
    run_jobs()
    rows = client.get("/api/v1/packages?format=snap").get_json()["packages"]
    assert {(r["name"], r["version"], r["arch"], r["status"]) for r in rows} == {
        ("gnomish", "1.2.0", "amd64", "live"), ("gnomish", "1.2.0", "arm64", "live")}
    assert rows[0]["snap"] == {"confinement": "strict"}

    dl = client.get("/download/gnomish-amd64.snap")
    assert dl.status_code == 200 and dl.data.endswith(b"gnomish_1.2.0_amd64")
    assert dl.mimetype == "application/vnd.snap" and "gnomish_1.2.0_amd64.snap" in dl.headers["Content-Disposition"]
    # By the machine's own name for itself, which is what $(uname -m) gives.
    assert client.get("/download/gnomish-x86_64.snap").data == dl.data
    assert client.get("/download/gnomish-aarch64.snap").data.endswith(b"_arm64")
    assert client.get("/download/gnomish-beta-amd64.snap").status_code == 404
    assert client.get("/download/gnomish-riscv64.snap").status_code == 404

    info = client.get("/api/v1/repo").get_json()["packages"]["snap"]
    assert info["stable"]["name"] == "gnomish" and info["beta"] is None and info["beta_install_command"] is None
    assert info["install_command"] == ("curl -fLO http://localhost/download/gnomish-$(uname -m).snap\n"
                                       "sudo snap install --dangerous ./gnomish-$(uname -m).snap")

    # The same version again needs a new one.
    assert upload(client, csrf, "1.2.0").status_code == 202
    run_jobs()
    refused = client.get("/api/v1/packages?format=snap").get_json()["packages"][0]
    assert refused["status"] == "failed" and "already on the stable channel" in refused["error"]


def test_the_feed_names_the_newest_for_each_machine(client, csrf, admin, run_jobs, pretend):
    assert client.get("/snap/gnomish.json").status_code == 404
    for version, arch, channel in (("1.2.0", "amd64", "stable"), ("1.2.0", "arm64", "stable"),
                                   ("1.3.0-beta.1", "amd64", "beta")):
        upload(client, csrf, version, arch, channel)
    run_jobs()
    resp = client.get("/snap/gnomish.json")
    assert resp.headers["Cache-Control"] == "no-store"
    feed = resp.get_json()
    assert (feed["name"], feed["channel"]) == ("gnomish", "stable")
    assert [(f["arch"], f["version"]) for f in feed["files"]] == [("amd64", "1.2.0"), ("arm64", "1.2.0")]
    one = client.get(feed["files"][0]["url"].removeprefix("http://localhost"))
    assert one.status_code == 200 and len(one.data) == feed["files"][0]["size"]
    assert "immutable" in one.headers["Cache-Control"]

    beta = {f["arch"]: (f["version"], f["channel"]) for f in client.get("/snap/gnomish-beta.json").get_json()["files"]}
    assert beta == {"amd64": ("1.3.0-beta.1", "beta"), "arm64": ("1.2.0", "stable")}
    # The release takes the beta's place once it is newer.
    upload(client, csrf, "1.3.0")
    run_jobs()
    beta = {f["arch"]: f["version"] for f in client.get("/snap/gnomish-beta.json").get_json()["files"]}
    assert beta == {"amd64": "1.3.0", "arm64": "1.2.0"}

    assert client.get("/snap/other.json").status_code == 404
    formats = {f["format"]: f for f in client.get("/api/v1/stats").get_json()["formats"]}
    assert formats["snap"]["installs"] == 2          # one asking each channel


def test_a_snap_is_promoted_and_withdrawn(client, csrf, admin, run_jobs, pretend, app):
    for version, channel in (("1.2.0", "stable"), ("1.3.0", "beta")):
        upload(client, csrf, version, channel=channel)
    run_jobs()
    assert client.post("/api/v1/packages/promote", json={}, headers=h(csrf)).status_code == 202
    run_jobs()
    assert client.get("/download/gnomish-amd64.snap").data.endswith(b"_1.3.0_amd64")

    row = client.get("/api/v1/packages?format=snap&channel=stable").get_json()["packages"][0]
    assert row["version"] == "1.3.0"
    assert client.post(f"/api/v1/packages/{row['id']}/withdraw", headers=h(csrf)).status_code == 202
    run_jobs()
    assert client.get("/download/gnomish-amd64.snap").data.endswith(b"_1.2.0_amd64")
    assert client.get(f"/snap/{row['id']}/gnomish_1.3.0_amd64.snap").status_code == 404
    with app.app_context():
        assert not (packages.root() / "snap" / "stable" / str(row["id"])).exists()
    # The beta kept its own copy.
    assert client.get("/download/gnomish-beta-amd64.snap").data.endswith(b"_1.3.0_amd64")


def test_without_unsquashfs_a_snap_is_refused(client, csrf, admin, monkeypatch):
    have = packages.tools()
    monkeypatch.setattr(packages, "tools", lambda: {**have, "snap": False})
    resp = upload(client, csrf, "1.2.0")
    assert resp.status_code >= 400 and "squashfs-tools" in resp.get_json()["error"]


# ———————————————————————————— The site ————————————————————————————

def test_the_install_dialog_offers_the_snap(client, csrf, admin, app):
    from flatout.models import utcnow
    with app.app_context():
        db.session.add(Package(format="snap", channel="stable", name="gnomish", version="1.2.0", evr="1.2.0",
                               arch="amd64", status="live", path="snap/stable/1/gnomish_1.2.0_amd64.snap",
                               control="strict", published_at=utcnow()))
        db.session.commit()
    page = client.get("/").get_data(as_text=True)
    assert 'data-method="snap"' in page
    assert "curl -fLO http://localhost/download/gnomish-amd64.snap\n" \
           "sudo snap install --dangerous ./gnomish-amd64.snap" in page
    assert "snap connect" not in page

    resp = client.patch("/api/v1/site", headers=h(csrf), json={"install": {
        "snap_connect": "password-manager-service\ncontacts-service; rm -rf /\n"}})
    assert resp.status_code == 200, resp.get_json()
    assert client.post("/api/v1/site/publish", json={}, headers=h(csrf)).status_code == 200
    page = client.get("/").get_data(as_text=True)
    assert "sudo snap connect gnomish:password-manager-service" in page
    assert "rm -rf" not in page and "contacts-service;" not in page       # only a plug's name

    assert client.patch("/api/v1/site", headers=h(csrf), json={"install": {"snap_method": False}}).status_code == 200
    assert client.post("/api/v1/site/publish", json={}, headers=h(csrf)).status_code == 200
    assert 'data-method="snap"' not in client.get("/").get_data(as_text=True)


def test_a_classic_snap_is_installed_as_one(app):
    row = Package(format="snap", channel="beta", name="gnomish", version="1", evr="1", arch="amd64", control="classic")
    assert snap.install_command("https://x.example", [row]).endswith(
        "sudo snap install --dangerous --classic ./gnomish-beta-amd64.snap")


# ———————————————————————————— A real one ————————————————————————————

@SQUASHFS
def test_a_real_snap_is_read(client, csrf, admin, run_jobs, app, tmp_path):
    tree = tmp_path / "tree"
    (tree / "meta").mkdir(parents=True)
    (tree / "meta" / "snap.yaml").write_text("name: gnomish\nversion: 1.2.0\narchitectures: [amd64]\n"
                                             "summary: Little helper\nconfinement: strict\n")
    built = tmp_path / "gnomish_1.2.0_amd64.snap"
    subprocess.run(["mksquashfs", tree, built, "-quiet", "-no-progress", "-comp", "xz"], check=True,
                   stdout=subprocess.DEVNULL)
    resp = client.post("/api/v1/packages", headers=h(csrf), content_type="multipart/form-data",
                       data={"file": (io.BytesIO(built.read_bytes()), "renamed.snap")})
    assert resp.status_code == 202, resp.get_json()
    run_jobs()
    row = client.get("/api/v1/packages").get_json()["packages"][0]
    assert (row["format"], row["name"], row["version"], row["arch"], row["status"]) == \
        ("snap", "gnomish", "1.2.0", "amd64", "live"), row
    assert client.get("/download/gnomish-amd64.snap").data == built.read_bytes()

    (tree / "meta" / "snap.yaml").unlink()
    (tree / "other").write_text("x")
    empty = tmp_path / "empty.snap"
    subprocess.run(["mksquashfs", tree, empty, "-quiet", "-no-progress"], check=True, stdout=subprocess.DEVNULL)
    with app.app_context(), pytest.raises(RepoError, match="isn't a snap"):
        snap.read(empty)
