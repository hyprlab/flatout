"""The site document: storage, publishing, and what templates need to render it.

There are two copies of the document (models.SiteDocument). The editor and the
API change the draft; visitors see the live one; publishing copies the draft
over it and records a revision. A preview renders the draft with the same
templates, so what the owner checks is what visitors get.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime, timezone

import markdown as md_lib
from flask import request, url_for
from markupsafe import Markup, escape

from . import site_schema
from .icons import icon_svg
from .models import Media, SiteDocument, SiteRevision, db, get_setting, utcnow
from .sanitize import sanitize_html, url_is_safe

REVISIONS_KEPT = 100
# What packages.public_info lists by channel, beside the Flatpak builds.
PACKAGE_FORMATS = ("rpm", "deb", "snap", "appimage", "macos", "windows", "files")


# ———————————————————————————— Storage ————————————————————————————

def _row(name: str) -> SiteDocument:
    row = db.session.get(SiteDocument, name)
    if row is None:
        # A new install starts with the placeholder site, live and draft alike.
        data = json.dumps(site_schema.default_document())
        for n in ("draft", "live"):
            if db.session.get(SiteDocument, n) is None:
                db.session.add(SiteDocument(name=n, data=data, updated_by="Flatout"))
        db.session.commit()
        row = db.session.get(SiteDocument, name)
    return row


def get(name: str = "live") -> dict:
    return json.loads(_row(name).data)


def meta(name: str = "draft") -> dict:
    row = _row(name)
    return {"updated_at": row.updated_at.isoformat() + "Z", "updated_by": row.updated_by}


def media_exists(url: str, kind: str) -> bool:
    """For validation: does an uploaded file with this address exist, of a
    kind that fits the field?"""
    filename = url.removeprefix("/media/")
    item = Media.query.filter_by(filename=filename).first()
    if item is None:
        return False
    return item.kind == "font" if kind == "font" else item.kind == "image"


def clean(doc) -> dict:
    """Validate a whole document; raises site_schema.Invalid."""
    return site_schema.validate(doc, media_ok=media_exists)


def save_draft(doc, who: str) -> dict:
    cleaned = clean(doc)
    row = _row("draft")
    row.data = json.dumps(cleaned)
    row.updated_by = who
    row.updated_at = utcnow()
    db.session.commit()
    return cleaned


def merge_patch(target, patch):
    """RFC 7396 JSON Merge Patch: objects merge, ``null`` deletes, anything
    else (lists included) replaces."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    out = copy.deepcopy(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge_patch(out.get(key), value)
    return out


def has_changes() -> bool:
    return get("draft") != get("live")


def publish(who: str, note: str = "") -> dict:
    """Make the draft live. It is validated again first: an image it uses may
    have been deleted since it was saved."""
    doc = clean(get("draft"))
    data = json.dumps(doc)
    live = _row("live")
    live.data = data
    live.updated_by = who
    live.updated_at = utcnow()
    db.session.add(SiteRevision(data=data, published_by=who, note=(note or "")[:200]))
    db.session.flush()
    stale = (SiteRevision.query.order_by(SiteRevision.id.desc())
             .offset(REVISIONS_KEPT).all())
    for old in stale:
        db.session.delete(old)
    db.session.commit()
    return doc


def discard_draft(who: str) -> dict:
    row = _row("draft")
    row.data = _row("live").data
    row.updated_by = who
    row.updated_at = utcnow()
    db.session.commit()
    return json.loads(row.data)


def restore_revision(revision_id: int, who: str) -> dict | None:
    rev = db.session.get(SiteRevision, revision_id)
    if rev is None:
        return None
    doc = json.loads(rev.data)
    # A revision from before the app ID became a repository setting carries
    # it; the setting stays as it is now.
    site_schema.take_moved(doc)
    # And one from before the install dialog's formats shared their fields.
    site_schema.upgrade_install(doc)
    # And one from before the chosen install option had a color: the one it showed.
    site_schema.add_chosen_color(doc)
    # And one from before hover had a color: its panels color, as it showed.
    site_schema.add_hover_color(doc)
    # And one from before the card hover border had a color: the one it showed.
    site_schema.add_card_hover_color(doc)
    # And one from before buttons and the hero's pill had settings.
    site_schema.add_button_controls(doc)
    # And one from before the badge icon had colors: the accent's.
    site_schema.add_badge_colors(doc)
    # And one from before the hero's pill had text and border colors: the hero's.
    site_schema.add_pill_colors(doc)
    # Validated on the way in: the revision may name files deleted since.
    return save_draft(doc, who)


def revisions(limit: int = 50) -> list[dict]:
    rows = SiteRevision.query.order_by(SiteRevision.id.desc()).limit(limit).all()
    return [{"id": r.id, "published_at": r.published_at.isoformat() + "Z",
             "published_by": r.published_by, "note": r.note} for r in rows]


def media_in_use() -> set[str]:
    """Every /media/ address the draft, the live site or a kept revision uses,
    so the media library can refuse to delete one that is still needed."""
    used: set[str] = set()
    blobs = [_row("draft").data, _row("live").data]
    blobs += [r.data for r in SiteRevision.query.order_by(SiteRevision.id.desc()).limit(5)]
    for blob in blobs:
        used.update(re.findall(r'"(/media/[^"]+)"', blob))
    return used


# ———————————————————————————— Addresses ————————————————————————————

def base_url() -> str:
    """The site's public address, without a trailing slash. The admin can pin
    it (Repository settings); otherwise it is the address this request came
    in on, which is right whenever the proxy passes the Host header through."""
    pinned = (get_setting("public_url") or "").strip().rstrip("/")
    if pinned:
        return pinned
    try:
        return request.url_root.rstrip("/")
    except RuntimeError:
        return "http://localhost:8000"


# ———————————————————————————— Rendering ————————————————————————————

class Renderer:
    """Everything a site template needs, for one request and one document.

    Templates call ``s.fill(text)`` for plain text and ``s.md(text)`` for
    Markdown; both fill in the placeholders first.
    """

    def __init__(self, doc: dict, preview: bool = False):
        from . import releases

        self.doc = doc
        self.preview = preview
        self.visitor_status = None   # set by public._renderer for signed-in people
        self.visitor_redirect = ""
        self.base = base_url()
        self.repo = releases.public_info(doc, self.base)
        app = doc["app"]
        pk = self.repo["packages"]
        newest_package = pk["rpm"]["stable"] or pk["deb"]["stable"] or pk["snap"]["stable"] or (pk["macos"]["stable"] or pk["windows"]["stable"] or [{}])[0]
        newest_beta = pk["rpm"]["beta"] or pk["deb"]["beta"] or pk["snap"]["beta"] or (
            pk["appimage"]["beta"] or pk["macos"]["beta"] or pk["windows"]["beta"] or pk["files"]["beta"] or [{}])[0]
        self.values = {
            "app_name": app["name"],
            "app_tagline": app["tagline"],
            "app_id": self.repo["app_id"],
            # An app published only as packages still has a version to show.
            "version": (self.repo["stable"] or newest_package).get("version", ""),
            "beta_version": (self.repo["beta"] or newest_beta).get("version", ""),
            "site_url": self.base,
            "site_host": re.sub(r"^https?://", "", self.base),
            "repo_url": self.repo["repo_url"],
            "remote_name": self.repo["remote_name"],
            "flatpakref_url": self.repo["flatpakref_url"],
            "beta_flatpakref_url": self.repo["beta_flatpakref_url"],
            "flatpakrepo_url": self.repo["flatpakrepo_url"],
            "package_name": newest_package.get("name", ""),
            "rpm_repo_file_url": pk["rpm"]["repo_file_url"],
            "deb_sources_url": pk["deb"]["sources_url"],
            "source_url": app["source_url"],
            "issues_url": app["issues_url"],
            "year": str(datetime.now(timezone.utc).year),
            "flatpak_setup_url": doc.get("install", {}).get("flatpak_setup_url") or "https://flatpak.org/setup/",
        }
        # Two passes, so a tagline may itself use {app_name}.
        for key in ("app_tagline",):
            self.values[key] = self._fill(self.values[key])

    def _fill(self, text: str) -> str:
        if not text or "{" not in text:
            return text or ""
        return re.sub(r"\{([a-z_]+)\}", lambda m: self.values.get(m.group(1), m.group(0)), text)

    def fill(self, text: str) -> str:
        return self._fill(text)

    def consent_key(self) -> str:
        """A fingerprint of the cookie notice's message and policy link: an
        answer given to another message doesn't count for this one."""
        c = self.doc.get("cookies") or {}
        seen = "\n".join((c.get("message") or "", c.get("policy_url") or ""))
        return hashlib.sha256(seen.encode()).hexdigest()[:10]

    def md(self, text: str) -> Markup:
        if not text:
            return Markup("")
        html = md_lib.markdown(self._fill(text), extensions=["extra", "sane_lists"])
        return Markup(sanitize_html(html, site=True))

    def md_parts(self, text: str) -> list[Markup]:
        """The Markdown, cut before each top-level heading: each heading with
        what follows it, for blocks that fade in one by one."""
        html = str(self.md(text))
        parts = [p for p in re.split(r"(?=<h[23][ >])", html) if p.strip()]
        return [Markup(p) for p in parts]

    def emphasis(self, text: str) -> Markup:
        """A headline with its *emphasis* set apart, and nothing else of
        Markdown: the text is escaped, then *these words* become <em>."""
        safe = str(escape(self._fill(text or "")))
        return Markup(re.sub(r"\*([^*\n]+)\*", r"<em>\1</em>", safe))

    def md_inline(self, text: str) -> Markup:
        """Markdown for text set inside a paragraph (a lead, a caption): the
        paragraph wrapper comes off, and several paragraphs are kept apart
        by a blank line, so the result stays valid inside the <p>."""
        html = str(self.md(text)).strip()
        para = r"<p>((?:(?!</?p[\s>]).)*)</p>"
        paras = re.findall(para, html, flags=re.S)
        if paras and re.fullmatch(r"(?:" + para + r"\s*)+", html, flags=re.S):
            html = "<br><br>".join(p.strip() for p in paras)
        return Markup(html)

    def plain(self, text: str) -> str:
        """Markdown as plain text, for a meta tag or a search result."""
        return Markup(str(self.md(text))).striptags()

    def link(self, url: str) -> str:
        """A button or link target, with placeholders filled. #install is the
        install dialog's anchor. The scheme is checked *after* filling: a
        placeholder must not be able to smuggle in a javascript: address."""
        filled = self._fill(url or "").strip()
        return filled if url_is_safe(filled) else ""

    def icon(self, value: str, css_class: str = "") -> Markup:
        if value and value.startswith(("/media/", "https://", "http://")):
            return Markup(f'<img class="ico ico--img {escape(css_class)}" src="{escape(value)}" alt="">')
        return Markup(icon_svg(value, css_class))

    def install_settings(self, channel: str = "stable") -> str:
        """Which settings a channel's install dialog uses: "install_beta" for
        the beta's once it has settings of its own, otherwise "install"."""
        own = channel == "beta" and self.doc.get("install_beta", {}).get("own")
        return "install_beta" if own else "install"

    def install_conf(self, channel: str = "stable") -> dict:
        return self.doc.get(self.install_settings(channel), {})

    def install_texts(self, channel: str = "stable"):
        """install_text for one channel's dialog, as the template calls it."""
        return lambda key: self.install_text(key, channel)

    def install_text(self, key: str, channel: str = "stable"):
        """A channel's install dialog wording (or switch) for ``key``: the
        owner's, or the built-in one for a site saved before the field
        existed."""
        name = self.install_settings(channel)
        conf = self.doc.get(name, {})
        if key in conf:
            return conf[key]
        return site_schema.DOCUMENT.fields[name].fields[key].default

    def section_value(self, sec: dict, key: str):
        """A section's field: the owner's value, or the built-in one for a
        site saved before the field existed."""
        if key in sec:
            return sec[key]
        return site_schema.SECTION_TYPES[sec["type"]].fields[key].default_value()

    def releases_section(self) -> dict:
        """The first What's new section, shown or not: the release notes page
        starts on the channel it shows."""
        return next((x for x in self.doc["sections"] if x["type"] == "releases"),
                    {"type": "releases", "id": "whats-new", "channel": "stable"})

    def release_notes_url(self) -> str:
        """The address of the first published release notes page (under
        Pages), or "" when there is none."""
        page = next((p for p in self.doc["pages"] if p.get("kind") == "releases" and p["published"]), None)
        if page is None:
            return ""
        if self.preview:
            return url_for("admin.preview_page", slug=page["slug"])
        return url_for("public.page", slug=page["slug"])

    @staticmethod
    def arch_spans(html: Markup, arch: str, name: str) -> Markup:
        """{arch} and {arch_name} in the full download's text, as spans the
        dialog's script rewrites when the visitor picks another machine."""
        return Markup(str(html)
                      .replace("{arch_name}", f'<span class="dl-arch-name">{escape(name)}</span>')
                      .replace("{arch}", f'<span class="dl-arch">{escape(arch)}</span>'))

    def image_size(self, url: str) -> tuple[int, int] | None:
        """Width and height of an uploaded image, so a page can keep its room
        before it loads; None when it isn't known."""
        from .models import Media
        if not (url or "").startswith("/media/"):
            return None
        item = Media.query.filter_by(filename=url.removeprefix("/media/")).first()
        if not item or not item.width or not item.height:
            return None
        return item.width, item.height

    def image_ratio(self, url: str) -> float | None:
        """Width over height of an uploaded image, for layouts that size
        frames by their pictures; None when it isn't known."""
        size = self.image_size(url)
        return size[0] / size[1] if size else None

    def sections(self) -> list[dict]:
        """The sections to draw, in order. A beta section only appears while a
        beta exists, and not while the install guide offers that beta as the
        only build there is; switched to, not once the release has caught up
        with it either. The release list only once there is a release."""
        out = []
        guide_offers_beta = self.install_channel() == "beta" and any(
            x["enabled"] and x["type"] == "install" for x in self.doc["sections"])
        for section in self.doc["sections"]:
            if not section["enabled"]:
                continue
            if section["type"] == "beta" and (not self.has_builds("beta") or guide_offers_beta
                                              or (section.get("hide_after_release") and not self.beta_is_ahead())):
                continue
            if section["type"] == "releases" and not self.repo["history"]:
                continue
            out.append(section)
        return out

    def has_builds(self, channel: str) -> bool:
        """Whether a channel has anything to install: a Flatpak build or any
        package, so an app shipped only as an AppImage or a Windows
        installer has a beta too."""
        pk = self.repo["packages"]
        return bool(self.repo[channel]) or any(pk[f][channel] for f in PACKAGE_FORMATS)

    def beta_dialog(self) -> dict | None:
        """The beta section whose button opens the beta's install dialog, if
        it is on the page: with its chooser on, or always when there is no
        Flatpak beta, whose install file is all the button could download
        otherwise."""
        sec = next((x for x in self.sections() if x["type"] == "beta"), None)
        return sec if sec and (sec.get("chooser", True) or not self.repo["beta"]) else None

    def install_channel(self) -> str:
        """The dialog the Download and Install buttons and /#install open:
        the release's, or the beta's while there is only a beta, so they
        never open a dialog with nothing in it. Whether a beta section is on
        the page has no say: an app can start out as a beta and move on to
        its first release with nothing to change."""
        return "beta" if not self.has_builds("stable") and self.has_builds("beta") else "stable"

    def snap_connect(self, name: str, plugs: str | None) -> list[str]:
        """The install dialog's `snap connect` commands (snap.py)."""
        from .snap import connect_commands
        return connect_commands(name, plugs or "")

    def newest_version(self, channel: str) -> str:
        """The newest version a channel has in any format, or ""."""
        from .releases import release_key
        pk = self.repo["packages"]
        found = [(self.repo[channel] or {}).get("version", "")]
        found += [(pk[f][channel] or {}).get("version", "") for f in ("rpm", "deb", "snap")]
        found += [x.get("version", "") for f in ("appimage", "macos", "windows", "files") for x in pk[f][channel]]
        found = [v for v in found if v]
        return max(found, key=release_key) if found else ""

    def beta_is_ahead(self) -> bool:
        """Whether the beta is newer than the release: always while there is
        no release."""
        from .releases import release_key
        stable, beta = self.newest_version("stable"), self.newest_version("beta")
        return bool(beta) and (not stable or release_key(beta) > release_key(stable))

    def install_open(self) -> Markup:
        """The attribute those buttons carry (site.js)."""
        return Markup('data-install-open="beta"' if self.install_channel() == "beta" else "data-install-open")

    def pages(self, where: str) -> list[dict]:
        return [p for p in self.doc["pages"] if p["published"] and p.get(where)]

    def projects(self) -> list[dict]:
        """The footer's other projects that have a name and a safe link,
        with the link filled; or the Flatout Hub's, when the footer takes
        them from there (hub.py)."""
        if self.doc["footer"].get("projects", {}).get("source") == "hub":
            from . import hub
            return hub.projects(self.base)
        out = []
        for p in self.doc["footer"].get("projects", {}).get("items", []):
            href = self.link(p.get("url", ""))
            if p.get("name") and href:
                out.append({**p, "href": href})
        return out

    def homepage_button(self) -> dict | None:
        """The footer's link to the developer's homepage (footer.projects.home),
        with its link filled; None when it has no label or no safe link."""
        home = self.doc["footer"].get("projects", {}).get("home") or {}
        href = self.link(home.get("url", ""))
        return {**home, "href": href} if home.get("label") and href else None

    def docs_link(self, where: str) -> dict | None:
        from .docs import nav_link
        return nav_link(self, where)

    @property
    def icon_url(self) -> str:
        return self.doc["images"]["icon"] or "/static/site/placeholder-icon.svg"

    @property
    def favicon_url(self) -> str:
        return self.doc["images"]["favicon"] or self.icon_url

    def theme_css(self) -> Markup:
        return Markup(theme_css(self.doc["theme"]))


# ———————————————————————————— The theme as CSS ————————————————————————————

FONT_STACKS = {
    "cantarell": '"Cantarell", system-ui, -apple-system, "Segoe UI", sans-serif',
    "inter": '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif',
    "system": 'system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif',
    "serif": 'ui-serif, Georgia, "Noto Serif", "Times New Roman", serif',
    "mono": 'ui-monospace, "SFMono-Regular", "JetBrains Mono", "DejaVu Sans Mono", monospace',
}
FONT_FORMATS = {"woff2": "woff2", "woff": "woff", "ttf": "truetype", "otf": "opentype"}

COLOR_VARS = {
    "accent": "--accent", "accent_text": "--accent-ink", "button": "--button",
    "button_text": "--button-ink", "highlight": "--highlight", "highlight_text": "--highlight-ink",
    "hero": "--hero-bg", "hero_text": "--hero-ink", "band": "--band-bg", "band_text": "--band-ink",
    "background": "--bg", "background_alt": "--bg-tint", "hover": "--hover", "chosen": "--chosen", "section_alt": "--tint-strong",
    "surface": "--surface", "text": "--ink", "text_muted": "--ink-soft", "border": "--line", "card_hover": "--card-hover-line",
    "code": "--code-bg", "code_text": "--code-fg", "code_border": "--code-line",
    "code_comment": "--tok-comment", "code_string": "--tok-string", "code_number": "--tok-number",
    "code_property": "--tok-property", "code_keyword": "--tok-keyword",
    "secondary": "--secondary", "secondary_text": "--secondary-ink", "secondary_border": "--secondary-line",
    "badge": "--badge", "badge_text": "--badge-ink",
    "hero_pill": "--hero-pill", "hero_pill_text": "--hero-pill-ink", "hero_pill_border": "--hero-pill-line",
}
# A shadow setting, at rest and under the pointer.
SHADOW_VARS = {"none": ("none", "none"), "soft": ("var(--shadow-sm)", "var(--shadow-md)"),
               "strong": ("var(--shadow-md)", "var(--shadow-lg)")}


def _button_vars(mode: dict) -> str:
    """Secondary buttons, the hero's buttons and its pill: opacities as
    percentages for color-mix(), the shadows, and the hero's buttons either
    as their own settings or following the hero as they always did."""
    def pct(key: str, default: int) -> int:
        v = mode.get(key, default)
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100 else default

    def shadow(key: str) -> tuple[str, str]:
        if mode.get(key) != "custom":
            return SHADOW_VARS.get(mode.get(key), SHADOW_VARS["soft"])
        base = site_schema.LIGHT

        def one(state: str) -> str:
            k = f"{key}{state}_"
            n = {}
            for p, _, lo, hi in site_schema.SHADOW_PARTS:
                v = mode.get(k + p)
                n[p] = v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else base[k + p]
            ink = mode.get(k + "color")
            ink = ink if isinstance(ink, str) and site_schema.HEX_RE.match(ink) else base[k + "color"]
            return (f"{n['x']}px {n['y']}px {n['blur']}px {n['spread']}px "
                    f"color-mix(in srgb, {ink} {pct(k + 'opacity', base[k + 'opacity'])}%, transparent)")
        return one(""), one("_hover")

    rest, hover = shadow("secondary_shadow")
    out = [f"--secondary-alpha: {pct('secondary_opacity', 100)}%; --secondary-line-alpha: "
           f"{pct('secondary_border_opacity', 100)}%; --secondary-shadow: {rest}; --secondary-shadow-hover: {hover};",
           # The badge icon's box: shaded from lighter at the top, or flat.
           "--badge-fill: " + ("linear-gradient(160deg, color-mix(in srgb, var(--badge) 70%, white), var(--badge));"
                               if mode.get("badge_gradient", True) is not False else "var(--badge);"),
           f"--hero-pill-alpha: {pct('hero_pill_opacity', 16)}%; "
           f"--hero-pill-line-alpha: {pct('hero_pill_border_opacity', 0)}%; "
           f"--hero-pill-line-width: {min(pct('hero_pill_border_width', 1), 8)}px;"]
    if mode.get("hero_buttons_own") is True:
        bg, line = pct("hero_button_opacity", 12), pct("hero_button_border_opacity", 42)
        rest, hover = shadow("hero_button_shadow")
        out.append(
            f"--hero-primary: {mode['hero_primary']}; --hero-primary-ink: {mode['hero_primary_text']}; "
            f"--hero-btn: {mode['hero_button']}; --hero-btn-ink: {mode['hero_button_text']}; "
            f"--hero-btn-line: {mode['hero_button_border']}; "
            f"--hero-btn-alpha: {bg}%; --hero-btn-alpha-hover: {min(100, bg + 10)}%; "
            f"--hero-btn-line-alpha: {line}%; --hero-btn-line-alpha-hover: {min(100, line + 28)}%; "
            f"--hero-btn-shadow: {rest}; --hero-btn-shadow-hover: {hover};")
    else:
        out.append(
            "--hero-primary: var(--button); --hero-primary-ink: var(--button-ink); "
            "--hero-btn: var(--hero-ink); --hero-btn-ink: var(--hero-ink); --hero-btn-line: var(--hero-ink); "
            "--hero-btn-alpha: 12%; --hero-btn-alpha-hover: 22%; --hero-btn-line-alpha: 42%; "
            "--hero-btn-line-alpha-hover: 70%; --hero-btn-shadow: var(--shadow-sm); --hero-btn-shadow-hover: var(--shadow-md);")
    return " ".join(out)


def _font(value: str, faces: list[str]) -> str:
    if value in FONT_STACKS:
        return FONT_STACKS[value]
    if value.startswith("/media/"):
        family = "Site font " + re.sub(r"[^A-Za-z0-9]", "", value.rsplit("/", 1)[-1].split(".")[0])[:12]
        ext = value.rsplit(".", 1)[-1].lower()
        faces.append(
            f'@font-face {{ font-family: "{family}"; font-display: swap; font-weight: 100 900; '
            f'src: url("{value}") format("{FONT_FORMATS.get(ext, "woff2")}"); }}'
        )
        return f'"{family}", {FONT_STACKS["system"]}'
    return FONT_STACKS["system"]


def _ink_for(hex_color: str) -> str:
    """White, unless the color is so light that white falls under 2:1 on it
    (WCAG relative luminance); then a near-black. Icons are large graphics,
    and white glyphs on colored tiles is the look the palette is made for."""
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    lum = 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    return "#ffffff" if 1.05 / (lum + 0.05) >= 2.0 else "#2a2000"


def theme_css(theme: dict) -> str:
    faces: list[str] = []
    body = _font(theme["font_body"], faces)
    heading = _font(theme["font_heading"], faces) if theme["font_heading"] != theme["font_body"] else "var(--font-body)"

    def colors(mode: dict) -> str:
        return " ".join([f"{COLOR_VARS[k]}: {v};" for k, v in mode.items() if k in COLOR_VARS]
                        + [_button_vars(mode)])

    # Each palette color with the ink that reads on it: dark on light colors
    # (the yellow), white on the rest.
    palette = " ".join(f"--c-{k}: {v}; --c-{k}-ink: {_ink_for(v)};" for k, v in theme["palette"].items())
    shared = (
        f"--font-body: {body}; --font-heading: {heading}; "
        f"--font-size: {theme['font_size']}px; --heading-weight: {theme['heading_weight']}; "
        f"--radius: {theme['radius']}px; --maxw: {theme['width']}px; {palette}"
    )
    # A color the site hasn't saved yet (one added since) takes its default.
    light = colors({**site_schema.LIGHT, **theme["light"]})
    dark = colors({**site_schema.DARK, **theme["dark"]})
    # data-theme is always set by the head script; the media query covers a
    # visitor with scripts off, who still gets dark when the system is dark.
    # The owner's own CSS comes last, so it can override the theme. It sits
    # inside a <style> element: "</" is written as the CSS escape "<\\/" so
    # it can never close that element early.
    custom = (theme.get("custom_css") or "").replace("</", "<\\/")
    return "\n".join(faces + [
        f":root {{ {shared} {light} }}",
        f':root[data-theme="dark"] {{ {dark} }}',
        f'@media (prefers-color-scheme: dark) {{ :root:not([data-theme]) {{ {dark} }} }}'
        if theme["mode"] == "system" else "",
        custom,
    ])


# ———————————————————————————— Who sees the site ————————————————————————————
# Separate from publishing: Publish puts the draft's changes live; the status
# says whether visitors get the site at all. It is a setting, so a change
# applies at once, and the repository keeps serving whatever it is, so
# installed copies go on updating during maintenance.

STATUSES = ("published", "maintenance", "unpublished", "off")
STATUS_LABELS = {"published": "Live", "maintenance": "Maintenance", "unpublished": "Unpublished", "off": "Off"}

STATUS_PAGE_DEFAULTS = {
    "maintenance": {
        "title": "Back soon",
        "message": "{app_name} is getting some care and will be back shortly.",
        "until": "",
        "updates_note": True,
    },
    "unpublished": {
        "title": "Coming soon",
        "message": "{app_name} is getting ready. Check back soon.",
        "updates_note": False,
    },
    # No website at all, for a repository-only install: a short page saying
    # what this address is, or a redirect to the project's own page.
    "off": {
        "title": "{app_name}",
        "message": "This address hosts the Flatpak repository for {app_name}.",
        "redirect": "",
        "install_note": True,
    },
}
STATUS_LIMITS = {"title": 80, "message": 600, "redirect": 500}


def status() -> str:
    """The site's status. An install that never set one is unpublished until
    its first publish, published after it, so a new install doesn't show the
    placeholder site to the world."""
    stored = get_setting("site_status")
    if stored in STATUSES:
        return stored
    return "published" if SiteRevision.query.first() else "unpublished"


def status_pages() -> dict:
    stored = get_setting("site_status_pages")
    pages = copy.deepcopy(STATUS_PAGE_DEFAULTS)
    if stored:
        try:
            for name, values in json.loads(stored).items():
                if name in pages and isinstance(values, dict):
                    pages[name].update({k: v for k, v in values.items() if k in pages[name]})
        except ValueError:
            pass
    return pages


def status_json() -> dict:
    return {"status": status(), "pages": status_pages()}


def set_status(new_status: str | None = None, pages: dict | None = None) -> dict:
    """Change the status, the status pages' text, or both.
    Raises site_schema.Invalid with every problem; nothing is saved then."""
    from .models import set_setting
    errors = []
    if new_status is not None and new_status not in STATUSES:
        errors.append({"path": "$.status", "message": "one of: " + ", ".join(STATUSES)})
    current = status_pages()
    for name, values in (pages or {}).items():
        if name not in current or not isinstance(values, dict):
            errors.append({"path": f"$.pages.{name}", "message": "maintenance, unpublished or off"})
            continue
        for key, value in values.items():
            path = f"$.pages.{name}.{key}"
            if key not in current[name]:
                errors.append({"path": path, "message": "not a field here"})
            elif key in ("updates_note", "install_note"):
                if not isinstance(value, bool):
                    errors.append({"path": path, "message": "expected true or false"})
                else:
                    current[name][key] = value
            elif key == "until":
                value = str(value or "").strip()
                if value and not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:\d{2})$", value):
                    errors.append({"path": path, "message": "a date and time like 2026-10-08T14:00Z, or empty"})
                else:
                    current[name][key] = value
            elif key == "redirect":
                value = str(value or "").strip()
                if value and not re.match(r"^https?://[^\s<>\"]+$", value):
                    errors.append({"path": path, "message": "an address starting with https:// or http://, or empty"})
                elif len(value) > STATUS_LIMITS[key]:
                    errors.append({"path": path, "message": f"at most {STATUS_LIMITS[key]} characters"})
                else:
                    current[name][key] = value
            else:
                value = str(value or "").strip()
                if not value and key == "title":
                    errors.append({"path": path, "message": "a title is needed"})
                elif len(value) > STATUS_LIMITS[key]:
                    errors.append({"path": path, "message": f"at most {STATUS_LIMITS[key]} characters"})
                else:
                    current[name][key] = value
    if errors:
        raise site_schema.Invalid(errors)
    if pages:
        set_setting("site_status_pages", json.dumps(current))
    if new_status is not None:
        set_setting("site_status", new_status)
    return status_json()
