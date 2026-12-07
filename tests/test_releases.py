"""What the admin says about releases, and the app settings, without the
flatpak tools.

The repository itself is exercised end to end in test_repo.py; these put
release rows in place directly and check what the site and the admin make of
them.
"""
import json
import re

import pytest

from flatout.models import Release, SiteDocument, db, get_setting, utcnow


@pytest.fixture()
def live_release(app, admin):
    def make(app_id, channel="stable", version="1.0.0", rebase_to=""):
        with app.app_context():
            db.session.add(Release(app_id=app_id, arch="x86_64", channel=channel, version=version,
                                   status="live", commit="a" * 64, published_at=utcnow(), rebase_to=rebase_to))
            db.session.commit()
    return make


def h(csrf):
    return {"X-CSRF": csrf}


def settings(client, csrf, **values):
    return client.patch("/api/v1/repo/settings", json=values, headers=h(csrf))


def test_releases_of_another_app_are_named(client, csrf, live_release):
    live_release("org.example.Other")
    assert settings(client, csrf, app_id="org.example.Mine").status_code == 200

    repo = client.get("/api/v1/repo").get_json()
    assert repo["app_id"] == "org.example.Mine" and repo["settings"]["app_id"] == "org.example.Mine"
    assert repo["unmatched_app_ids"] == ["org.example.Other"]
    assert repo["release_app_ids"] == ["org.example.Other"]
    assert repo["stable"] is None
    body = client.get("/admin").data.decode()
    assert "show your live releases" in body and "org.example.Other" in body
    assert "Repository &gt; App" in body


def test_the_app_id_applies_at_once(client, csrf, live_release):
    live_release("org.example.Other")
    settings(client, csrf, app_id="org.example.Mine")
    settings(client, csrf, app_id="org.example.Other")
    repo = client.get("/api/v1/repo").get_json()
    assert repo["unmatched_app_ids"] == [] and repo["stable"]["version"] == "1.0.0"
    assert "show your live releases" not in client.get("/admin").data.decode()
    assert b"org.example.Other.flatpakref" in client.get("/").data


def test_a_renamed_apps_end_of_life_build_is_not_a_stray_app(client, csrf, live_release):
    # The old app ID stays live with an end-of-life build that moves its
    # installs to the new one: that is where it belongs.
    live_release("org.example.Old", version="1.2.3", rebase_to="org.example.New")
    live_release("org.example.New", version="2.0.0")
    settings(client, csrf, app_id="org.example.New")
    repo = client.get("/api/v1/repo").get_json()
    assert repo["unmatched_app_ids"] == [] and repo["stable"]["version"] == "2.0.0"
    assert "show your live releases" not in client.get("/admin").data.decode()
    old = [r for r in client.get("/api/v1/releases").get_json()["releases"] if r["app_id"] == "org.example.Old"]
    assert old[0]["rebase_to"] == "org.example.New"

    # One that moves installs somewhere else is still named.
    live_release("org.example.Other", channel="beta", rebase_to="org.example.Elsewhere")
    assert client.get("/api/v1/repo").get_json()["unmatched_app_ids"] == ["org.example.Other"]


def test_no_warning_while_no_app_id_is_set(client, csrf, live_release):
    live_release("org.example.Other")
    repo = client.get("/api/v1/repo").get_json()
    assert repo["app_id"] == "org.example.Other" and repo["unmatched_app_ids"] == []


def test_app_settings_are_checked_whole(client, csrf, admin):
    resp = settings(client, csrf, app_id="org.example.Fine", remote_name="bad name")
    assert resp.status_code == 400 and "remote_name" in resp.get_json()["error"]
    assert client.get("/api/v1/repo").get_json()["settings"]["app_id"] == ""
    assert settings(client, csrf, app_id="not-an-id").status_code == 400
    assert settings(client, csrf, colour="red").status_code == 400
    resp = settings(client, csrf, app_id="org.example.Fine", remote_name="fine-remote")
    assert resp.get_json()["remote_name"] == "fine-remote"
    assert settings(client, csrf, remote_name="").get_json()["remote_name"] == "gnomish"


def test_the_site_document_points_to_the_new_place(client, csrf, admin):
    resp = client.patch("/api/v1/site", json={"app": {"app_id": "org.example.App"}}, headers=h(csrf))
    assert resp.status_code == 422
    assert "Repository > App" in resp.get_json()["errors"][0]["message"]


def test_saved_values_move_to_settings(app, admin):
    """A document saved while the app ID was part of the site gives it up to
    the repository settings at the next start."""
    with app.app_context():
        for name, app_id in (("live", "org.example.Live"), ("draft", "org.example.Draft")):
            row = db.session.get(SiteDocument, name)
            doc = json.loads(row.data)
            doc["app"].update(app_id=app_id, remote_name="old-remote")
            row.data = json.dumps(doc)
        db.session.commit()
        from flatout import _migrate
        _migrate(app)
        assert get_setting("app_id") == "org.example.Live"
        assert get_setting("remote_name") == "old-remote"
        for name in ("live", "draft"):
            assert "app_id" not in json.loads(db.session.get(SiteDocument, name).data)["app"]


def test_an_old_revision_restores_without_its_app_id(app, client, csrf, admin):
    from flatout.models import SiteRevision
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    with app.app_context():
        rev = SiteRevision.query.first()
        doc = json.loads(rev.data)
        doc["app"]["app_id"] = "org.example.Old"
        rev.data = json.dumps(doc)
        db.session.commit()
        rev_id = rev.id
    resp = client.post(f"/api/v1/site/revisions/{rev_id}/restore", headers=h(csrf))
    assert resp.status_code == 200 and "app_id" not in resp.get_json()["document"]["app"]


def add_build(app, arch, version, notes="", minutes=0, channel="stable"):
    from datetime import timedelta
    with app.app_context():
        db.session.add(Release(app_id="org.example.Hello", arch=arch, channel=channel, version=version,
                               notes=notes, status="live", commit="a" * 64,
                               bundle_file=f"{arch}-{version}.flatpak",
                               published_at=utcnow() + timedelta(minutes=minutes)))
        db.session.commit()


def add_package(app, version, notes="", channel="stable", fmt="appimage", arch="x86_64", minutes=0):
    from datetime import timedelta
    from flatout.models import Package
    with app.app_context():
        db.session.add(Package(format=fmt, channel=channel, name=f"Hello-{arch}.{fmt}", version=version,
                               arch=arch, notes=notes, status="live",
                               published_at=utcnow() + timedelta(minutes=minutes)))
        db.session.commit()


def test_an_app_without_a_flatpak_has_its_history(app, client, csrf, admin):
    from flatout.releases import history
    add_package(app, "2.0", notes="Packages only.")
    add_package(app, "2.0", fmt="windows", arch="aarch64")
    add_package(app, "2.1.0-beta.1", notes="A beta.", channel="beta", minutes=5)
    with app.app_context():
        (entry,) = history("stable")
        assert (entry["version"], entry["notes"], set(entry["arches"])) == ("2.0", "Packages only.", {"x86_64", "aarch64"})
        assert [e["version"] for e in history(None)] == ["2.1.0-beta.1", "2.0"]
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    assert "Packages only." in client.get("/").data.decode()
    everything = client.get("/releases?channel=all").data.decode()
    assert "Packages only." in everything and "A beta." in everything


def test_versions_order_the_way_people_read_them():
    from flatout.releases import version_key
    assert version_key("1.10") > version_key("1.9") > version_key("1.2.3")
    assert version_key("2026.10.07") > version_key("2026.9.30")


def test_an_architecture_left_behind_is_named(app, client, csrf, admin):
    add_build(app, "x86_64", "1.10")
    add_build(app, "aarch64", "1.9", minutes=5)    # uploaded later, still older
    stable = client.get("/api/v1/repo").get_json()["stable"]
    assert stable["version"] == "1.10" and stable["behind"] == ["aarch64"]
    assert stable["builds"]["aarch64"]["version"] == "1.9"
    assert stable["arches"] == ["x86_64", "aarch64"]   # the dialog lists Intel/AMD first

    client.patch("/api/v1/site", json={"install": {"show_version": True}}, headers=h(csrf))
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    home = client.get("/").data.decode()
    assert "Version 1.10 (ARM: 1.9)" in home
    # Each machine's download says its own version, Intel/AMD's first.
    assert re.search(r'href="[^"]*org\.example\.Hello-x86_64\.flatpak".*?<span class="dl-list__meta">1\.10 · Intel/AMD',
                     home, re.S)
    assert re.search(r'href="[^"]*org\.example\.Hello-aarch64\.flatpak".*?<span class="dl-list__meta">1\.9 · ARM', home, re.S)
    assert "aarch64 is still on 1.9" in client.get("/admin").data.decode()


def test_notes_come_from_whichever_build_has_them(app, client, csrf, admin):
    add_build(app, "x86_64", "2.0", notes="Faster startup.")
    add_build(app, "aarch64", "2.0", minutes=5)
    stable = client.get("/api/v1/repo").get_json()["stable"]
    assert stable["notes"] == "Faster startup." and stable["behind"] == []


def test_a_beta_published_as_a_separate_app(client, csrf, live_release):
    live_release("org.example.App")
    live_release("org.example.App.Beta", channel="beta", version="1.1.0-beta.1")
    settings(client, csrf, app_id="org.example.App")
    repo = client.get("/api/v1/repo").get_json()
    assert repo["unmatched_app_ids"] == ["org.example.App.Beta"]
    assert repo["unmatched_beta_app_ids"] == ["org.example.App.Beta"]
    assert repo["beta"] is None
    assert "site's beta app ID is org.example.App" in client.get("/admin").data.decode()

    assert settings(client, csrf, beta_app_id="not-an-id").status_code == 400
    repo = settings(client, csrf, beta_app_id="org.example.App.Beta").get_json()
    assert repo["settings"]["beta_app_id"] == "org.example.App.Beta"
    assert repo["unmatched_app_ids"] == [] and repo["beta"]["version"] == "1.1.0-beta.1"
    assert repo["stable"]["version"] == "1.0.0"
    assert "show your live releases" not in client.get("/admin").data.decode()


def test_the_beta_install_file_names_the_beta_app(client, csrf, live_release, monkeypatch):
    from flatout import repo
    monkeypatch.setattr(repo, "public_key_base64", lambda: "S0VZ")
    live_release("org.example.App")
    live_release("org.example.App.Beta", channel="beta")
    settings(client, csrf, app_id="org.example.App", beta_app_id="org.example.App.Beta")
    beta = client.get("/flatpak/org.example.App-beta.flatpakref").data.decode()
    assert "Name=org.example.App.Beta\n" in beta and "Branch=beta\n" in beta
    stable = client.get("/flatpak/org.example.App.flatpakref").data.decode()
    assert "Name=org.example.App\n" in stable and "Branch=stable\n" in stable


def test_the_beta_is_the_same_app_by_default(client, csrf, live_release, monkeypatch):
    from flatout import repo
    monkeypatch.setattr(repo, "public_key_base64", lambda: "S0VZ")
    live_release("org.example.App")
    live_release("org.example.App", channel="beta", version="1.1.0-beta.1")
    repo_info = settings(client, csrf, app_id="org.example.App").get_json()
    assert repo_info["beta_app_id"] == "org.example.App" and repo_info["beta"]["version"] == "1.1.0-beta.1"
    assert "Name=org.example.App\n" in client.get("/flatpak/org.example.App-beta.flatpakref").data.decode()


def test_a_version_is_every_format_at_once(app, client, csrf, admin):
    from flatout.models import Package
    with app.app_context():
        for arch, commit in (("x86_64", "a"), ("aarch64", "b")):
            db.session.add(Release(app_id="org.example.App", arch=arch, channel="beta", version="1.4.0-beta.1",
                                   status="live", commit=commit * 64, published_at=utcnow()))
        # RPM spells a pre-release with a tilde; it is the same version.
        db.session.add(Package(format="rpm", channel="beta", name="app", version="1.4.0~beta.1",
                               evr="1.4.0~beta.1-1", arch="x86_64", status="live", published_at=utcnow()))
        db.session.add(Release(app_id="org.example.App", arch="x86_64", channel="stable", version="1.3.0",
                               status="live", commit="c" * 64, published_at=utcnow()))
        db.session.commit()

    versions = client.get("/api/v1/versions").get_json()["versions"]
    assert [(v["channel"], v["version"]) for v in versions] == [("stable", "1.3.0"), ("beta", "1.4.0-beta.1")]
    beta = versions[1]
    assert (len(beta["releases"]), len(beta["packages"])) == (2, 1)
    assert beta["status"] == "live" and beta["withdrawable"]
    only = client.get("/api/v1/versions?channel=beta").get_json()["versions"]
    assert [v["version"] for v in only] == ["1.4.0-beta.1"]


def test_withdrawing_a_version_takes_every_file_of_it(app, client, csrf, admin):
    import io
    from flatout import jobs
    from flatout.models import Package
    with app.app_context():
        db.session.add(Release(app_id="org.example.App", arch="x86_64", channel="beta", version="2.0.0",
                               status="superseded", commit="d" * 64, published_at=utcnow()))
        db.session.add(Release(app_id="org.example.App", arch="x86_64", channel="stable", version="2.0.0",
                               status="superseded", commit="e" * 64, published_at=utcnow()))
        db.session.commit()
    resp = client.post("/api/v1/packages", data={"file": (io.BytesIO(b"tarball"), "app-2.0.0.tar.gz"),
                                                  "channel": "beta"},
                       headers=h(csrf), content_type="multipart/form-data")
    assert resp.status_code == 202
    jobs.run_all_queued(app)
    assert client.get("/download/beta/app-2.0.0.tar.gz").status_code == 200

    resp = client.post("/api/v1/versions/withdraw", json={"channel": "beta", "version": "2.0.0"}, headers=h(csrf))
    assert resp.status_code == 202, resp.get_json()
    assert len(resp.get_json()["withdrawn"]) == 2
    jobs.run_all_queued(app)
    with app.app_context():
        assert {r.channel: r.status for r in Release.query} == {"beta": "withdrawn", "stable": "superseded"}
        assert Package.query.one().status == "withdrawn"
    assert client.get("/download/beta/app-2.0.0.tar.gz").status_code == 404
    versions = client.get("/api/v1/versions?channel=beta").get_json()["versions"]
    assert versions[0]["status"] == "withdrawn" and not versions[0]["withdrawable"]
    again = client.post("/api/v1/versions/withdraw", json={"channel": "beta", "version": "2.0.0"}, headers=h(csrf))
    assert again.status_code == 409


def test_packages_live_on_the_releases_page(client, admin):
    resp = client.get("/admin/packages")
    assert resp.status_code == 301 and resp.headers["Location"].endswith("/admin/releases")
    page = client.get("/admin/releases").data.decode()
    assert "Upload a release" in page and "Versions kept" in page
    assert 'href="/admin/packages"' not in page


def test_each_file_of_a_version_brings_its_newest_job(app, client, csrf, admin):
    import io
    resp = client.post("/api/v1/packages", data={"file": (io.BytesIO(b"tarball"), "app-3.0.0.tar.gz"),
                                                  "channel": "stable"},
                       headers=h(csrf), content_type="multipart/form-data")
    job_id = resp.get_json()["job"]["id"]
    version = client.get("/api/v1/versions").get_json()["versions"][0]
    assert version["packages"][0]["job"]["id"] == job_id


def test_prereleases_come_before_their_release():
    from flatout.releases import release_key
    assert release_key("2.1.0") > release_key("2.1.0-beta.2") > release_key("2.1.0-beta.1") > release_key("2.0.10")
    assert release_key("1.10") > release_key("1.9") and release_key("v1.2") == release_key("1.2")


def test_the_release_notes_page_sorts_by_version(app, client, csrf, admin):
    add_build(app, "x86_64", "1.10", notes="Ten.")
    add_build(app, "x86_64", "1.9", notes="Nine.", minutes=5)    # uploaded later, still older
    add_build(app, "x86_64", "1.11.0-beta.1", notes="Trying.", channel="beta")
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    body = client.get("/releases").data.decode()
    # The section shows stable only, so the page starts there.
    assert body.index(">1.10<") < body.index(">1.9<") and "Trying." not in body
    assert 'id="v-1-10"' in body and 'href="#v-1-9"' in body
    oldest = client.get("/releases?channel=all&sort=oldest").data.decode()
    assert oldest.index("Nine.") < oldest.index("Ten.") < oldest.index("Trying.")
    beta = client.get("/releases?channel=beta").data.decode()
    assert "Trying." in beta and "Ten." not in beta
    assert "/releases" in client.get("/sitemap.xml").data.decode()


def release_notes_page(doc):
    return next(p for p in doc["pages"] if p.get("kind") == "releases")


def test_the_release_notes_are_a_page(app, client, csrf, admin):
    add_build(app, "x86_64", "1.0", notes="First.")
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    assert re.search(r'<a class="btn btn--ghost" href="/releases">All release notes</a>', client.get("/").data.decode())
    doc = client.get("/api/v1/site").get_json()["document"]
    page = release_notes_page(doc)
    page.update(slug="changes", title="Changes in {app_name}", body="What *changed*.", in_footer=True)
    assert client.put("/api/v1/site", json=doc, headers=h(csrf)).status_code == 200
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    home = client.get("/").data.decode()
    assert 'href="/changes">All release notes</a>' in home and '<a href="/changes">Changes in' in home
    body = client.get("/changes").data.decode()
    assert f"Changes in {doc['app']['name']}</h1>" in body and "<em>changed</em>" in body and "First." in body
    assert client.get("/releases").status_code == 404
    # Unpublished, the page is gone and so is the button.
    page["published"] = False
    client.put("/api/v1/site", json=doc, headers=h(csrf))
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    assert "All release notes" not in client.get("/").data.decode()
    assert client.get("/changes").status_code == 404
    assert "First." in client.get("/admin/preview/changes").data.decode()


def test_an_older_site_gets_its_release_notes_page_once(app, client, csrf, admin):
    from flatout import _migrate
    from flatout.models import set_setting
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = json.loads(row.data)
            doc["pages"] = [p for p in doc["pages"] if p.get("kind") != "releases"]
            for p in doc["pages"]:
                p.pop("kind", None)
            doc["pages"].append({"slug": "releases", "title": "Ours", "body": "Hand written.", "published": True,
                                 "in_footer": True, "in_nav": False})
            row.data = json.dumps(doc)
        db.session.commit()
        set_setting("release_notes_page_added", "")
        _migrate(app)
        live = json.loads(db.session.get(SiteDocument, "live").data)
        assert release_notes_page(live)["slug"] == "release-notes"
        assert get_setting("release_notes_page_added") == "1"
    assert "Hand written." in client.get("/releases").data.decode()   # the owner's page keeps its address
    assert client.get("/release-notes").status_code == 200
    doc = client.get("/api/v1/site").get_json()["document"]
    doc["pages"] = [p for p in doc["pages"] if p.get("kind") != "releases"]
    client.put("/api/v1/site", json=doc, headers=h(csrf))
    with app.app_context():
        _migrate(app)   # deleted stays deleted
        assert not any(p.get("kind") == "releases" for p in json.loads(db.session.get(SiteDocument, "draft").data)["pages"])
