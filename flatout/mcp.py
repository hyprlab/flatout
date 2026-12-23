"""An MCP server, so AI agents can run the site and the repository.

It speaks the Model Context Protocol's Streamable HTTP transport at /mcp:
each POST carries one JSON-RPC message and gets one JSON answer (the
transport allows a plain JSON response instead of an event stream, and none
of these tools needs to stream). It is stateless, so it needs no session id.

Every tool is a thin wrapper over one REST endpoint (api.py), called inside
this process with the caller's own token. Scopes, validation and error
messages are therefore exactly the API's, and anything an agent can do, a
script can do too.
"""
from __future__ import annotations

import json
import re

from flask import Blueprint, Response, current_app, jsonify, request

from . import __version__, site
from .api import resolve_token, token_from_header
from .sanitize import strip_tags

bp = Blueprint("mcp", __name__)

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """Flatout runs a Flatpak app's homepage and its Flatpak repository, and beside it
a dnf repository for RPMs, an apt repository for Debian packages, snaps, AppImages, Mac apps
with a Sparkle appcast, Windows apps with a WinSparkle appcast, and other downloads.

The site is one JSON document with a draft and a live copy. Every change goes to
the draft; nothing is public until publish_site. Separately, set_site_status says
who sees the site at all: published, maintenance, unpublished (a new install
starts unpublished), or off, for an install that only wants the repository.
Before editing, call
get_site_schema to learn the fields and section types, then get_site or
list_sections. Prefer update_section and update_site (JSON merge patches) over
replace_site. Text may use placeholders such as {app_name} and {version}.
Images must be uploaded first (upload_media), then referenced by the /media/...
address it returns. preview_site shows the draft's text before publishing.

Releases: upload_release_from_url imports a .flatpak bundle into a channel
(stable or beta) as a background job; poll get_release or get_job until its
status is live or failed. promote_release copies the live beta to stable.
rollback_release makes an earlier build live again; withdraw_release takes one out
for good. list_versions shows each version with all its formats together, and
withdraw_version takes a version off a channel in every format at once.

Packages: upload_package_from_url publishes an .rpm in the dnf repository or a .deb in
the apt repository, signed, or any other file as a download, on a channel; poll
get_package. The newest version is what dnf and apt install. withdraw_package takes
one out (installed copies stay on it); promote_packages copies beta to stable.

Mac apps: upload_package_from_url with a .dmg, a .pkg, or a .zip or tarball holding
an .app. Flatout reads the build number (CFBundleVersion) from the app, signs the file
for Sparkle and lists it in the appcast; give "build" when it can't be read. The app
needs SUFeedURL and SUPublicEDKey in its Info.plist: get_repository's "sparkle" has both.

Windows apps: upload_package_from_url with an .exe or an .msi. Flatout reads the version
and processor from the file (give "version" and "arch" when it can't, or when the
installer is 32-bit and the app isn't), signs it with the same key for WinSparkle and
lists it in the WinSparkle appcast. get_repository's "winsparkle" has the resource file
lines (FeedURL, EdDSAPub) the app needs."""


# ———————————————————————————— Tools ————————————————————————————

def _obj(props: dict, required: list | None = None) -> dict:
    out = {"type": "object", "properties": props, "additionalProperties": False}
    if required:
        out["required"] = required
    return out


S = {"type": "string"}
I = {"type": "integer"}
CHANNEL = {"type": "string", "enum": ["stable", "beta"]}

# name: (description, input schema, method, path template, how to build the body, read-only?, destructive?)
TOOLS = {
    "get_site": ("Read the site document: the draft (default) or the live version.",
                 _obj({"version": {"type": "string", "enum": ["draft", "live"]}}),
                 "GET", "/site?version={version}", None, True, False),
    "get_site_schema": ("The site document's fields and section types, with labels, limits and defaults. Read this before editing.",
                        _obj({}), "GET", "/site/schema", None, True, False),
    "update_site": ("Change the draft with a JSON merge patch (RFC 7396): objects merge, null removes a key, lists are replaced whole. "
                    "For one section, update_section is simpler.",
                    _obj({"patch": {"type": "object", "description": "For example {\"app\": {\"name\": \"Gnomish\"}}"}}, ["patch"]),
                    "PATCH", "/site", "patch", False, False),
    "replace_site": ("Replace the whole draft document. Fields left out take their defaults.",
                     _obj({"document": {"type": "object"}}, ["document"]), "PUT", "/site", "document", False, True),
    "list_sections": ("The draft homepage's sections, in order, with their ids and types.",
                      _obj({}), "GET", "/site/sections", None, True, False),
    "get_section": ("One section of the draft, every field.", _obj({"id": S}, ["id"]),
                    "GET", "/site/sections/{id}", None, True, False),
    "update_section": ("Change fields of one section in the draft (a merge patch). \"enabled\": false hides it.",
                       _obj({"id": S, "values": {"type": "object"}}, ["id", "values"]),
                       "PATCH", "/site/sections/{id}", "values", False, False),
    "add_section": ("Add a section to the draft. type is one of the section types in get_site_schema.",
                    _obj({"type": S, "after": {"type": "string", "description": "The id of the section to insert after"},
                          "position": {"type": "integer", "description": "0 puts it first"},
                          "id": S, "values": {"type": "object"}}, ["type"]),
                    "POST", "/site/sections", "*", False, False),
    "delete_section": ("Remove a section from the draft.", _obj({"id": S}, ["id"]),
                       "DELETE", "/site/sections/{id}", None, False, True),
    "reorder_sections": ("Set the order of the draft's sections. ids must list every section once.",
                         _obj({"ids": {"type": "array", "items": S}}, ["ids"]), "POST", "/site/sections/order", "*", False, False),
    "preview_site": ("The draft homepage as visitors would read it, as plain text.",
                     _obj({}), "GET", "/site/preview", None, True, False),
    "get_site_status": ("Who sees the site (published, maintenance, unpublished or off) and the text of the "
                        "maintenance, coming-soon and off pages.", _obj({}), "GET", "/site/status", None, True, False),
    "set_site_status": ("Put the site in maintenance, unpublish it, turn it off (no website, only the repository), "
                        "or publish it again, and change the text visitors see meanwhile. The repository keeps "
                        "serving updates whatever the status.",
                        _obj({"status": {"type": "string", "enum": list(site.STATUSES)},
                              "pages": {"type": "object", "description": "{\"maintenance\": {\"title\", \"message\", "
                                        "\"until\" (ISO 8601), \"updates_note\"}, \"unpublished\": {\"title\", \"message\"}, "
                                        "\"off\": {\"title\", \"message\", \"redirect\" (https address or empty), "
                                        "\"install_note\"}}"}}),
                        "PATCH", "/site/status", "*", False, False),
    "check_for_updates": ("Ask GitHub whether a newer Flatout release exists than the one running. An admin only.",
                          _obj({}), "GET", "/updates", None, True, False),
    "get_hub": ("The Flatout Hub this site reports to, and the projects last read from it for the footer.",
                _obj({}), "GET", "/hub", None, True, False),
    "set_hub": ("Set the Flatout Hub's address (https://…), or \"\" to remove it. With one, publishing tells the "
                "Hub to read this app again, and the footer's projects can come from it "
                "(footer.projects.source = \"hub\").",
                _obj({"hub_url": S}, ["hub_url"]), "PATCH", "/hub", "*", False, False),
    "publish_site": ("Make the draft live.", _obj({"note": {"type": "string", "description": "What changed, for the history"}}),
                     "POST", "/site/publish", "*", False, False),
    "discard_draft": ("Throw away the draft's changes and go back to the live version.", _obj({}),
                      "POST", "/site/discard", "*", False, True),
    "list_revisions": ("Published versions of the site, newest first.", _obj({}), "GET", "/site/revisions", None, True, False),
    "restore_revision": ("Put a published version back in the draft (publish it afterwards).", _obj({"id": I}, ["id"]),
                         "POST", "/site/revisions/{id}/restore", "*", False, False),
    "list_media": ("Uploaded images and fonts, with the /media/... address to use in the site.",
                   _obj({"kind": {"type": "string", "enum": ["image", "font"]}}), "GET", "/media?kind={kind}", None, True, False),
    "upload_media": ("Upload an image or a font, base64-encoded. Returns its /media/... address.",
                     _obj({"filename": S, "data_base64": S, "alt": S}, ["filename", "data_base64"]),
                     "POST", "/media", "*", False, False),
    "update_media": ("Change an upload's description (alt text) or name.", _obj({"id": I, "alt": S, "name": S}, ["id"]),
                     "PATCH", "/media/{id}", "*", False, False),
    "delete_media": ("Delete an upload the site no longer uses.", _obj({"id": I}, ["id"]),
                     "DELETE", "/media/{id}", None, False, True),
    "list_releases": ("Releases, newest first.", _obj({"channel": CHANNEL, "limit": I}),
                      "GET", "/releases?channel={channel}&limit={limit}", None, True, False),
    "get_release": ("One release, with the log of the job that published it.", _obj({"id": I}, ["id"]),
                    "GET", "/releases/{id}", None, True, False),
    "upload_release_from_url": ("Have Flatout download a .flatpak bundle and publish it on a channel. Answers at once; "
                                "the import runs as a job (see get_release).",
                                _obj({"url": S, "channel": CHANNEL, "version": S, "notes": {"type": "string", "description": "Markdown"}}, ["url"]),
                                "POST", "/releases", "*", False, False),
    "update_release": ("Change a release's notes or the version label shown on the site.",
                       _obj({"id": I, "notes": S, "version": S}, ["id"]), "PATCH", "/releases/{id}", "*", False, False),
    "promote_release": ("Copy the live builds of one channel to another, usually beta to stable.",
                        _obj({"from": CHANNEL, "to": CHANNEL, "arch": S, "notes": S}), "POST", "/releases/promote", "*", False, False),
    "rollback_release": ("Make an earlier build of a channel live again (as a new commit).", _obj({"id": I}, ["id"]),
                         "POST", "/releases/{id}/rollback", "*", False, True),
    "withdraw_release": ("Take a Flatpak build out and delete its download. A live build gives its place to the "
                         "build before it, which installed copies go back to when they next update; with nothing "
                         "before it, the channel loses that architecture. It can't be brought back.",
                         _obj({"id": I}, ["id"]), "POST", "/releases/{id}/withdraw", "*", False, True),
    "list_versions": ("Releases by version, newest first: each version on each channel with every Flatpak build, "
                      "package and file of it.", _obj({"channel": CHANNEL, "limit": I}),
                      "GET", "/versions?channel={channel}&limit={limit}", None, True, False),
    "withdraw_version": ("Withdraw a version from a channel in every format at once: each Flatpak build as "
                         "withdraw_release does, each package and file as withdraw_package does.",
                         _obj({"channel": CHANNEL, "version": S}, ["channel", "version"]),
                         "POST", "/versions/withdraw", "*", False, True),
    "end_channel": ("Retire a channel: installed copies are told no more updates will come.",
                    _obj({"channel": CHANNEL, "message": S}, ["channel"]), "POST", "/channels/{channel}/end", "*", False, True),
    "list_packages": ("RPM and Debian packages, snaps, AppImages, Mac and Windows apps and other files, newest first.",
                      _obj({"format": {"type": "string", "enum": ["rpm", "deb", "snap", "appimage", "macos", "windows", "file"]}, "channel": CHANNEL, "limit": I}),
                      "GET", "/packages?format={format}&channel={channel}&limit={limit}", None, True, False),
    "get_package": ("One package or file, with the log of its newest job.", _obj({"id": I}, ["id"]),
                    "GET", "/packages/{id}", None, True, False),
    "upload_package_from_url": ("Have Flatout download an .rpm, a .deb, a .snap, an AppImage, a Mac or Windows app or another "
                                "file and publish it on a channel: an RPM in the dnf repository and a Debian package "
                                "in the apt repository, signed; a snap in the feed an installed one checks; an AppImage set to update from this site, under its "
                                "file name without the version; a Mac app (.dmg, .pkg, or a .zip or tarball with an .app) "
                                "signed for Sparkle and listed in the appcast; a Windows app (.exe or .msi) signed for "
                                "WinSparkle and listed in its appcast; anything else as a download, under "
                                "\"name\" if given. Answers at once; the job runs in the background (see get_package).",
                                _obj({"url": S, "channel": CHANNEL, "name": S, "version": S, "arch": S,
                                      "build": {"type": "string", "description": "A Mac app's CFBundleVersion, when it "
                                                                                 "can't be read from the file"},
                                      "minimum_system_version": {"type": "string", "description": "A Mac app's lowest "
                                                                                                  "macOS, such as 12.0"},
                                      "notes": {"type": "string", "description": "Markdown"}}, ["url"]),
                                "POST", "/packages", "*", False, False),
    "update_package": ("Change a package's notes or the version label shown on the site.",
                       _obj({"id": I, "notes": S, "version": S}, ["id"]), "PATCH", "/packages/{id}", "*", False, False),
    "withdraw_package": ("Take a package out of its repository, or a file off the site, and delete it. Installed "
                         "packages keep it; new installs get the version before. Installed AppImages go back to "
                         "the version before when they next check for updates; Mac and Windows apps keep it, "
                         "since Sparkle and WinSparkle never go back.",
                         _obj({"id": I}, ["id"]), "POST", "/packages/{id}/withdraw", "*", False, True),
    "promote_packages": ("Copy the newest packages and files of one channel to another, usually beta to stable.",
                         _obj({"from": CHANNEL, "to": CHANNEL, "format": {"type": "string", "enum": ["rpm", "deb", "snap", "appimage", "macos", "windows", "file"]},
                               "notes": S}), "POST", "/packages/promote", "*", False, False),
    "get_job": ("A repository job's status and log.", _obj({"id": I}, ["id"]), "GET", "/jobs/{id}", None, True, False),
    "get_repository": ("The repository: the app ID, install addresses, signing key and settings, the Sparkle key "
                       "and appcasts for Mac and Windows apps, and live releases for another app ID than the site's "
                       "(unmatched_app_ids).",
                       _obj({}), "GET", "/repo", None, True, False),
    "update_repository_settings": ("Set the Flatpak app ID the site installs, the beta's app ID when the beta is a "
                                   "separate app, the remote name, the public address, "
                                   "the runtime repository, how many builds to keep, or how many versions of each "
                                   "package. An empty string restores a default.",
                                   _obj({"app_id": S, "beta_app_id": S, "remote_name": S, "public_url": S, "runtime_repo": S,
                                         "prune_depth": I, "packages_kept": I}),
                                   "PATCH", "/repo/settings", "*", False, False),
    "create_signing_key": ("Create the repository's signing key, if it has none yet.", _obj({"name": S, "email": S}),
                           "POST", "/repo/key", "generate", False, False),
    "create_sparkle_key": ("Create the Sparkle key Mac and Windows apps check updates against, if there is none "
                           "yet. Flatout also makes one with the first Mac or Windows upload.", _obj({}),
                           "POST", "/sparkle/key", "generate", False, False),
    "get_install_stats": ("Installs checking for updates per day, installs per format, and downloads per release and package.", _obj({"days": I}),
                          "GET", "/stats?days={days}", None, True, False),
}


def tool_list() -> list[dict]:
    out = []
    for name, (desc, schema, method, _path, _body, read_only, destructive) in TOOLS.items():
        out.append({
            "name": name, "description": desc, "inputSchema": schema,
            "annotations": {"readOnlyHint": read_only, "destructiveHint": destructive, "openWorldHint": False},
        })
    return out


def _path(template: str, args: dict) -> str:
    path, _, query = template.partition("?")

    def fill(m):
        value = args.get(m.group(1))
        if value is None:
            raise ValueError(f'"{m.group(1)}" is required.')
        return str(value)

    path = re.sub(r"\{(\w+)\}", fill, path)
    if query:
        pairs = []
        for part in query.split("&"):
            key, _, ref = part.partition("=")
            value = args.get(ref.strip("{}"))
            if value is not None and value != "":
                pairs.append(f"{key}={value}")
        if pairs:
            path += "?" + "&".join(pairs)
    return "/api/v1" + path


def call_tool(name: str, args: dict, auth: str) -> tuple[str, bool]:
    if name not in TOOLS:
        raise KeyError(name)
    _desc, _schema, method, template, body_spec, _ro, _d = TOOLS[name]
    try:
        path = _path(template, args)
    except ValueError as err:
        return str(err), True
    if body_spec == "*":
        body = {k: v for k, v in args.items() if f"{{{k}}}" not in template}
    elif body_spec == "generate":
        body = {"action": "generate", **args}
    elif body_spec:
        body = args.get(body_spec)
    else:
        body = None
    client = current_app.test_client()
    kwargs = {"headers": {"Authorization": auth, "Accept": "application/json"}}
    if body is not None:
        kwargs["json"] = body
    resp = client.open(path, method=method, **kwargs)
    if name == "preview_site" and resp.status_code == 200:
        text = strip_tags(resp.get_data(as_text=True))
        return re.sub(r"\n{3,}", "\n\n", text).strip()[:30000], False
    try:
        data = resp.get_json()
    except Exception:
        data = None
    if name == "get_site_schema" and isinstance(data, dict):
        data["icons"] = sorted(data.get("icons", {}))   # names are enough; the SVG is noise here
    text = json.dumps(data if data is not None else {"status": resp.status_code}, indent=1, ensure_ascii=False)
    return text, resp.status_code >= 400


# ———————————————————————————— The transport ————————————————————————————

def _rpc_error(msg_id, code: int, message: str, status: int = 200):
    return jsonify(jsonrpc="2.0", id=msg_id, error={"code": code, "message": message}), status


def _unauthorized(message: str):
    resp = jsonify(jsonrpc="2.0", id=None, error={"code": -32001, "message": message})
    resp.status_code = 401
    resp.headers["WWW-Authenticate"] = 'Bearer realm="Flatout", error="invalid_token"'
    return resp


@bp.route("/mcp", methods=["POST"])
def endpoint():
    # Browsers send Origin; a page on another site must not reach this
    # endpoint through a visitor's browser (DNS rebinding).
    origin = request.headers.get("Origin")
    if origin and re.sub(r"^https?://", "", origin).rstrip("/") != request.host:
        return Response("Origin not allowed.", status=403)
    token = token_from_header()
    if token is None:
        return _unauthorized("Send an API token: Authorization: Bearer <token>. Tokens are made in Flatout's admin under API and agents.")
    if resolve_token(token) is None:
        return _unauthorized("This API token is unknown, revoked or expired.")
    msg = request.get_json(silent=True)
    if isinstance(msg, list):
        return _rpc_error(None, -32600, "Batches aren't supported; send one message per request.", 400)
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
        return _rpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Not a JSON-RPC 2.0 message.", 400)
    method, msg_id, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if msg_id is None:
        # A notification (initialized, cancelled): acknowledged, no answer.
        return Response(status=202)

    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        result = {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "flatout", "title": "Flatout", "version": __version__},
            "instructions": INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_list()}
    elif method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _rpc_error(msg_id, -32602, "arguments must be an object.")
        try:
            text, is_error = call_tool(name, args, request.headers["Authorization"])
        except KeyError:
            return _rpc_error(msg_id, -32602, f"There is no tool called {name}.")
        result = {"content": [{"type": "text", "text": text}], "isError": is_error}
    else:
        return _rpc_error(msg_id, -32601, f"{method} isn't supported.")
    return jsonify(jsonrpc="2.0", id=msg_id, result=result)


@bp.route("/mcp", methods=["GET", "DELETE"])
def no_stream():
    """No server-initiated stream and no sessions to end."""
    return Response("This MCP server answers POST requests only.", status=405, headers={"Allow": "POST"})
