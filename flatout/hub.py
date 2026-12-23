"""Flatout Hub: one homepage for a developer's apps, each kept up to date by
reading its Flatout instance.

Three things pass between the two, all optional and all best effort:

* the app card (``card``, served at GET /api/v1/public/app): what the Hub
  shows about this app, read from the live site and the repository;
* a ping (``ping``): when the site is published or a build goes live, this
  instance tells the Hub to read the card again, so it needn't poll;
* the Hub's projects (``refresh``, ``projects``): the footer's "More
  projects" panel can list the Hub's apps instead of a list kept by hand.

The Hub's address is the ``hub_url`` setting. Unset, nothing is sent or
fetched. It may be on the local network, so private addresses are allowed:
only an admin can set it.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import urllib.parse
from datetime import datetime, timedelta

import requests
from flask import current_app, has_request_context, request

from . import __version__
from .models import db, get_setting, set_setting, utcnow

log = logging.getLogger(__name__)

HOOK_PATH = "/api/v1/hooks/flatout"
PROJECTS_PATH = "/api/v1/public/projects"
TIMEOUT = 5                       # seconds, for every request to the Hub
REFRESH = timedelta(minutes=15)   # the Hub's projects are read at most this often
PROJECTS_KEPT = 24                # as many as the footer's own list takes
URL_RE = re.compile(r"^https?://[^\s/]+(/[^\s]*)?$")
HEADERS = {"User-Agent": f"Flatout/{__version__}", "Accept": "application/json"}


# ———————————————————————————— Settings ————————————————————————————

def hub_url() -> str:
    return (get_setting("hub_url") or "").strip().rstrip("/")


def site_url(base: str | None = None) -> str:
    """This site's address for the Hub: the pinned public address, else the
    one given or the current request's, else the last one seen in a request
    (a job runs outside any request)."""
    pinned = (get_setting("public_url") or "").strip().rstrip("/")
    if pinned:
        return pinned
    if base:
        return base.rstrip("/")
    if has_request_context():
        return request.url_root.rstrip("/")
    return (get_setting("hub_site_url") or "").rstrip("/")


def remember_site_url() -> None:
    """Keep the address this request came in on, for pings sent from the job
    thread, which has no request to read it from."""
    if not has_request_context() or get_setting("public_url"):
        return
    current = request.url_root.rstrip("/")
    if get_setting("hub_site_url") != current:
        set_setting("hub_site_url", current)


def set_hub_url(value: str) -> None:
    """Save a new address (validated by the caller). The projects of another
    Hub are forgotten, and the new one is read at once."""
    value = (value or "").strip().rstrip("/")
    if value != hub_url():
        for key in ("hub_projects", "hub_projects_fetched_at", "hub_projects_error", "hub_projects_tried_at"):
            set_setting(key, "")
    set_setting("hub_url", value)
    remember_site_url()
    if value:
        refresh_soon()


def state() -> dict:
    """What GET /api/v1/hub answers."""
    return {
        "hub_url": hub_url(),
        "projects_fetched_at": get_setting("hub_projects_fetched_at") or None,
        "projects": _cached(),
        "error": get_setting("hub_projects_error") or None,
    }


# ———————————————————————————— The ping ————————————————————————————

def _background(target, *args) -> None:
    threading.Thread(target=target, args=args, daemon=True, name="flatout-hub").start()


def _post(target: str, payload: dict) -> None:
    try:
        resp = requests.post(target, json=payload, timeout=TIMEOUT, headers=HEADERS, allow_redirects=False)
        if resp.status_code >= 400:
            log.warning("Flatout Hub ping to %s answered %s", target, resp.status_code)
    except Exception as err:   # best effort: the Hub may be down or gone
        log.warning("Flatout Hub ping to %s failed: %s", target, err)


def ping(base: str | None = None) -> None:
    """Tell the Hub this app changed, so it reads the card again. In its own
    thread, never raising: publishing must not wait for, or fail with, the Hub."""
    try:
        hub = hub_url()
        if not hub:
            return
        remember_site_url()
        url = site_url(base)
        if not url:
            log.warning("Flatout Hub ping skipped: this site's address isn't known yet")
            return
        _background(_post, hub + HOOK_PATH, {"url": url})
    except Exception:
        log.exception("Flatout Hub ping failed")


# ———————————————————————————— The Hub's projects ————————————————————————————

class HubError(Exception):
    pass


def _cached() -> list[dict]:
    try:
        items = json.loads(get_setting("hub_projects") or "[]")
    except ValueError:
        return []
    return items if isinstance(items, list) else []


def _http_url(value) -> str | None:
    if isinstance(value, str) and URL_RE.match(value.strip()):
        return value.strip()
    return None


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").lower()


def parse_projects(data) -> list[dict]:
    """The Hub's answer as the footer lists projects: name, description,
    icon, url, and the app's own addresses, which tell this app apart when
    the Hub links to its page there or lists it under another domain. Entries
    without a name or an http(s) link are left out."""
    if not isinstance(data, dict) or not isinstance(data.get("projects"), list):
        raise HubError("The Hub's answer has no list of projects.")
    out = []
    for p in data["projects"]:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name") or "").strip()[:60]
        url = _http_url(p.get("url"))
        if not name or not url:
            continue
        out.append({"name": name, "description": str(p.get("description") or "").strip()[:120],
                    "icon": _http_url(p.get("icon")) or "", "url": url,
                    "site": _http_url(p.get("site")) or "", "app_url": _http_url(p.get("app_url")) or ""})
        if len(out) >= PROJECTS_KEPT:
            break
    return out


def fetch(hub: str) -> list[dict]:
    try:
        resp = requests.get(hub + PROJECTS_PATH, timeout=TIMEOUT, headers=HEADERS)
    except requests.RequestException as err:
        raise HubError(f"Couldn't reach the Hub: {type(err).__name__}.")
    if resp.status_code != 200:
        raise HubError(f"The Hub answered {resp.status_code}.")
    try:
        data = resp.json()
    except ValueError:
        raise HubError("The Hub's answer isn't JSON. Is the address right?")
    return parse_projects(data)


def _due() -> bool:
    tried = get_setting("hub_projects_tried_at")
    if not tried:
        return True
    try:
        return utcnow() - datetime.fromisoformat(tried.removesuffix("Z")) >= REFRESH
    except ValueError:
        return True


def refresh(force: bool = False) -> bool:
    """Read the Hub's projects, at most every 15 minutes unless forced. A
    failure keeps the last list and records why. True when it fetched."""
    hub = hub_url()
    if not hub or not (force or _due()):
        return False
    now = utcnow().isoformat() + "Z"
    set_setting("hub_projects_tried_at", now)
    try:
        projects = fetch(hub)
    except HubError as err:
        set_setting("hub_projects_error", str(err))
        log.info("Flatout Hub projects not fetched from %s: %s", hub, err)
        return True
    if hub_url() != hub:   # the address changed while this one was read
        return True
    set_setting("hub_projects", json.dumps(projects))
    set_setting("hub_projects_fetched_at", now)
    set_setting("hub_projects_error", "")
    return True


_refreshing = threading.Lock()


def refresh_soon(force: bool = True) -> None:
    """Refresh in a thread of its own, now: after the address changes, or
    when the footer finds the list stale between housekeeping passes."""
    app = current_app._get_current_object()

    def run():
        if not _refreshing.acquire(blocking=False):
            return
        try:
            with app.app_context():
                try:
                    refresh(force)
                except Exception:
                    db.session.rollback()
                    log.exception("Flatout Hub projects refresh failed")
                finally:
                    db.session.remove()
        finally:
            _refreshing.release()

    _background(run)


def projects(base: str) -> list[dict]:
    """The Hub's projects for the footer, from the cache, less this app
    itself. A stale cache is used as it is and refreshed behind it."""
    if not hub_url():
        return []
    if _due() and not current_app.config.get("TESTING"):
        refresh_soon(force=False)
    own = {_host(base)}
    if has_request_context():   # the site may answer on more than its pinned address
        own.add(_host(request.url_root))
    return [{**p, "href": p["url"]} for p in _cached()
            if own.isdisjoint(_host(p.get(k) or "") for k in ("url", "site", "app_url"))]


# ———————————————————————————— The app card ————————————————————————————

FORGE_RE = re.compile(r"^https?://(?:www\.)?(github\.com|gitlab\.com|codeberg\.org)/([^/\s?#]+)/([^/\s?#]+)", re.I)
FORGE_NOT_OWNERS = {"sponsors", "orgs", "users", "settings", "marketplace", "features", "topics", "explore",
                    "about", "login", "apps", "collections", "events", "trending", "dashboard", "groups", "help"}
FORMATS = ("flatpak", "appimage", "deb", "rpm", "snap", "macos", "windows", "files")
STATUS_NAMES = {"published": "live"}
FEATURES_KEPT = 12
RECENT_KEPT = 6


def source_repo(url: str) -> str | None:
    """A GitHub, GitLab or Codeberg address, cut back to its repository."""
    m = FORGE_RE.match((url or "").strip())
    if not m or m.group(2).lower() in FORGE_NOT_OWNERS:
        return None
    repo = m.group(3).removesuffix(".git")
    return f"https://{m.group(1).lower()}/{m.group(2)}/{repo}" if repo else None


def card() -> dict:
    """What the Hub shows about this app. From the live site and the
    repository only, never the draft; every address absolute."""
    from . import releases, site
    doc = site.get("live")
    s = site.Renderer(doc)
    base = s.base

    def absolute(url: str | None) -> str | None:
        url = (url or "").strip()
        if url.startswith(("https://", "http://")):
            return url
        if url.startswith("/") and not url.startswith("//"):
            return base + url
        if url.startswith("#"):
            return f"{base}/{url}"
        return None

    def plain(text: str | None) -> str:
        return " ".join(s.plain(text or "").split())

    def icon(value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None
        return absolute(value) if value.startswith(("/", "http")) else value

    status = site.status()
    out = {
        "flatout": __version__,
        "status": STATUS_NAMES.get(status, status),
        "url": base,
        "name": plain(doc["app"]["name"]),
        "tagline": None, "description": None, "headline": None, "subtitle": None,
        "icon": absolute(doc["images"]["icon"]),
        "wordmark": None, "wordmark_dark": None, "screenshot": None, "screenshot_dark": None,
        "social_image": None, "theme": None, "links": [], "source_url": None,
        "releases": {"stable": None, "beta": None}, "recent": [], "formats": [],
        "features": [], "pages": [], "updated_at": None,
    }
    if status in ("unpublished", "off"):
        return out

    hero = next((x for x in doc["sections"] if x["type"] == "hero" and x["enabled"]),
                next((x for x in doc["sections"] if x["type"] == "hero"), None))
    description = plain(doc["seo"]["description"]) or None
    images = doc["images"]
    out.update(
        tagline=plain(doc["footer"].get("tagline")) or description,
        description=description,
        headline=plain(hero.get("title")) or None if hero else None,
        subtitle=plain(hero.get("subtitle")) or None if hero else None,
        wordmark=absolute(images.get("wordmark")),
        wordmark_dark=absolute(images.get("wordmark_dark")),
        screenshot=absolute(hero.get("screenshot")) if hero else None,
        screenshot_dark=absolute(hero.get("screenshot_dark")) if hero else None,
        social_image=absolute(images.get("social")),
        updated_at=site.meta("live")["updated_at"],
    )

    theme = doc["theme"]

    def colors(mode: dict) -> dict:
        return {k: v for k, v in mode.items() if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v)}

    def font(value: str) -> str:
        return absolute(value) if (value or "").startswith("/") else value

    out["theme"] = {"light": colors(theme["light"]), "dark": colors(theme["dark"]),
                    "font_heading": font(theme["font_heading"]), "font_body": font(theme["font_body"])}

    # Links: the header's, its icon links, then the footer's, each once.
    links, seen = [], set()
    candidates = [(x, None) for x in doc["nav"]["links"]] + [(x, x.get("icon")) for x in doc["nav"]["icon_links"]] \
        + [(x, None) for x in doc["footer"]["links"]]
    for item, ico in candidates:
        url = absolute(s.link(item.get("url")))
        if url and url not in seen:
            seen.add(url)
            links.append({"label": plain(item.get("label")) or None, "url": url, "icon": icon(ico)})
    out["links"] = links

    # The source: the app's own source link, else the first forge address
    # among the links and the hero's buttons.
    forge = [doc["app"].get("source_url")] + [x.get("url") for x in doc["nav"]["links"]] \
        + [x.get("url") for x in doc["nav"]["icon_links"]] \
        + [b.get("url") for b in (hero.get("buttons") or [] if hero else [])] \
        + [x.get("url") for x in doc["footer"]["links"]]
    out["source_url"] = next((r for r in (source_repo(s.link(u)) for u in forge if u) if r), None)

    # Releases: the newest version of each channel, in any format.
    for channel in ("stable", "beta"):
        version = s.newest_version(channel)
        if version:
            entries = releases.history(channel, 20)
            entry = next((e for e in entries if e["version"] == version), entries[0] if entries else None)
            out["releases"][channel] = {"version": version,
                                        "published_at": entry["published_at"] if entry else None}
    out["recent"] = [{"version": e["version"], "channel": e["channel"], "published_at": e["published_at"],
                      "notes_md": s.fill(e["notes"]) or None}
                     for e in releases.history(None, RECENT_KEPT)]

    pk = s.repo["packages"]
    live = {"flatpak": bool(s.repo["stable"] or s.repo["beta"])}
    live.update({f: bool(pk[f]["stable"] or pk[f]["beta"]) for f in site.PACKAGE_FORMATS})
    out["formats"] = [f for f in FORMATS if live.get(f)]

    features = next((x for x in doc["sections"] if x["type"] == "features" and x["enabled"]), None)
    out["features"] = [{"title": plain(c.get("title")) or None, "body_md": s.fill(c.get("body")) or None,
                        "icon": icon(c.get("icon")), "color": c.get("color") or None}
                       for c in (features or {}).get("cards", [])[:FEATURES_KEPT]]
    out["pages"] = [{"title": plain(p["title"]) or p["slug"], "url": f"{base}/{p['slug']}"}
                    for p in doc["pages"] if p["published"]]
    return out
