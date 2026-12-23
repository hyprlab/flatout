"""The JSON API, version 1, under /api/v1.

One set of endpoints serves three kinds of caller:

* the admin pages, signed in with a session and sending the X-CSRF header;
* scripts and CI jobs, with an API token: ``Authorization: Bearer fo_…``;
* AI agents, through the MCP server (mcp.py), which calls these same handlers.

Errors are ``{"error": "a sentence"}``; a document that doesn't validate adds
``"errors": [{"path": "$.sections[2].title", "message": "…"}]`` with status 422.
The OpenAPI description is at /api/v1/openapi.json (openapi.py).
"""
from __future__ import annotations

import functools
import hashlib
import secrets
from datetime import timedelta

from flask import Blueprint, g, jsonify, request
from flask_login import current_user

from . import __version__, media, site, site_schema
from .models import ApiToken, Media, db, utcnow

bp = Blueprint("api", __name__, url_prefix="/api/v1")

#: What a token may be allowed to do. Every token can read.
SCOPES = {
    "read": "Read the site, media, releases, the repository and install numbers",
    "site": "Change and publish the site, and upload or delete media",
    "releases": "Upload, promote, roll back and withdraw releases and packages",
}
TOKEN_PREFIX = "fo_"


class ApiError(Exception):
    def __init__(self, status: int, message: str, errors: list | None = None, **extra):
        super().__init__(message)
        self.status, self.message, self.errors, self.extra = status, message, errors, extra


@bp.errorhandler(ApiError)
def _api_error(err: ApiError):
    body = {"error": err.message, **err.extra}
    if err.errors:
        body["errors"] = err.errors
    return jsonify(body), err.status


@bp.errorhandler(site_schema.Invalid)
def _invalid(err: site_schema.Invalid):
    first = err.errors[0]
    more = f" (and {len(err.errors) - 1} more)" if len(err.errors) > 1 else ""
    return jsonify(error=f"{first['path']}: {first['message']}{more}", errors=err.errors), 422


# ———————————————————————————— Who is calling ————————————————————————————

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_from_header() -> str | None:
    header = request.headers.get("Authorization", "")
    if header[:7].lower() == "bearer ":
        return header[7:].strip()
    return None


def resolve_token(token: str) -> ApiToken | None:
    row = ApiToken.query.filter_by(token_hash=hash_token(token)).first()
    if row is None or (row.expires_at and row.expires_at < utcnow()):
        return None
    now = utcnow()
    # Written at most once a minute, so a busy script doesn't hold the lock.
    if row.last_used_at is None or now - row.last_used_at > timedelta(minutes=1):
        row.last_used_at = now
        db.session.commit()
    return row


def authenticate(scope: str) -> None:
    """Sets g.actor (a name for logs and history) or raises ApiError.

    A request with a bearer token is judged by the token alone, never by a
    session cookie riding along, so a token's scopes always hold.
    """
    token = token_from_header()
    if token is not None:
        row = resolve_token(token)
        if row is None:
            raise ApiError(401, "This API token is unknown, revoked or expired.")
        if scope != "read" and scope not in row.scope_set:
            raise ApiError(403, f'This token lacks the "{scope}" scope.')
        g.api_user = row.user
        g.actor = f"{row.user.display_name} (token {row.name})"
        return
    if not current_user.is_authenticated:
        raise ApiError(401, "Sign in, or send an API token: Authorization: Bearer <token>.")
    g.api_user = current_user._get_current_object()
    g.actor = current_user.display_name


def needs(scope: str):
    def wrap(view):
        @functools.wraps(view)
        def inner(*args, **kwargs):
            authenticate(scope)
            return view(*args, **kwargs)
        inner.api_scope = scope
        return inner
    return wrap


def public(view):
    """An endpoint anyone may call, signed in or not: it answers only what
    the public site shows already."""
    view.api_public = True
    return view


def body() -> dict:
    data = request.get_json(silent=True)
    if data is None:
        if request.data:
            raise ApiError(400, "The body isn't valid JSON.")
        return {}
    if not isinstance(data, dict):
        raise ApiError(400, "The body must be a JSON object.")
    return data


# ———————————————————————————— Index ————————————————————————————

@bp.route("")
@bp.route("/")
@needs("read")
def index():
    return jsonify(
        name="Flatout", version=__version__,
        openapi=f"{site.base_url()}/api/v1/openapi.json",
        mcp=f"{site.base_url()}/mcp",
        you=g.actor,
    )


# ———————————————————————————— The site ————————————————————————————

def _site_response(name: str = "draft", doc: dict | None = None):
    return jsonify(
        version=name,
        document=doc if doc is not None else site.get(name),
        has_unpublished_changes=site.has_changes(),
        updated=site.meta(name),
        # Who sees the site: publishing changes doesn't change it.
        site_status=site.status(),
    )


@bp.route("/site/schema")
@needs("read")
def site_schema_view():
    return jsonify(site_schema.schema_json())


@bp.route("/site")
@needs("read")
def site_get():
    name = request.args.get("version", "draft")
    if name not in ("draft", "live"):
        raise ApiError(400, 'version is "draft" or "live".')
    return _site_response(name)


def _check_base() -> None:
    """Optional optimistic locking. A client that sends the draft's
    ``updated.updated_at`` it last saw as X-Draft-Base gets a 409, instead of
    overwriting, when someone else (a person, a script, an agent) has saved
    the draft since."""
    base = request.headers.get("X-Draft-Base")
    if base:
        current = site.meta("draft")
        if current["updated_at"] != base:
            raise ApiError(409, f"{current['updated_by']} changed the draft since you loaded it. "
                                "Reload to see their changes.")


@bp.route("/site", methods=["PUT"])
@needs("site")
def site_put():
    _check_base()
    doc = site.save_draft(body(), g.actor)
    return _site_response("draft", doc)


@bp.route("/site", methods=["PATCH"])
@needs("site")
def site_patch():
    """A JSON Merge Patch (RFC 7396) on the draft: objects merge, null
    removes a key (which then falls back to its default), lists replace."""
    _check_base()
    patched = site.merge_patch(site.get("draft"), body())
    doc = site.save_draft(patched, g.actor)
    return _site_response("draft", doc)


@bp.route("/site/publish", methods=["POST"])
@needs("site")
def site_publish():
    from . import hub
    note = str(body().get("note") or "")
    doc = site.publish(g.actor, note)
    hub.ping()
    return _site_response("live", doc)


@bp.route("/site/status")
@needs("read")
def site_status_get():
    """Who sees the site: published, maintenance (a "back soon" page,
    answered 503), unpublished (a "coming soon" page) or off (no website: a
    short page about the repository, or a redirect to another address), and
    the text of those pages. The repository keeps serving whatever the status."""
    return jsonify(site.status_json())


@bp.route("/site/status", methods=["PATCH"])
@needs("site")
def site_status_set():
    """{"status": "maintenance"} switches at once. "pages" changes the status
    pages' text: {"maintenance": {"title", "message", "until" (ISO 8601 or
    empty), "updates_note"}, "unpublished": {"title", "message",
    "updates_note"}, "off": {"title", "message", "redirect" (an http(s)
    address visitors are sent to, or empty), "install_note"}}. Text may use
    placeholders such as {app_name}."""
    data = body()
    unknown = set(data) - {"status", "pages"}
    if unknown:
        raise ApiError(400, f"Not a field here: {', '.join(sorted(unknown))}.")
    pages = data.get("pages")
    if pages is not None and not isinstance(pages, dict):
        raise ApiError(400, "pages must be an object.")
    from . import hub
    before = site.status()
    out = site.set_status(data.get("status"), pages)
    if out["status"] != before:
        hub.ping()
    return jsonify(out)


@bp.route("/site/discard", methods=["POST"])
@needs("site")
def site_discard():
    doc = site.discard_draft(g.actor)
    return _site_response("draft", doc)


@bp.route("/site/revisions")
@needs("read")
def site_revisions():
    return jsonify(revisions=site.revisions(100))


@bp.route("/site/revisions/<int:revision_id>/restore", methods=["POST"])
@needs("site")
def site_restore(revision_id):
    doc = site.restore_revision(revision_id, g.actor)
    if doc is None:
        raise ApiError(404, "There is no revision with that id.")
    return _site_response("draft", doc)


@bp.route("/site/preview")
@needs("read")
def site_preview():
    """The draft homepage as HTML, so an agent can read what it changed."""
    from .public import render_home
    return render_home(site.get("draft"), preview=True)


# ——— Sections, one at a time ———

def _find_section(doc: dict, section_id: str) -> int:
    for i, s in enumerate(doc["sections"]):
        if s["id"] == section_id:
            return i
    raise ApiError(404, f'There is no section "{section_id}".')


@bp.route("/site/sections")
@needs("read")
def sections_list():
    doc = site.get("live" if request.args.get("version") == "live" else "draft")
    return jsonify(sections=[
        {"id": s["id"], "type": s["type"], "enabled": s["enabled"],
         "title": s.get("title") or s.get("eyebrow") or "",
         "type_label": site_schema.SECTION_TYPES[s["type"]].label}
        for s in doc["sections"]
    ], types={k: {"label": t.label, "description": t.description} for k, t in site_schema.SECTION_TYPES.items()})


@bp.route("/site/sections", methods=["POST"])
@needs("site")
def sections_add():
    """Add a section: {"type": "faq", "after": "features", "values": {...}}.
    Without "after" it goes at the end; "position": 0 puts it first."""
    data = body()
    stype = data.get("type")
    if stype not in site_schema.SECTION_TYPES:
        raise ApiError(400, "type is one of: " + ", ".join(site_schema.SECTION_TYPES))
    doc = site.get("draft")
    section = site_schema.new_section(stype, {s["id"] for s in doc["sections"]})
    if data.get("id"):
        section["id"] = str(data["id"])
    values = data.get("values") or {}
    if not isinstance(values, dict):
        raise ApiError(400, "values must be an object.")
    section = site.merge_patch(section, values)
    if "after" in data:
        at = _find_section(doc, str(data["after"])) + 1
    elif isinstance(data.get("position"), int):
        at = max(0, min(len(doc["sections"]), data["position"]))
    else:
        at = len(doc["sections"])
    doc["sections"].insert(at, section)
    doc = site.save_draft(doc, g.actor)
    return jsonify(section=doc["sections"][at], position=at), 201


@bp.route("/site/sections/<section_id>")
@needs("read")
def section_get(section_id):
    doc = site.get("draft")
    return jsonify(section=doc["sections"][_find_section(doc, section_id)])


@bp.route("/site/sections/<section_id>", methods=["PATCH"])
@needs("site")
def section_patch(section_id):
    doc = site.get("draft")
    i = _find_section(doc, section_id)
    patch = body()
    patch.pop("type", None)   # a section keeps its type; add a new one instead
    doc["sections"][i] = site.merge_patch(doc["sections"][i], patch)
    doc = site.save_draft(doc, g.actor)
    return jsonify(section=doc["sections"][i])


@bp.route("/site/sections/<section_id>", methods=["DELETE"])
@needs("site")
def section_delete(section_id):
    doc = site.get("draft")
    removed = doc["sections"].pop(_find_section(doc, section_id))
    site.save_draft(doc, g.actor)
    return jsonify(removed=removed)


@bp.route("/site/sections/order", methods=["POST"])
@needs("site")
def sections_order():
    """{"ids": [...]}: every section's id, in the new order."""
    ids = body().get("ids")
    doc = site.get("draft")
    current = [s["id"] for s in doc["sections"]]
    if not isinstance(ids, list) or sorted(map(str, ids)) != sorted(current):
        raise ApiError(400, "ids must list every section's id exactly once.")
    by_id = {s["id"]: s for s in doc["sections"]}
    doc["sections"] = [by_id[i] for i in ids]
    doc = site.save_draft(doc, g.actor)
    return jsonify(order=[s["id"] for s in doc["sections"]])


# ———————————————————————————— Getting started ————————————————————————————

@bp.route("/setup-checklist")
@needs("read")
def setup_checklist_get():
    """The Overview's getting-started list: each step's detected state,
    the choice made by hand if any, and whether the list is hidden."""
    from . import checklist
    return jsonify(checklist.state())


@bp.route("/setup-checklist", methods=["PATCH"])
@needs("site")
def setup_checklist_set():
    """{"steps": {"theme": true}} ticks a step by hand, false unticks it,
    null hands it back to detection; {"hidden": true} hides the list."""
    from . import checklist
    data = body()
    unknown = set(data) - {"hidden", "steps"}
    if unknown:
        raise ApiError(400, f"Not a field here: {', '.join(sorted(unknown))}.")
    hidden = data.get("hidden")
    if hidden is not None and not isinstance(hidden, bool):
        raise ApiError(400, "hidden must be true or false.")
    steps = data.get("steps") or {}
    if not isinstance(steps, dict):
        raise ApiError(400, "steps must be an object.")
    for key, value in steps.items():
        if key not in checklist.STEPS:
            raise ApiError(400, f"{key} isn't a step; the steps are {', '.join(checklist.STEPS)}.")
        if value is not None and not isinstance(value, bool):
            raise ApiError(400, f"{key} must be true, false or null.")
    return jsonify(checklist.update(hidden, steps))


# ———————————————————————————— Media ————————————————————————————

@bp.route("/media")
@needs("read")
def media_list():
    query = Media.query
    if request.args.get("kind") in ("image", "font"):
        query = query.filter_by(kind=request.args["kind"])
    used = site.media_in_use()
    return jsonify(media=[media.as_json(m, used) for m in query.order_by(Media.id.desc())])


@bp.route("/media", methods=["POST"])
@needs("site")
def media_upload():
    """Multipart with a "file" field (and optional "alt"), or JSON
    {"filename": "...", "data_base64": "...", "alt": "..."} for clients that
    can't send multipart, agents among them."""
    import base64
    # Media are small; refuse a bigger body before reading it, so an
    # oversized request can't be used to exhaust memory. The limit leaves
    # room for base64 inflation and multipart framing.
    limit = media.MAX_IMAGE * 4 // 3 + 64 * 1024
    if (request.content_length or 0) > limit:
        raise ApiError(413, f"Media can be {media.MAX_IMAGE // (1024 * 1024)} MB at most.")
    if request.files.get("file"):
        upload = request.files["file"]
        data, name, alt = upload.read(), upload.filename or "", request.form.get("alt", "")
    else:
        payload = body()
        try:
            data = base64.b64decode(payload.get("data_base64") or "", validate=True)
        except ValueError:
            raise ApiError(400, "data_base64 isn't valid base64.")
        name, alt = str(payload.get("filename") or ""), str(payload.get("alt") or "")
    try:
        item = media.store(data, name, alt)
    except media.Rejected as err:
        raise ApiError(400, str(err))
    return jsonify(media=media.as_json(item, site.media_in_use())), 201


@bp.route("/media/<int:media_id>", methods=["PATCH"])
@needs("site")
def media_update(media_id):
    item = db.session.get(Media, media_id) or _missing("file")
    data = body()
    if "alt" in data:
        item.alt = str(data["alt"] or "")[:300]
    if "name" in data and str(data["name"]).strip():
        item.original_name = str(data["name"]).strip()[:255]
    db.session.commit()
    return jsonify(media=media.as_json(item, site.media_in_use()))


@bp.route("/media/<int:media_id>", methods=["DELETE"])
@needs("site")
def media_delete(media_id):
    item = db.session.get(Media, media_id) or _missing("file")
    if item.url in site.media_in_use():
        raise ApiError(409, "The site still uses this file. Remove it from the draft, publish, then delete it.")
    media.delete(item)
    return jsonify(deleted=media_id)


def _missing(what: str):
    raise ApiError(404, f"There is no {what} with that id.")


# ———————————————————————————— Tokens ————————————————————————————
# Managed from the admin with a session only: a token can't mint tokens.

def _token_json(t: ApiToken) -> dict:
    return {
        "id": t.id, "name": t.name, "prefix": t.prefix, "scopes": sorted(t.scope_set),
        "owner": t.user.display_name,
        "created_at": t.created_at.isoformat() + "Z",
        "last_used_at": t.last_used_at.isoformat() + "Z" if t.last_used_at else None,
        "expires_at": t.expires_at.isoformat() + "Z" if t.expires_at else None,
    }


def _session_only():
    if token_from_header() is not None:
        raise ApiError(403, "API tokens are managed in the admin, not with a token.")
    authenticate("read")


@bp.route("/tokens")
def tokens_list():
    _session_only()
    rows = ApiToken.query.order_by(ApiToken.created_at.desc()).all()
    if not g.api_user.is_admin:
        rows = [t for t in rows if t.user_id == g.api_user.id]
    return jsonify(tokens=[_token_json(t) for t in rows], scopes=SCOPES)


@bp.route("/tokens", methods=["POST"])
def tokens_create():
    _session_only()
    data = body()
    name = str(data.get("name") or "").strip()[:80]
    if not name:
        raise ApiError(400, "Give the token a name, such as the script or agent that will use it.")
    scopes = {"read"} | {s for s in (data.get("scopes") or []) if s in SCOPES}
    if scopes - {"read"} and not g.api_user.is_admin:
        # A writing token is as powerful as an admin's session; only admins mint one.
        raise ApiError(403, "Only an admin can mint a token that can change the site or the repository.")
    days = data.get("expires_in_days")
    expires = None
    if days not in (None, "", 0):
        try:
            days = int(days)
        except (TypeError, ValueError):
            raise ApiError(400, "expires_in_days must be a number.")
        if not 1 <= days <= 3650:
            raise ApiError(400, "expires_in_days must be between 1 and 3650.")
        expires = utcnow() + timedelta(days=days)
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = ApiToken(user_id=g.api_user.id, name=name, prefix=token[:10], token_hash=hash_token(token),
                   scopes=" ".join(sorted(scopes)), expires_at=expires)
    db.session.add(row)
    db.session.commit()
    # The only time the token itself is ever sent.
    return jsonify(token=token, details=_token_json(row)), 201


@bp.route("/tokens/<int:token_id>", methods=["DELETE"])
def tokens_revoke(token_id):
    _session_only()
    row = db.session.get(ApiToken, token_id) or _missing("token")
    if not g.api_user.is_admin and row.user_id != g.api_user.id:
        _missing("token")   # don't confirm another user's token exists
    db.session.delete(row)
    db.session.commit()
    return jsonify(revoked=token_id)


# ———————————————————————————— Releases ————————————————————————————

_LOOK_UP = object()


def _write_fresh(rows: list) -> None:
    """Write new rows in a transaction of their own. In WAL mode a
    transaction that read before the job thread wrote can't write after it:
    SQLite refuses at once ("database is locked") instead of waiting, and the
    job thread is often busy publishing the file uploaded just before. So the
    read ends first, and the rows get their ids before anything reads again."""
    db.session.commit()
    db.session.add_all(rows)
    db.session.flush()


def _release_json(r, with_log: bool = False, job=_LOOK_UP) -> dict:
    from .models import Job
    if job is _LOOK_UP:
        job = Job.query.filter_by(release_id=r.id).order_by(Job.id.desc()).first()
    out = {
        "id": r.id, "app_id": r.app_id, "arch": r.arch, "channel": r.channel,
        "version": r.version, "notes": r.notes, "status": r.status, "commit": r.commit,
        "runtime": r.runtime, "origin": r.origin, "from_release": r.origin_release_id,
        "rebase_to": r.rebase_to or None,
        "bundle": {"available": bool(r.bundle_file), "size": r.bundle_size, "sha256": r.bundle_sha256},
        "error": r.error or None, "created_by": r.created_by,
        "created_at": r.created_at.isoformat() + "Z",
        "published_at": r.published_at.isoformat() + "Z" if r.published_at else None,
        "job": _job_json(job, with_log) if job else None,
    }
    return out


def _latest_job(**by):
    from .models import Job
    return Job.query.filter_by(**by).order_by(Job.id.desc()).first()


def _job_json(j, with_log: bool = True) -> dict:
    out = {"id": j.id, "kind": j.kind, "status": j.status, "release_id": j.release_id, "package_id": j.package_id,
           "created_by": j.created_by, "created_at": j.created_at.isoformat() + "Z",
           "started_at": j.started_at.isoformat() + "Z" if j.started_at else None,
           "finished_at": j.finished_at.isoformat() + "Z" if j.finished_at else None}
    if with_log:
        out["log"] = j.log
    return out


def _ready_for_releases() -> None:
    from . import repo
    missing = [name for name, ok in repo.tools().items() if not ok]
    if missing:
        raise ApiError(503, f"{', '.join(missing)} isn't installed here. Run Flatout from its Docker image.")
    if not repo.key_fingerprint():
        raise ApiError(409, "The repository has no signing key yet. Create or import one first.")


def _channel(value, default="stable") -> str:
    from .releases import CHANNELS
    channel = str(value or default)
    if channel not in CHANNELS:
        raise ApiError(400, "channel is stable or beta.")
    return channel


@bp.route("/releases")
@needs("read")
def releases_list():
    from .models import Release
    query = Release.query
    if request.args.get("channel"):
        query = query.filter_by(channel=_channel(request.args["channel"]))
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    limit = min(max(request.args.get("limit", 50, type=int), 1), 500)
    rows = query.order_by(Release.id.desc()).limit(limit).all()
    return jsonify(releases=[_release_json(r) for r in rows])


# ———— Bundles in pieces ————
# For a bundle larger than a proxy lets through in one request (Cloudflare
# refuses bodies over 100 MB): start an upload, PUT the pieces, then create
# the release with {"upload": id}. chunks.py says how pieces behave.

def _uploads_dir():
    from pathlib import Path
    from flask import current_app
    return Path(current_app.config["DATA_DIR"]) / "uploads"


def _chunk_error(err):
    raise ApiError(err.status, str(err), received=err.received) if err.received is not None \
        else ApiError(err.status, str(err))


@bp.route("/uploads", methods=["POST"])
@needs("releases")
def upload_start():
    """Start sending a bundle in pieces: {"size": bytes} answers with the
    upload's "id" and the "chunk_size" to send. PUT each piece to
    /uploads/{id}?offset=N, then POST /releases with {"upload": id}."""
    import shutil
    from flask import current_app
    from . import chunks
    _ready_for_releases()
    try:
        size = int(body().get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        raise ApiError(400, "Send the bundle's size in bytes, more than zero.")
    limit = current_app.config["MAX_UPLOAD_MB"] * 1024 * 1024
    if size > limit:
        raise ApiError(413, f"Bundles can be {current_app.config['MAX_UPLOAD_MB']} MB at most (MAX_UPLOAD_MB).")
    _uploads_dir().mkdir(exist_ok=True)
    free = shutil.disk_usage(_uploads_dir()).free
    planned = chunks.planned_total(_uploads_dir())
    if free < (planned + size) * 1.2 + 100 * 1024 * 1024:
        raise ApiError(507, f"Not enough free disk space for a bundle of {size // (1024 * 1024)} MB"
                            + (f" with another {planned // (1024 * 1024)} MB of uploads already arriving."
                               if planned else "."))
    upload_id = chunks.start(_uploads_dir(), size)
    return jsonify(id=upload_id, size=size, received=0,
                   chunk_size=chunks.chunk_size(current_app.config.get("MAX_CONTENT_LENGTH"))), 201


@bp.route("/uploads/<upload_id>", methods=["PUT"])
@needs("releases")
def upload_piece(upload_id):
    """One piece, as the raw request body, at ?offset=N (bytes from the
    start). A piece sent again is taken once; one out of place answers 409
    with "received", where to carry on from."""
    from . import chunks
    try:
        offset = int(request.args.get("offset", ""))
    except ValueError:
        raise ApiError(400, "Say where the piece goes with ?offset=.")
    try:
        chunks.add(_uploads_dir(), upload_id, offset, request.stream, request.content_length)
        return jsonify(chunks.state(_uploads_dir(), upload_id))
    except chunks.ChunkError as err:
        _chunk_error(err)


@bp.route("/uploads/<upload_id>")
@needs("releases")
def upload_get(upload_id):
    """How much of an upload has arrived, to resume it."""
    from . import chunks
    try:
        return jsonify(chunks.state(_uploads_dir(), upload_id))
    except chunks.ChunkError as err:
        _chunk_error(err)


@bp.route("/uploads/<upload_id>", methods=["DELETE"])
@needs("releases")
def upload_cancel(upload_id):
    from . import chunks
    try:
        chunks.discard(_uploads_dir(), chunks.folder(_uploads_dir(), upload_id).name)
    except chunks.ChunkError as err:
        _chunk_error(err)
    return jsonify(ok=True)


def _store_bundle(rel, save) -> None:
    """Put the bundle in bundles/ under a temporary name (``save(dest)``),
    and note its size and hash on the release."""
    import hashlib
    import uuid
    from . import repo
    name = f"incoming-{uuid.uuid4().hex}.flatpak"
    dest = repo.bundles_dir() / name
    save(dest)
    digest = hashlib.sha256()
    with open(dest, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    rel.bundle_file, rel.bundle_size, rel.bundle_sha256 = name, dest.stat().st_size, digest.hexdigest()
    if not rel.bundle_size:
        dest.unlink(missing_ok=True)
        raise ApiError(400, "The uploaded file is empty.")


@bp.route("/releases", methods=["POST"])
@needs("releases")
def releases_create():
    """Upload a bundle: multipart with "file" (a .flatpak made by
    `flatpak build-bundle`), "channel", and optional "version" and "notes".
    Or JSON with "upload" (an id from POST /uploads, for a bundle sent in
    pieces) or "url" (to have Flatout download it), and the same fields.
    Answers 202 at once; the import runs as a job."""
    from . import chunks, jobs
    from .models import Release
    _ready_for_releases()
    # End the read the checks above began before taking in the bundle, which
    # can take minutes: SQLite won't let a transaction write if another
    # wrote while it was open, and the job thread writes as it imports.
    db.session.commit()
    upload = request.files.get("file")
    if upload is not None:
        fields = request.form
    else:
        fields = body()
        if not fields.get("url") and not fields.get("upload"):
            raise ApiError(400, 'Send the bundle as a multipart "file" field, or JSON with "upload" '
                                '(sent in pieces to /uploads) or a "url" to fetch it from.')
        if fields.get("url") and not str(fields["url"]).startswith(("https://", "http://")):
            raise ApiError(400, "url must be an http(s) address.")
    channel = _channel(fields.get("channel"))
    rel = Release(app_id="", arch="", channel=channel, status="queued", created_by=g.actor,
                  version=str(fields.get("version") or "").strip()[:60],
                  notes=str(fields.get("notes") or "")[:20000])
    payload = {}
    # Stored and hashed before the row is written, so no transaction is open
    # while a large file is copied.
    if upload is not None:
        _store_bundle(rel, upload.save)
    elif fields.get("upload"):
        upload_id = str(fields["upload"])
        try:
            chunks.complete_file(_uploads_dir(), upload_id)
        except chunks.ChunkError as err:
            _chunk_error(err)
        _store_bundle(rel, lambda dest: chunks.take(_uploads_dir(), upload_id, dest))
    else:
        payload["url"] = str(fields["url"])
    _write_fresh([rel])
    job = jobs.enqueue("import", rel.id, payload, g.actor)
    return jsonify(release=_release_json(rel), job=_job_json(job)), 202


@bp.route("/releases/<int:release_id>")
@needs("read")
def release_get(release_id):
    from .models import Release
    rel = db.session.get(Release, release_id) or _missing("release")
    return jsonify(release=_release_json(rel, with_log=True))


@bp.route("/releases/<int:release_id>", methods=["PATCH"])
@needs("releases")
def release_update(release_id):
    """Change the notes or the version label shown on the site. The build
    itself can't change; upload a new one for that."""
    from .models import Release
    rel = db.session.get(Release, release_id) or _missing("release")
    data = body()
    if "notes" in data:
        rel.notes = str(data["notes"] or "")[:20000]
    if "version" in data and str(data["version"]).strip():
        rel.version = str(data["version"]).strip()[:60]
    db.session.commit()
    return jsonify(release=_release_json(rel))


@bp.route("/releases/<int:release_id>/rollback", methods=["POST"])
@needs("releases")
def release_rollback(release_id):
    """Make an earlier build the live one again, as a new commit (Flatpak
    won't update to an older one)."""
    from . import jobs
    from .models import Release
    _ready_for_releases()
    target = db.session.get(Release, release_id) or _missing("release")
    if target.status not in ("superseded", "live") or not target.commit:
        raise ApiError(409, "Only a build that was live can be brought back.")
    rel = Release(app_id=target.app_id, arch=target.arch, channel=target.channel, version=target.version,
                  notes=target.notes, status="queued", origin="rollback", origin_release_id=target.id,
                  bundle_file=target.bundle_file, bundle_size=target.bundle_size,
                  bundle_sha256=target.bundle_sha256, created_by=g.actor)
    _write_fresh([rel])
    job = jobs.enqueue("rollback", rel.id, {}, g.actor)
    return jsonify(release=_release_json(rel), job=_job_json(job)), 202


@bp.route("/releases/<int:release_id>/withdraw", methods=["POST"])
@needs("releases")
def release_withdraw(release_id):
    """Take a build out and delete its download. A live build gives its
    place to the one before it, which installed copies go back to when they
    next update; with nothing before it, the channel loses that
    architecture. A withdrawn build can't be brought back."""
    from . import jobs
    from .models import Release
    rel = db.session.get(Release, release_id) or _missing("release")
    if rel.status not in ("live", "superseded"):
        raise ApiError(409, "Only a published build can be withdrawn.")
    if rel.status == "live":
        _ready_for_releases()
    job = jobs.enqueue("withdraw", rel.id, {}, g.actor)
    return jsonify(release=_release_json(rel), job=_job_json(job)), 202


@bp.route("/releases/promote", methods=["POST"])
@needs("releases")
def releases_promote():
    """Copy the live builds of one channel to another, usually beta to
    stable: {"from": "beta", "to": "stable"}, optionally "arch" and "notes"."""
    from . import jobs
    from .models import Release
    _ready_for_releases()
    data = body()
    source, dest = _channel(data.get("from"), "beta"), _channel(data.get("to"), "stable")
    if source == dest:
        raise ApiError(400, "from and to must be different channels.")
    heads = Release.query.filter_by(channel=source, status="live").all()
    if data.get("arch"):
        heads = [h for h in heads if h.arch == data["arch"]]
    if not heads:
        raise ApiError(409, f"The {source} channel has no live build to promote.")
    created = []
    for head in heads:
        rel = Release(app_id=head.app_id, arch=head.arch, channel=dest, version=head.version,
                      notes=str(data["notes"]) if data.get("notes") is not None else head.notes,
                      status="queued", origin="promote", origin_release_id=head.id,
                      bundle_file=head.bundle_file, bundle_size=head.bundle_size,
                      bundle_sha256=head.bundle_sha256, created_by=g.actor)
        created.append(rel)
    _write_fresh(created)
    jobs.enqueue_many([("promote", rel.id, None) for rel in created], g.actor)
    return jsonify(promoted=[{"release": _release_json(rel), "job": _job_json(_latest_job(release_id=rel.id))}
                             for rel in created]), 202


@bp.route("/channels/<channel>/end", methods=["POST"])
@needs("releases")
def channel_end(channel):
    """Retire a channel. Installed copies are told no more updates will come,
    with the message given. The beta section disappears from the site."""
    from . import jobs
    from .models import Release
    _ready_for_releases()
    channel = _channel(channel)
    if not Release.query.filter_by(channel=channel, status="live").first():
        raise ApiError(409, f"The {channel} channel has no live builds.")
    message = str(body().get("message") or "").strip()[:300]
    job = jobs.enqueue("end", None, {"channel": channel, "message": message}, g.actor)
    return jsonify(job=_job_json(job)), 202


# ———— Packages: RPM, Debian, other files ————

def _package_json(p, with_log: bool = False, job=_LOOK_UP) -> dict:
    from . import packages
    from .models import Job
    if job is _LOOK_UP:
        job = Job.query.filter_by(package_id=p.id).order_by(Job.id.desc()).first()
    url = f"{site.base_url()}/download/{packages.download_name(p)}" if p.status == "live" and p.format else None
    return {
        "id": p.id, "format": p.format or None, "channel": p.channel, "name": p.name or None,
        "version": p.version, "evr": p.evr or None, "arch": p.arch or None, "summary": p.summary,
        "notes": p.notes, "status": p.status, "origin": p.origin, "from_package": p.origin_package_id,
        "file": {"size": p.size, "sha256": p.sha256, "url": url,
                 # What an installed AppImage checks for updates.
                 "zsync_url": f"{url}.zsync" if url and packages.zsync_path(p) else None},
        # A Mac app: the build number Sparkle compares (also evr), the lowest
        # macOS it runs on, and the signature the appcast gives.
        "sparkle": {"build": p.evr or None, "minimum_system_version": p.min_os or None,
                    "ed_signature": p.signature or None} if p.format == "macos" else None,
        # A Windows app: an .exe or an .msi, the Windows its appcast item is
        # for (sparkle:os), and the signature WinSparkle checks.
        "winsparkle": {"kind": p.control or None, "os": packages.windows.OS.get(p.arch) if p.arch else None,
                       "ed_signature": p.signature or None} if p.format == "windows" else None,
        "snap": {"confinement": p.control or None} if p.format == "snap" else None,
        "error": p.error or None, "created_by": p.created_by,
        "created_at": p.created_at.isoformat() + "Z",
        "published_at": p.published_at.isoformat() + "Z" if p.published_at else None,
        "job": _job_json(job, with_log) if job else None,
    }


def _format_filter(value) -> str:
    from .packages import FORMATS
    if value not in FORMATS:
        raise ApiError(400, "format is rpm, deb, snap, appimage, macos, windows or file.")
    return value


@bp.route("/packages")
@needs("read")
def packages_list():
    """Packages and files, newest first. Filter with ?format=rpm|deb|snap|appimage|macos|windows|file,
    ?channel= and ?status=."""
    from .models import Package
    query = Package.query
    if request.args.get("format"):
        query = query.filter_by(format=_format_filter(request.args["format"]))
    if request.args.get("channel"):
        query = query.filter_by(channel=_channel(request.args["channel"]))
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    limit = min(max(request.args.get("limit", 50, type=int), 1), 500)
    rows = query.order_by(Package.id.desc()).limit(limit).all()
    return jsonify(packages=[_package_json(p) for p in rows])


def _store_package(save) -> tuple[str, int]:
    """Put an upload in packages/incoming (``save(dest)``) and return its
    path there and its size."""
    import uuid
    from . import packages
    name = f"incoming-{uuid.uuid4().hex}"
    dest = packages.incoming_dir() / name
    save(dest)
    size = dest.stat().st_size
    if not size:
        dest.unlink(missing_ok=True)
        raise ApiError(400, "The uploaded file is empty.")
    return f"incoming/{name}", size


@bp.route("/packages", methods=["POST"])
@needs("releases")
def packages_create():
    """Upload a package or a file: multipart with "file", "channel" and
    optional "notes". An .rpm goes into the dnf repository and a .deb into
    the apt repository, signed. A .snap is offered with the commands that
    install it, and listed in the feed an installed one checks. An AppImage is told to update from this site
    and gets a zsync file; its "name" defaults to the file's name without the
    version, so each upload takes over the address installed copies check.
    A Mac app (.dmg, .pkg, or a .zip or tarball holding an .app) is signed
    for Sparkle and offered in the appcast; its build number and lowest
    macOS come from its Info.plist, or from "build" (CFBundleVersion) and
    "minimum_system_version" when given. A Windows app (.exe or .msi) is
    signed for WinSparkle and offered in its appcast; its version and
    processor come from the file unless "version" and "arch" are given.
    Anything else becomes a download,
    named by "name" (default: the file's own name). All take an optional
    "version" and "arch". Or JSON with "upload" (an id from POST /uploads,
    with "filename") or "url", and the same fields. Answers 202 at once; a
    job publishes it."""
    from . import chunks, jobs, packages
    from .models import Package
    db.session.commit()   # end the read before taking in the file (see releases_create)
    upload = request.files.get("file")
    if upload is not None:
        fields = request.form
        original = upload.filename or ""
    else:
        fields = body()
        if not fields.get("url") and not fields.get("upload"):
            raise ApiError(400, 'Send the file as a multipart "file" field, or JSON with "upload" '
                                '(sent in pieces to /uploads) or a "url" to fetch it from.')
        if fields.get("url") and not str(fields["url"]).startswith(("https://", "http://")):
            raise ApiError(400, "url must be an http(s) address.")
        original = str(fields.get("filename") or "") if fields.get("upload") else \
            packages.filename_from_url(str(fields.get("url") or ""))
    original = original.replace("\\", "/").rsplit("/", 1)[-1][:255]
    if original.lower().endswith(".flatpak"):
        raise ApiError(400, "This is a Flatpak bundle. Upload it as a release instead (POST /releases).")
    name = str(fields.get("name") or "").strip()
    if name and not packages.NAME_RE.match(name):
        raise ApiError(400, "name may use letters, digits, dots, dashes and underscores, such as App-x86_64.AppImage.")
    build = str(fields.get("build") or "").strip()
    if build and not packages.sparkle.BUILD_RE.match(build):
        raise ApiError(400, "build is a Mac app's CFBundleVersion, such as 142 or 1.4.2.")
    min_os = str(fields.get("minimum_system_version") or "").strip()
    if min_os and not packages.sparkle.SYSTEM_RE.match(min_os):
        raise ApiError(400, "minimum_system_version is a macOS version, such as 12.0.")
    pkg = Package(channel=_channel(fields.get("channel")), status="queued", created_by=g.actor, name=name,
                  version=str(fields.get("version") or "").strip()[:120],
                  arch=str(fields.get("arch") or "").strip()[:20],
                  evr=build, min_os=min_os,
                  notes=str(fields.get("notes") or "")[:20000])
    payload = {"filename": original, "base": site.base_url()}
    if upload is not None:
        pkg.path, pkg.size = _store_package(upload.save)
    elif fields.get("upload"):
        upload_id = str(fields["upload"])
        try:
            chunks.complete_file(_uploads_dir(), upload_id)
        except chunks.ChunkError as err:
            _chunk_error(err)
        pkg.path, pkg.size = _store_package(lambda dest: chunks.take(_uploads_dir(), upload_id, dest))
    else:
        payload["url"] = str(fields["url"])
    if pkg.path:
        # What it is shows in its first bytes: refuse a package this server
        # can't publish now, rather than queue a job bound to fail.
        stored = packages.root() / pkg.path
        fmt = packages.sniff(stored, original)
        problem = packages.not_ready(fmt, stored, original) if fmt != "flatpak" else \
            "This is a Flatpak bundle. Upload it as a release instead (POST /releases)."
        if problem:
            stored.unlink(missing_ok=True)
            raise ApiError(409 if "signing key" in problem else 400 if fmt == "flatpak" else 503, problem)
        pkg.format = fmt
        if fmt in packages.DOWNLOADS and not (name or original):
            stored.unlink(missing_ok=True)
            raise ApiError(400, 'Say what the file is called: "filename" or "name".')
    _write_fresh([pkg])
    job = jobs.enqueue("package", None, payload, g.actor, package_id=pkg.id)
    return jsonify(package=_package_json(pkg), job=_job_json(job)), 202


@bp.route("/packages/<int:package_id>")
@needs("read")
def package_get(package_id):
    from .models import Package
    pkg = db.session.get(Package, package_id) or _missing("package")
    return jsonify(package=_package_json(pkg, with_log=True))


@bp.route("/packages/<int:package_id>", methods=["PATCH"])
@needs("releases")
def package_update(package_id):
    """Change the notes, or the version label shown on the site. A package's
    own version, the one dnf and apt compare, can't change; build a new one."""
    from .models import Package
    pkg = db.session.get(Package, package_id) or _missing("package")
    data = body()
    if "notes" in data:
        pkg.notes = str(data["notes"] or "")[:20000]
    if "version" in data and str(data["version"]).strip():
        pkg.version = str(data["version"]).strip()[:120]
    db.session.commit()
    return jsonify(package=_package_json(pkg))


@bp.route("/packages/<int:package_id>/withdraw", methods=["POST"])
@needs("releases")
def package_withdraw(package_id):
    """Take a package out of its repository, or a file off the site, and
    delete it. The previous version becomes the newest again for new
    installs; dnf and apt don't take installed copies back to it."""
    from . import jobs
    from .models import Package
    pkg = db.session.get(Package, package_id) or _missing("package")
    if pkg.status not in ("live", "superseded"):
        raise ApiError(409, "Only a published package can be withdrawn.")
    job = jobs.enqueue("package-withdraw", None, {}, g.actor, package_id=pkg.id)
    return jsonify(package=_package_json(pkg), job=_job_json(job)), 202


@bp.route("/packages/promote", methods=["POST"])
@needs("releases")
def packages_promote():
    """Copy the newest packages of one channel to another, usually beta to
    stable: {"from": "beta", "to": "stable"}, optionally "format" and
    "notes". A version the other channel already has is left alone."""
    from . import jobs, packages
    from .models import Package
    data = body()
    source, dest = _channel(data.get("from"), "beta"), _channel(data.get("to"), "stable")
    if source == dest:
        raise ApiError(400, "from and to must be different channels.")
    heads = Package.query.filter_by(channel=source, status="live").all()
    if data.get("format"):
        heads = [h for h in heads if h.format == _format_filter(data["format"])]
    in_dest = Package.query.filter(Package.channel == dest, Package.status.in_(packages.IN_REPO)).all()
    there = {(p.format, p.name, p.arch, p.evr) for p in in_dest if p.format in packages.VERSIONED}
    # An AppImage is changed on the way (it updates from its new channel),
    # so the one already promoted is known by where it came from.
    copied = {p.origin_package_id for p in in_dest if p.format == "appimage"}
    heads = [h for h in heads if (h.format, h.name, h.arch, h.evr) not in there and h.id not in copied]
    if not heads:
        raise ApiError(409, f"The {source} channel has nothing to promote that {dest} doesn't have.")
    for fmt in {h.format for h in heads}:
        problem = packages.not_ready(fmt)
        if problem:
            raise ApiError(409 if "signing key" in problem else 503, problem)
    created = []
    for head in heads:
        pkg = Package(format=head.format, channel=dest, name=head.name, version=head.version, arch=head.arch,
                      notes=str(data["notes"]) if data.get("notes") is not None else head.notes,
                      status="queued", origin="promote", origin_package_id=head.id, created_by=g.actor)
        created.append(pkg)
    base = site.base_url()
    _write_fresh(created)
    jobs.enqueue_many([("package-promote", None, pkg.id, {"base": base}) for pkg in created], g.actor)
    return jsonify(promoted=[{"package": _package_json(pkg), "job": _job_json(_latest_job(package_id=pkg.id))}
                             for pkg in created]), 202


# ———— Versions: a release in every format at once ————
# A version on a channel is every Flatpak build, package and file uploaded
# for it. Versions are matched the way people read them (releases.version_key),
# so 1.4.0~beta.1 from an RPM and 1.4.0-beta.1 from a bundle are one.

PUBLISHED = ("live", "superseded")
# Which status a version shows when its files differ: the first one any has.
VERSION_STATUS = ("processing", "queued", "live", "superseded", "ended", "failed", "withdrawn", "pruned")


def _versions(channel: str | None = None, limit: int = 50) -> list[dict]:
    from sqlalchemy import func
    from .models import Job, Package, Release
    from .releases import version_key
    rq, pq = Release.query, Package.query
    if channel:
        rq, pq = rq.filter_by(channel=channel), pq.filter_by(channel=channel)
    fetch = min(limit * 8, 1000)
    items = [("releases", r) for r in rq.order_by(Release.id.desc()).limit(fetch)] + \
            [("packages", p) for p in pq.order_by(Package.id.desc()).limit(fetch)]
    groups: dict[tuple, dict] = {}
    for kind, row in items:
        # Not read yet: its own entry until the job says what version it is.
        key = (row.channel, version_key(row.version)) if row.version else (row.channel, kind, row.id)
        when = row.published_at or row.created_at
        group = groups.setdefault(key, {"channel": row.channel, "version": row.version, "notes": "",
                                        "when": when, "releases": [], "packages": []})
        group[kind].append(row)
        group["when"] = max(group["when"], when)
        if kind == "releases" and row.version:
            group["version"] = row.version   # the bundle's spelling, the one the site shows
    chosen = sorted(groups.values(), key=lambda v: v["when"], reverse=True)[:limit]
    # Each row's newest job, in two queries rather than one per row.
    newest = {}
    for column, kind in ((Job.release_id, "releases"), (Job.package_id, "packages")):
        ids = [r.id for group in chosen for r in group[kind]]
        if ids:
            newest[kind] = dict(db.session.query(column, func.max(Job.id)).filter(column.in_(ids)).group_by(column))
    wanted = [j for found in newest.values() for j in found.values()]
    by_id = {j.id: j for j in Job.query.filter(Job.id.in_(wanted))} if wanted else {}

    def job_of(kind, row):
        return by_id.get(newest.get(kind, {}).get(row.id))

    out = []
    for group in chosen:
        rows = group["releases"] + group["packages"]
        statuses = {r.status for r in rows}
        notes = next((r.notes for r in rows if r.notes and r.status in PUBLISHED), "") or \
            next((r.notes for r in rows if r.notes), "")
        out.append({
            "channel": group["channel"], "version": group["version"], "notes": notes,
            "status": next((s for s in VERSION_STATUS if s in statuses), rows[0].status),
            "published_at": group["when"].isoformat() + "Z",
            "withdrawable": bool(statuses & set(PUBLISHED)),
            "releases": [_release_json(r, job=job_of("releases", r)) for r in group["releases"]],
            "packages": [_package_json(p, job=job_of("packages", p)) for p in group["packages"]],
        })
    return out


@bp.route("/versions")
@needs("read")
def versions_list():
    """Releases by version, newest first: each version on each channel with
    every Flatpak build, package and file of it. ?channel= and ?limit=
    (versions, default 50). "busy" is true while repository jobs wait or run."""
    from .models import Job
    limit = min(max(request.args.get("limit", 50, type=int), 1), 200)
    channel = _channel(request.args["channel"]) if request.args.get("channel") else None
    busy = Job.query.filter(Job.status.in_(("queued", "running"))).first() is not None
    return jsonify(versions=_versions(channel, limit), busy=busy)


@bp.route("/versions/withdraw", methods=["POST"])
@needs("releases")
def versions_withdraw():
    """Withdraw a version from a channel in every format at once:
    {"channel": "beta", "version": "1.4.0-beta.2"}. Each Flatpak build gives
    its place to the build before it, and each package and file is taken out
    and deleted, as their own withdraw endpoints do."""
    from . import jobs
    from .models import Package, Release
    from .releases import version_key
    data = body()
    channel = _channel(data.get("channel"))
    version = str(data.get("version") or "").strip()
    if not version:
        raise ApiError(400, "Say which version to withdraw.")
    key = version_key(version)
    builds = [r for r in Release.query.filter(Release.channel == channel, Release.status.in_(PUBLISHED))
              if version_key(r.version) == key]
    files = [p for p in Package.query.filter(Package.channel == channel, Package.status.in_(PUBLISHED))
             if version_key(p.version) == key]
    if not builds and not files:
        raise ApiError(409, f"{version} has nothing published on {channel}.")
    if any(r.status == "live" for r in builds):
        _ready_for_releases()
    # Earlier builds of the version first, so none of them is what a live
    # one falls back to.
    builds.sort(key=lambda r: r.status == "live")
    specs = [("withdraw", r.id, None) for r in builds] + [("package-withdraw", None, p.id) for p in files]
    ids = jobs.enqueue_many(specs, g.actor)
    out = [({"release": rid} if kind == "withdraw" else {"package": pid}) | {"job": jid}
           for (kind, rid, pid), jid in zip(specs, ids)]
    return jsonify(withdrawn=out), 202


@bp.route("/jobs")
@needs("read")
def jobs_list():
    from .models import Job
    limit = min(max(request.args.get("limit", 30, type=int), 1), 200)
    rows = Job.query.order_by(Job.id.desc()).limit(limit).all()
    return jsonify(jobs=[_job_json(j, with_log=False) for j in rows])


@bp.route("/jobs/<int:job_id>")
@needs("read")
def job_get(job_id):
    from .models import Job
    job = db.session.get(Job, job_id) or _missing("job")
    return jsonify(job=_job_json(job))


# ———————————————————————————— Backups ————————————————————————————
# A backup holds every account's password hash and the signing key, so only
# an admin, signed in, makes or takes one: never an API token.

def _admin_session(message: str = "Only an admin can make or download backups."):
    _session_only()
    if not g.api_user.is_admin:
        raise ApiError(403, message)


def _backup_json() -> dict:
    from . import backup
    from .models import Job
    job = Job.query.filter_by(kind="backup").order_by(Job.id.desc()).first()
    return {"backup": backup.latest(), "job": _job_json(job) if job else None,
            "available": backup.gpg_available(), "min_passphrase": backup.MIN_PASSPHRASE}


@bp.route("/backup")
def backup_get():
    """The backup ready to download, if any, and the newest backup job."""
    _admin_session()
    return jsonify(_backup_json())


@bp.route("/backup", methods=["POST"])
def backup_create():
    """Make a new backup of everything: {"passphrase": "..."}. Runs as a job;
    the passphrase is never stored."""
    from . import backup, jobs
    from .models import Job
    _admin_session()
    passphrase = str(body().get("passphrase") or "")
    if len(passphrase) < backup.MIN_PASSPHRASE:
        raise ApiError(400, f"Use a passphrase of at least {backup.MIN_PASSPHRASE} characters.")
    if not backup.gpg_available():
        raise ApiError(503, "gpg isn't installed here. Run Flatout from its Docker image.")
    if Job.query.filter(Job.kind == "backup", Job.status.in_(("queued", "running"))).first():
        raise ApiError(409, "A backup is already being made.")
    job = jobs.enqueue("backup", None, {}, g.actor, secret=passphrase)
    return jsonify(job=_job_json(job), **{k: v for k, v in _backup_json().items() if k != "job"}), 202


@bp.route("/backup/download")
def backup_download():
    from flask import send_file
    from . import backup
    _admin_session()
    info = backup.latest()
    if info is None:
        raise ApiError(404, "There is no backup to download. Make one first.")
    return send_file(backup.backups_dir() / info["name"], as_attachment=True, download_name=info["name"],
                     mimetype="application/pgp-encrypted", conditional=True, max_age=0)


@bp.route("/backup", methods=["DELETE"])
def backup_delete():
    from . import backup
    _admin_session()
    if not backup.delete():
        raise ApiError(404, "There is no backup to delete.")
    return jsonify(_backup_json())


# ———————————————————————————— The repository ————————————————————————————

REPO_SETTINGS = {
    "app_id": "The Flatpak app ID the site installs, such as org.example.App; empty uses the newest upload's",
    "beta_app_id": "The app ID beta builds use when the beta is a separate app, such as org.example.App.Beta; "
                   "empty means the site's app ID on the beta branch",
    "remote_name": "What `flatpak remote-add` calls this repository; empty uses the app's name in lower case",
    "public_url": "The site's public address, such as https://app.example.org",
    "runtime_repo": "Where installs fetch the runtime from (a .flatpakrepo address)",
    "prune_depth": "How many past builds of each channel to keep for rollback (1-100)",
    "packages_kept": "How many versions of each RPM, Debian package, Mac or Windows app or file to keep per "
                     "channel, for a downgrade (1-50)",
}


def _repo_json() -> dict:
    from . import packages, releases, repo, sparkle
    from .models import Release, get_setting
    doc = site.get("live")
    info = releases.public_info(doc, site.base_url())
    return {
        "app_id": info["app_id"], "beta_app_id": info["beta_app_id"], "remote_name": info["remote_name"],
        # Live releases of another app ID than the site's: neither the site
        # nor its install files show them until the two agree.
        "unmatched_app_ids": info["unmatched_app_ids"],
        # Of those, the ones only the beta channel has: the beta app ID fixes them.
        "unmatched_beta_app_ids": info["unmatched_beta_app_ids"],
        # Every app ID uploaded so far, for choosing one.
        "release_app_ids": sorted({r.app_id for r in Release.query if r.app_id}),
        "urls": {k: info[k] for k in ("repo_url", "flatpakref_url", "beta_flatpakref_url", "flatpakrepo_url")},
        "signing_key": repo.key_info(),
        "tools": repo.tools(),
        "stable": info["stable"], "beta": info["beta"],
        # The dnf and apt repositories and other downloads: their addresses,
        # the newest of each, and which formats this server can publish.
        "packages": {**info["packages"], "tools": packages.tools()},
        # Mac apps: the key Sparkle checks updates against, and the feeds.
        "sparkle": sparkle.info(site.base_url()),
        # Windows apps: the same key, WinSparkle's feeds, and the app's lines.
        "winsparkle": packages.windows.info(site.base_url()),
        # What is set; empty means the default described in REPO_SETTINGS.
        "settings": {
            "app_id": get_setting("app_id") or "",
            "beta_app_id": get_setting("beta_app_id") or "",
            "remote_name": get_setting("remote_name") or "",
            "public_url": get_setting("public_url") or "",
            "runtime_repo": get_setting("runtime_repo") or "https://dl.flathub.org/repo/flathub.flatpakrepo",
            "prune_depth": int(get_setting("prune_depth") or 10),
            "packages_kept": int(get_setting("packages_kept") or packages.KEPT),
        },
        "detected_url": site.base_url() if not get_setting("public_url") else None,
    }


@bp.route("/repo")
@needs("read")
def repo_get():
    return jsonify(_repo_json())


@bp.route("/repo/settings", methods=["PATCH"])
@needs("releases")
def repo_settings():
    """Any of app_id, beta_app_id, remote_name, public_url, runtime_repo, prune_depth, packages_kept.
    Everything is checked before anything is saved; an empty string returns
    a setting to its default."""
    import re
    from .models import set_setting
    from .releases import APP_ID_RE, REMOTE_RE
    data = body()
    unknown = set(data) - set(REPO_SETTINGS)
    if unknown:
        raise ApiError(400, f"Not a repository setting: {', '.join(sorted(unknown))}.")
    changes = {}
    if "app_id" in data:
        value = str(data["app_id"] or "").strip()
        if value and not APP_ID_RE.match(value):
            raise ApiError(400, "app_id must be an app ID like org.example.App.")
        changes["app_id"] = value
    if "beta_app_id" in data:
        value = str(data["beta_app_id"] or "").strip()
        if value and not APP_ID_RE.match(value):
            raise ApiError(400, "beta_app_id must be an app ID like org.example.App.Beta.")
        changes["beta_app_id"] = value
    if "remote_name" in data:
        value = str(data["remote_name"] or "").strip()
        if value and not REMOTE_RE.match(value):
            raise ApiError(400, "remote_name may use letters, digits, dots, dashes and underscores.")
        changes["remote_name"] = value
    if "public_url" in data:
        value = str(data["public_url"] or "").strip().rstrip("/")
        if value and not re.match(r"^https?://[^\s/]+(/[^\s]*)?$", value):
            raise ApiError(400, "public_url must start with https:// (or http://).")
        changes["public_url"] = value
    if "runtime_repo" in data:
        value = str(data["runtime_repo"] or "").strip()
        if value and not value.startswith(("https://", "http://")):
            raise ApiError(400, "runtime_repo must be an http(s) address.")
        changes["runtime_repo"] = value
    if "prune_depth" in data:
        try:
            depth = int(data["prune_depth"])
        except (TypeError, ValueError):
            raise ApiError(400, "prune_depth must be a number.")
        if not 1 <= depth <= 100:
            raise ApiError(400, "prune_depth must be between 1 and 100.")
        changes["prune_depth"] = str(depth)
    if "packages_kept" in data:
        try:
            kept = int(data["packages_kept"])
        except (TypeError, ValueError):
            raise ApiError(400, "packages_kept must be a number.")
        if not 1 <= kept <= 50:
            raise ApiError(400, "packages_kept must be between 1 and 50.")
        changes["packages_kept"] = str(kept)
    for key, value in changes.items():
        set_setting(key, value)
    return jsonify(_repo_json())


@bp.route("/repo/key", methods=["POST"])
@needs("releases")
def repo_key():
    """{"action": "generate", "name": "…", "email": "…"} or
    {"action": "import", "armored": "-----BEGIN PGP PRIVATE KEY BLOCK-----…"}.
    Replacing a key that has signed releases needs "replace": true, and every
    install will have to add the repository again."""
    from . import jobs, repo
    # A key decides what every install trusts: only an admin touches it, by
    # session or by a token the admin minted. The MCP server's
    # create_signing_key works through an admin's token.
    if not g.api_user.is_admin:
        raise ApiError(403, "Only an admin can create or replace the signing key.")
    data = body()
    if not repo.tools()["gpg"]:
        raise ApiError(503, "gpg isn't installed here. Run Flatout from its Docker image.")
    if repo.key_fingerprint() and not data.get("replace"):
        raise ApiError(409, "The repository already has a signing key. Installs trust that key; replacing it "
                            "means every install has to add the repository again. Send \"replace\": true to do it anyway.")
    action = data.get("action")
    if action == "generate":
        name = str(data.get("name") or site.get("live")["app"]["name"] or "Flatout").strip()[:120]
        job = jobs.enqueue("keygen", None, {"name": f"{name} repository", "email": str(data.get("email") or "")[:200]}, g.actor)
        return jsonify(job=_job_json(job)), 202
    if action == "import":
        from . import packages
        try:
            fpr = repo.import_key(str(data.get("armored") or ""))
        except repo.RepoError as err:
            raise ApiError(400, str(err))
        if repo.refs() or packages.any_published():
            # Packages already signed carry the old key: sign them again.
            jobs.enqueue("summary", None, {"resign": True}, g.actor)
        return jsonify(signing_key=repo.key_info(), fingerprint=fpr)
    raise ApiError(400, 'action is "generate" or "import".')


@bp.route("/repo/key/public")
@needs("read")
def repo_key_public():
    from . import repo
    armored = repo.public_key_armored() if repo.key_fingerprint() else ""
    if not armored:
        raise ApiError(404, "There is no signing key yet.")
    return jsonify(fingerprint=repo.key_fingerprint(), armored=armored)


@bp.route("/repo/key/secret")
def repo_key_secret():
    """The secret key, for the owner's backup. An admin, signed in: never a
    token, and never a plain account, since the key is what every install
    trusts."""
    from . import repo
    _admin_session("Only an admin can take the signing key.")
    try:
        return jsonify(fingerprint=repo.key_fingerprint(), armored=repo.secret_key_armored())
    except repo.RepoError as err:
        raise ApiError(404, str(err))


@bp.route("/sparkle/key", methods=["POST"])
@needs("releases")
def sparkle_key():
    """{"action": "generate"} or {"action": "import", "key": "…"}, the key
    as Sparkle's generate_keys -x exports it. Mac apps, and Windows apps
    with WinSparkle, check every update against the public half, so
    replacing a key needs "replace": true; the builds already published are
    signed again with the new one."""
    from . import jobs, sparkle
    from .models import Package
    from .repo import RepoError
    if not g.api_user.is_admin:
        raise ApiError(403, "Only an admin can create or replace the Sparkle key.")
    data = body()
    if sparkle.has_key() and not data.get("replace"):
        raise ApiError(409, "There is a Sparkle key already. Mac apps trust that key and refuse updates signed with "
                            "another, so only replace it with the one the app has. Send \"replace\": true to do it "
                            "anyway.")
    action = data.get("action")
    if action == "generate":
        sparkle.generate()
    elif action == "import":
        try:
            sparkle.import_key(str(data.get("key") or ""))
        except RepoError as err:
            raise ApiError(400, str(err))
    else:
        raise ApiError(400, 'action is "generate" or "import".')
    job = None
    if Package.query.filter(Package.format.in_(sparkle.SIGNED), Package.status.in_(("live", "superseded"))).first():
        db.session.commit()
        job = jobs.enqueue("sparkle-sign", None, {}, g.actor)
    return jsonify(sparkle=sparkle.info(site.base_url()), job=_job_json(job) if job else None)


@bp.route("/sparkle/key/secret")
def sparkle_key_secret():
    """The Sparkle private key as generate_keys -x writes it, for the owner's
    backup or to sign by hand. An admin, signed in: never a token."""
    from . import sparkle
    from .repo import RepoError
    _admin_session("Only an admin can take the Sparkle key.")
    try:
        return jsonify(public_key=sparkle.public_key(), key=sparkle.secret_key())
    except RepoError as err:
        raise ApiError(404, str(err))


@bp.route("/repo/rebuild", methods=["POST"])
@needs("releases")
def repo_rebuild():
    """Re-sign the summary and regenerate deltas, after changing the address
    or the app's name, say. The dnf and apt indexes are rewritten too."""
    from . import jobs
    _ready_for_releases()
    job = jobs.enqueue("summary", None, {}, g.actor)
    return jsonify(job=_job_json(job)), 202


# ———————————————————————————— Install numbers ————————————————————————————

@bp.route("/stats")
@needs("read")
def stats_get():
    from . import stats
    days = min(max(request.args.get("days", 30, type=int), 7), 365)
    return jsonify(stats.snapshot(days))


# ———————————————————————————— Flatout Hub ————————————————————————————

@bp.route("/public/app")
@public
def public_app():
    """This app's card, for a Flatout Hub or anything else that lists it.

    Public: no token, no session, any origin. Built from the live site and
    the repository, never the draft: the name, tagline, icon and other
    images, the theme's colors and fonts, links, the source repository, the
    newest version of each channel and the six most recent, the formats with
    a live build, the first feature cards and the published pages, every
    address absolute. While the site is unpublished or off, only the name,
    icon, address and status."""
    from . import hub
    resp = jsonify(hub.card())
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Cache-Control"] = "public, max-age=300"
    return resp


@bp.route("/hub")
@needs("read")
def hub_get():
    """The Flatout Hub this site reports to, and the projects last read from it.

    hub_url is empty when there is none. projects_fetched_at is when the
    projects were last read; error says why the last try failed, if it did."""
    from . import hub
    return jsonify(hub.state())


@bp.route("/hub", methods=["PATCH"])
@needs("site")
def hub_set():
    """{"hub_url": "https://hub.example.org"} sets the Hub, "" removes it.

    With a Hub, publishing the site or a build tells it to read this app's
    card again, and the footer can list the Hub's projects. Saving reads the
    projects again at once. An admin only: Flatout sends requests to the
    address."""
    from . import hub
    if not g.api_user.is_admin:
        raise ApiError(403, "Only an admin can set the Flatout Hub.")
    data = body()
    unknown = set(data) - {"hub_url"}
    if unknown:
        raise ApiError(400, f"Not a field here: {', '.join(sorted(unknown))}.")
    if "hub_url" in data:
        value = str(data["hub_url"] or "").strip().rstrip("/")
        if value and not hub.URL_RE.match(value):
            raise ApiError(400, "hub_url must be an http(s) address, such as https://hub.example.org.")
        if len(value) > 500:
            raise ApiError(400, "hub_url can be 500 characters at most.")
        hub.set_hub_url(value)
    return jsonify(hub.state())


# ———————————————————————————— Updates ————————————————————————————

@bp.route("/updates")
@needs("read")
def updates_check():
    """Whether GitHub has a release of Flatout newer than this one.

    {"version": this one, "newer": the newer version or null}. Asks GitHub
    each time, so only on request. An admin only: it makes a request to
    GitHub. 404 when SOURCE_URL isn't a GitHub repository."""
    from . import updates
    if not g.api_user.is_admin:
        raise ApiError(403, "Only an admin can check for updates.")
    name = updates.repo()
    if not name:
        raise ApiError(404, "This install's source isn't on GitHub, so there is nowhere to check.")
    try:
        newer = updates.check(name)
    except updates.Unavailable:
        raise ApiError(502, "Couldn't get the list of releases from GitHub. Try again later.") from None
    return jsonify(version=__version__, newer=newer)


# ———————————————————————————— The description ————————————————————————————

@bp.route("/openapi.json")
def openapi():
    """This API's OpenAPI 3.1 description. Public: it holds no data, and an
    agent needs it before it has a token to use."""
    from . import openapi as spec
    return jsonify(spec.spec())
