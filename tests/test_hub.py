"""Flatout Hub: the public app card, the ping, and the Hub's projects in the
footer. Requests to the Hub are replaced by fakes; nothing leaves the test."""
import json
from datetime import timedelta

import pytest

from flatout import hub, site_schema
from flatout.models import Package, Release, db, get_setting, set_setting, utcnow


def h(csrf):
    return {"X-CSRF": csrf}


class FakeResponse:
    def __init__(self, status=200, data=None, text=None):
        self.status_code, self._data, self._text = status, data, text

    def json(self):
        if self._text is not None:
            raise ValueError("not JSON")
        return self._data


HUB_ANSWER = {
    "hub": {"name": "Hyprlab", "url": "https://hub.example.org"},
    "projects": [
        {"slug": "feed", "name": "Hyprfeed", "description": "A feed reader.", "icon": "https://hub.example.org/i/feed.svg",
         "url": "https://hyprfeed.app", "color": "#ff0000"},
        {"slug": "self", "name": "Gnomish", "description": "This one.", "icon": None, "url": "http://localhost/",
         "color": None},
        {"slug": "paged", "name": "Gnomish on the Hub", "description": "This one, by its page.", "icon": None,
         "url": "https://hub.example.org/gnomish", "site": "http://localhost"},
        {"slug": "cargo", "name": "Cargo", "description": "", "icon": "javascript:alert(1)",
         "url": "https://cargo.example", "color": None},
        {"slug": "bad", "name": "Sneaky", "url": "javascript:alert(1)"},
        {"slug": "nameless", "name": "", "url": "https://nameless.example"},
    ],
}


@pytest.fixture()
def network(monkeypatch):
    """Fakes for the Hub: what GET answers, and every POST and GET sent."""
    sent = {"get": [], "post": [], "answer": FakeResponse(200, HUB_ANSWER)}

    def fake_get(url, **kwargs):
        sent["get"].append(url)
        answer = sent["answer"]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def fake_post(url, json=None, **kwargs):
        sent["post"].append((url, json))
        return FakeResponse(204)

    monkeypatch.setattr(hub.requests, "get", fake_get)
    monkeypatch.setattr(hub.requests, "post", fake_post)
    # Run in this thread what would run in a thread of its own.
    monkeypatch.setattr(hub, "_background", lambda target, *args: target(*args))
    return sent


def publish(client, csrf, patch=None):
    if patch:
        resp = client.patch("/api/v1/site", json=patch, headers=h(csrf))
        assert resp.status_code == 200, resp.get_json()
    resp = client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()


# ———————————————————————————— The app card ————————————————————————————

def test_the_card_waits_for_setup(client):
    resp = client.get("/api/v1/public/app")
    assert resp.status_code == 503 and "set up" in resp.get_json()["error"]


def test_an_unpublished_site_shows_only_its_name(app, client, csrf, admin):
    anonymous = app.test_client()
    resp = anonymous.get("/api/v1/public/app")
    assert resp.status_code == 200
    assert resp.headers["Access-Control-Allow-Origin"] == "*"
    assert resp.headers["Cache-Control"] == "public, max-age=300"
    card = resp.get_json()
    assert card["status"] == "unpublished" and card["name"] == "Gnomish" and card["url"] == "http://localhost"
    assert card["icon"] is None and card["theme"] is None and card["tagline"] is None
    assert card["links"] == [] and card["features"] == [] and card["releases"] == {"stable": None, "beta": None}
    assert set(card) == {"flatout", "status", "url", "name", "tagline", "description", "headline", "subtitle",
                         "icon", "wordmark", "wordmark_dark", "screenshot", "screenshot_dark", "social_image",
                         "theme", "links", "source_url", "releases", "recent", "formats", "features", "pages",
                         "updated_at"}


def test_the_card_reads_the_live_site(app, client, csrf, admin):
    publish(client, csrf, {
        "app": {"tagline": "Gnomes, **organized**."},
        "images": {"icon": "https://cdn.example/icon.svg", "social": "https://cdn.example/social.png"},
        "seo": {"description": "All your {app_name} needs."},
        "nav": {"links": [{"label": "Docs", "url": "/docs"}, {"label": "Install", "url": "#install"}],
                "icon_links": [{"icon": "github", "label": "GitHub",
                                "url": "https://github.com/hyprlab/gnomish/issues"}]},
        "footer": {"tagline": "", "links": [{"label": "GitHub again", "url": "https://github.com/hyprlab/gnomish/issues"},
                                            {"label": "Sneaky", "url": ""}]},
    })
    resp = client.patch("/api/v1/site/sections/top", json={
        "title": "Gnomes, *sorted*", "subtitle": "The **best** way to [count](https://x.example) gnomes.",
        "screenshot": "https://cdn.example/shot.png"}, headers=h(csrf))
    assert resp.status_code == 200
    resp = client.patch("/api/v1/site/sections/features", json={"cards": [
        {"icon": "star", "color": "green", "title": "Fast *really*", "body": "Counts **{app_name}** fast."},
        {"icon": "", "title": "Two", "body": ""}]}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    # Not yet published: the card still shows the live hero.
    card = app.test_client().get("/api/v1/public/app").get_json()
    assert card["headline"] != "Gnomes, sorted"
    publish(client, csrf)

    card = app.test_client().get("/api/v1/public/app").get_json()
    assert card["status"] == "live" and card["name"] == "Gnomish"
    assert card["description"] == "All your Gnomish needs."
    assert card["tagline"] == "All your Gnomish needs."            # no footer tagline: the description
    assert card["headline"] == "Gnomes, sorted"
    assert card["subtitle"] == "The best way to count gnomes."
    assert card["icon"] == "https://cdn.example/icon.svg" and card["social_image"] == "https://cdn.example/social.png"
    assert card["screenshot"] == "https://cdn.example/shot.png" and card["screenshot_dark"] is None
    assert card["links"] == [
        {"label": "Docs", "url": "http://localhost/docs", "icon": None},
        {"label": "Install", "url": "http://localhost/#install", "icon": None},
        {"label": "GitHub", "url": "https://github.com/hyprlab/gnomish/issues", "icon": "github"},
    ]
    assert card["source_url"] == "https://github.com/hyprlab/gnomish"
    assert card["features"] == [
        {"title": "Fast really", "body_md": "Counts **Gnomish** fast.", "icon": "star", "color": "green"},
        {"title": "Two", "body_md": None, "icon": None, "color": "purple"},
    ]
    assert card["theme"]["light"]["accent"] == site_schema.LIGHT["accent"]
    assert card["theme"]["dark"]["hero"] == site_schema.DARK["hero"]
    assert "secondary_opacity" not in card["theme"]["light"]       # colors only
    assert card["theme"]["font_body"] == "cantarell"
    assert card["pages"] == [{"title": "Release notes", "url": "http://localhost/releases"}]   # published only
    assert card["updated_at"].endswith("Z")
    assert card["formats"] == [] and card["recent"] == []


def test_the_app_s_own_source_link_wins():
    assert hub.source_repo("https://github.com/hyprlab/flatout.git") == "https://github.com/hyprlab/flatout"
    assert hub.source_repo("https://codeberg.org/a/b/src/branch/main") == "https://codeberg.org/a/b"
    assert hub.source_repo("https://gitlab.com/a/b/-/issues") == "https://gitlab.com/a/b"
    assert hub.source_repo("https://github.com/sponsors/hyprlab") is None
    assert hub.source_repo("https://github.com/hyprlab") is None
    assert hub.source_repo("https://example.com/a/b") is None


def test_the_card_names_releases_and_formats(app, client, csrf, admin):
    publish(client, csrf, {"app": {"source_url": "https://codeberg.org/me/gnomish"}})
    now = utcnow()
    with app.app_context():
        db.session.add(Release(app_id="org.example.Gnomish", arch="x86_64", channel="stable", version="1.2.0",
                               notes="Faster **{app_name}**.", status="live", commit="a" * 64,
                               published_at=now - timedelta(days=2)))
        db.session.add(Release(app_id="org.example.Gnomish", arch="x86_64", channel="beta", version="1.3.0-beta.1",
                               status="live", commit="b" * 64, published_at=now - timedelta(days=1)))
        db.session.add(Package(format="rpm", channel="stable", name="gnomish", version="1.2.0", evr="1.2.0-1",
                               arch="x86_64", status="live", path="rpm/stable/packages/gnomish.rpm",
                               published_at=now - timedelta(days=2)))
        db.session.add(Package(format="file", channel="beta", name="Gnomish.AppImage", version="1.3.0-beta.1",
                               arch="x86_64", status="live", path="files/beta/1/Gnomish.AppImage", published_at=now))
        db.session.commit()
    card = app.test_client().get("/api/v1/public/app").get_json()
    assert card["source_url"] == "https://codeberg.org/me/gnomish"
    assert card["releases"]["stable"]["version"] == "1.2.0"
    assert card["releases"]["beta"]["version"] == "1.3.0-beta.1"
    assert card["formats"] == ["flatpak", "rpm", "files"]
    assert [(e["version"], e["channel"]) for e in card["recent"]] == [("1.3.0-beta.1", "beta"), ("1.2.0", "stable")]
    assert card["recent"][1]["notes_md"] == "Faster **Gnomish**."


def test_the_openapi_description_has_the_card(app, admin):
    spec = app.test_client().get("/api/v1/openapi.json").get_json()
    op = spec["paths"]["/public/app"]["get"]
    assert op["security"] == [] and "401" not in op["responses"]
    assert op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/AppCard"
    assert "recent" in spec["components"]["schemas"]["AppCard"]["properties"]
    assert spec["paths"]["/hub"]["patch"]["x-scope"] == "site"


# ———————————————————————————— The Hub setting and the ping ————————————————————————————

def test_only_an_admin_sets_the_hub_to_an_http_address(client, csrf, second_user, network):
    assert client.get("/api/v1/hub").get_json() == {"hub_url": "", "projects_fetched_at": None, "projects": [],
                                                     "error": None}
    resp = client.patch("/api/v1/hub", json={"hub_url": "ftp://hub.example.org"}, headers=h(csrf))
    assert resp.status_code == 400 and "http(s)" in resp.get_json()["error"]
    resp = client.patch("/api/v1/hub", json={"other": 1}, headers=h(csrf))
    assert resp.status_code == 400
    other, token = second_user
    resp = other.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(token))
    assert resp.status_code == 403
    assert network["get"] == []

    resp = client.patch("/api/v1/hub", json={"hub_url": "http://10.0.0.5:8111/"}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    state = resp.get_json()
    assert state["hub_url"] == "http://10.0.0.5:8111"              # a Hub on the local network is fine
    assert network["get"] == ["http://10.0.0.5:8111/api/v1/public/projects"]   # read at once
    assert [p["name"] for p in state["projects"]] == ["Hyprfeed", "Gnomish", "Gnomish on the Hub", "Cargo"]
    assert state["projects"][3]["icon"] == ""                       # not an http(s) image
    assert state["projects_fetched_at"] and state["error"] is None

    resp = client.patch("/api/v1/hub", json={"hub_url": ""}, headers=h(csrf))
    assert resp.get_json() == {"hub_url": "", "projects_fetched_at": None, "projects": [], "error": None}


def test_publishing_pings_the_hub(app, client, csrf, admin, network):
    publish(client, csrf)
    assert network["post"] == []                                    # no Hub, nothing sent
    client.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(csrf))
    publish(client, csrf)
    assert network["post"] == [("https://hub.example.org/api/v1/hooks/flatout", {"url": "http://localhost"})]
    # A change of status too, but not saving the same status again.
    client.patch("/api/v1/site/status", json={"status": "maintenance"}, headers=h(csrf))
    client.patch("/api/v1/site/status", json={"status": "maintenance"}, headers=h(csrf))
    assert len(network["post"]) == 2


def test_a_job_that_changes_what_is_live_pings_the_hub(app, client, csrf, admin, network, monkeypatch):
    from flatout import jobs
    client.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(csrf))
    calls = []
    monkeypatch.setitem(jobs.HANDLERS, "package-withdraw", lambda job, payload, lines: calls.append(job.kind))
    monkeypatch.setitem(jobs.HANDLERS, "summary", lambda job, payload, lines: calls.append(job.kind))
    with app.app_context():
        jobs.enqueue("summary", None, {}, "test")
        jobs.enqueue("package-withdraw", None, {}, "test")
    jobs.run_all_queued(app)
    assert calls == ["summary", "package-withdraw"]
    # Outside a request, the address remembered from the last one.
    assert network["post"] == [("https://hub.example.org/api/v1/hooks/flatout", {"url": "http://localhost"})]


def test_a_failing_hub_never_breaks_publishing(app, client, csrf, admin, monkeypatch):
    monkeypatch.setattr(hub, "_background", lambda target, *args: target(*args))

    def down(*args, **kwargs):
        raise hub.requests.ConnectionError("refused")

    monkeypatch.setattr(hub.requests, "post", down)
    monkeypatch.setattr(hub.requests, "get", down)
    resp = client.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(csrf))
    assert resp.status_code == 200
    assert resp.get_json()["error"] == "Couldn't reach the Hub: ConnectionError."
    publish(client, csrf)


# ———————————————————————————— The Hub's projects ————————————————————————————

def test_the_footer_lists_the_hub_s_projects(app, client, csrf, admin, network):
    client.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(csrf))
    manual = {"items": [{"name": "Listed", "url": "https://listed.example"}]}
    resp = client.patch("/api/v1/site", json={"footer": {"projects": manual}}, headers=h(csrf))
    assert resp.status_code == 200
    page = client.get("/admin/preview").get_data(as_text=True)
    assert "https://listed.example" in page and "https://hyprfeed.app" not in page

    resp = client.patch("/api/v1/site", json={"footer": {"projects": {"source": "hub"}}}, headers=h(csrf))
    assert resp.status_code == 200
    footer = client.get("/admin/preview").get_data(as_text=True).split("<footer")[1]
    assert "https://listed.example" not in footer
    assert '<a class="project" href="https://hyprfeed.app"' in footer and "A feed reader." in footer
    assert 'src="https://hub.example.org/i/feed.svg"' in footer
    assert '<a class="project" href="https://cargo.example"' in footer
    assert "This one." not in footer                                # this site itself is left out
    assert "by its page" not in footer                              # also when the Hub links to its page there
    # Or lists it under another of the site's domains, or the visitor came by one.
    client.patch("/api/v1/hub", json={"hub_url": ""}, headers=h(csrf))
    network["answer"] = FakeResponse(200, {"projects": [
        {"name": "Feed", "url": "https://feed.example"},
        {"name": "By its own name", "url": "https://gnomish.app", "site": "https://gnomish.app", "app_url": "http://localhost"},
        {"name": "By the address asked", "url": "https://gnomish.dev"}]})
    client.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(csrf))
    with app.test_request_context("/", base_url="https://gnomish.dev"):
        assert [p["name"] for p in hub.projects("http://localhost")] == ["Feed"]
    assert "javascript:" not in footer

    resp = client.patch("/api/v1/site", json={"footer": {"projects": {"source": "elsewhere"}}}, headers=h(csrf))
    assert resp.status_code == 422


def test_the_projects_are_read_at_most_every_15_minutes(app, client, csrf, admin, network):
    client.patch("/api/v1/hub", json={"hub_url": "https://hub.example.org"}, headers=h(csrf))
    assert len(network["get"]) == 1
    from flatout import worker
    with app.app_context():
        worker._work()
        assert len(network["get"]) == 1                             # fresh: not read again
        set_setting("hub_projects_tried_at", (utcnow() - timedelta(minutes=16)).isoformat() + "Z")
        network["answer"] = FakeResponse(502)
        worker._work()
        assert len(network["get"]) == 2
        # A failure keeps the list it had and says why.
        assert len(json.loads(get_setting("hub_projects"))) == 4
        assert get_setting("hub_projects_error") == "The Hub answered 502."
        set_setting("hub_projects_tried_at", "")
        network["answer"] = FakeResponse(200, text="<html>")
        assert hub.refresh()
        assert get_setting("hub_projects_error") == "The Hub's answer isn't JSON. Is the address right?"
        network["answer"] = FakeResponse(200, HUB_ANSWER)
        assert hub.refresh(force=True)
        assert get_setting("hub_projects_error") == ""


def test_a_site_from_before_keeps_its_listed_projects():
    doc = {"footer": {"projects": {"label": "More", "layout": "stacked", "items": []}}}
    assert site_schema.add_projects_source(doc)
    assert doc["footer"]["projects"]["source"] == "manual"
    assert not site_schema.add_projects_source(doc)
    assert not site_schema.add_projects_source({"footer": {}})


def test_mcp_has_the_hub_tools(app, client, csrf, admin):
    resp = client.post("/api/v1/tokens", json={"name": "t", "scopes": ["site"]}, headers=h(csrf))
    token = resp.get_json()["token"]
    robot = app.test_client()
    names = {t["name"] for t in robot.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                                           headers={"Authorization": f"Bearer {token}"}).get_json()["result"]["tools"]}
    assert {"get_hub", "set_hub"} <= names
