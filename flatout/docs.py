"""The site's documentation: guides kept in the site document's ``docs``
part, written in the site editor like everything else, and shown at /docs.

Each guide is Markdown. Its headings get anchors here, after sanitizing, so
the ids are ones this module made and every guide has an "On this page" list
built from them. Fenced code keeps its language for the page's script to
color, and ``!!! note`` blocks become callouts. Search runs in the visitor's
browser over /docs/search.json, which this module writes from the same
guides.

The admin's preview renders the draft through the same functions
(admin.preview_docs, admin.preview_guide).
"""
import re
from dataclasses import dataclass, field

import markdown as md_lib
from flask import Blueprint, abort, jsonify, render_template, request, url_for
from markupsafe import Markup

from . import site
from .sanitize import sanitize_html, strip_tags

bp = Blueprint("docs", __name__)

WORDS_PER_MINUTE = 200
SEARCH_TEXT_MAX = 20000   # characters of a guide's text in the search index
CALLOUTS = {"note", "tip", "warning"}

_HEADING = re.compile(r"<(h[234])(?: id=\"([^\"]*)\")?>(.*?)</\1>", re.S)
_DIV = re.compile(r"<div class=\"admonition ([a-z]+)\">|<div[^>]*>|</div>")


@dataclass
class Guide:
    """A guide ready to show: its HTML with anchors, and what the sidebar,
    the On this page list and search need from it."""
    slug: str
    title: str
    category: str
    icon: str
    summary: str
    published: bool
    html: Markup = Markup("")
    toc: list = field(default_factory=list)
    text: str = ""

    @property
    def minutes(self) -> int:
        return max(1, round(len(self.text.split()) / WORDS_PER_MINUTE))


def slugify(text: str) -> str:
    """An anchor the sanitizer's rule allows: a letter first, then letters,
    digits and dashes, 48 at most."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not slug or not slug[0].isalpha():
        slug = "s-" + slug if slug else "section"
    return slug[:48].rstrip("-")


def _callouts(html: str) -> str:
    """Python-Markdown's admonitions as blockquotes the sanitizer keeps:
    <blockquote class="tip"> and a first line marked as its title. Any other
    <div> the text wrote goes, its contents kept, as the sanitizer would."""
    stack: list[bool] = []

    def swap(m):
        if m.group(0) == "</div>":
            was = stack.pop() if stack else False
            return "</blockquote>" if was else ""
        kind = m.group(1)
        stack.append(kind is not None)
        if kind is None:
            return ""
        return f'<blockquote class="{kind if kind in CALLOUTS else "note"}">'
    html = _DIV.sub(swap, html)
    return html.replace('<p class="admonition-title">', '<p class="callout-title">')


def anchors(html: str) -> tuple[str, list[dict]]:
    """Every h2 to h4 with an id (its own, or one made from its text, made
    unique), and a link to itself; and the h2 and h3 as a list, in order."""
    seen: set[str] = set()
    toc: list[dict] = []

    def tag(m):
        level, given, inner = m.group(1), m.group(2), m.group(3)
        text = strip_tags(inner)
        base = given or slugify(text)
        hid, n = base, 2
        while hid in seen:
            hid = f"{base[:44]}-{n}"
            n += 1
        seen.add(hid)
        if level in ("h2", "h3"):
            toc.append({"level": int(level[1]), "id": hid, "text": text})
        link = f'<a class="heading-anchor" href="#{hid}" aria-label="Link to this section">#</a>'
        return f'<{level} id="{hid}">{inner}{link}</{level}>'
    return _HEADING.sub(tag, html), toc


def render(s: "site.Renderer", raw: dict) -> Guide:
    g = Guide(slug=raw["slug"], title=s.fill(raw["title"]), category=raw.get("category", ""),
              icon=raw.get("icon") or "book", summary=s.fill(raw.get("summary", "")),
              published=raw.get("published", True))
    body = s.fill(raw.get("body", ""))
    if body:
        html = md_lib.markdown(body, extensions=["extra", "sane_lists", "admonition"])
        html = sanitize_html(_callouts(html), site=True)
        g.text = strip_tags(html)
        html, g.toc = anchors(html)
        g.html = Markup(html)
    return g


class Docs:
    """The documentation of one site document, live or draft."""

    def __init__(self, s: "site.Renderer"):
        self.s = s
        self.conf = s.doc.get("docs") or {}
        shown = [g for g in self.conf.get("guides", []) if g.get("published", True) or s.preview]
        self.guides = [render(s, g) for g in shown]

    @property
    def title(self) -> str:
        return self.s.fill(self.conf.get("title") or "Documentation")

    @property
    def lead(self) -> str:
        return self.s.fill(self.conf.get("lead", ""))

    def find(self, slug: str) -> Guide | None:
        return next((g for g in self.guides if g.slug == slug), None)

    def groups(self) -> list[dict]:
        """The guides by category: the listed categories in their order, then
        any others in the order their first guide comes."""
        order = [c["name"] for c in self.conf.get("categories", []) if c.get("name")]
        for g in self.guides:
            if g.category not in order:
                order.append(g.category)
        out = []
        for name in order:
            members = [g for g in self.guides if g.category == name]
            if members:
                out.append({"name": name, "guides": members})
        return out

    def neighbors(self, guide: Guide) -> tuple[Guide | None, Guide | None]:
        """The guides before and after this one, in sidebar order."""
        flat = [g for grp in self.groups() for g in grp["guides"]]
        i = flat.index(guide)
        return (flat[i - 1] if i else None), (flat[i + 1] if i + 1 < len(flat) else None)

    def url(self, slug: str = "") -> str:
        if self.s.preview:
            return url_for("admin.preview_guide", slug=slug) if slug else url_for("admin.preview_docs")
        return url_for("docs.guide", slug=slug) if slug else url_for("docs.index")

    def search_url(self) -> str:
        return url_for("admin.preview_docs_search") if self.s.preview else url_for("docs.search")

    def index_json(self) -> list[dict]:
        return [{
            "url": self.url(g.slug),
            "title": g.title,
            "category": g.category,
            "summary": self.s.plain(g.summary),
            "headings": [{"id": h["id"], "text": h["text"]} for h in g.toc],
            "text": g.text[:SEARCH_TEXT_MAX],
        } for g in self.guides]


def is_on(doc: dict) -> bool:
    return bool((doc.get("docs") or {}).get("enabled"))


def render_index(doc: dict, preview: bool = False):
    from .public import _renderer
    s = _renderer(doc, preview)
    return render_template("site/docs_index.html", s=s, docs=Docs(s))


def render_guide(doc: dict, slug: str, preview: bool = False):
    from .public import _renderer
    s = _renderer(doc, preview)
    docs = Docs(s)
    guide = docs.find(slug)
    if guide is None:
        return None
    before, after = docs.neighbors(guide)
    return render_template("site/docs_guide.html", s=s, docs=docs, guide=guide, before=before, after=after)


def search_index(doc: dict, preview: bool = False):
    from .public import _renderer
    resp = jsonify(Docs(_renderer(doc, preview)).index_json())
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.before_request
def _gate():
    """The docs follow the site's status, as its pages do, and exist only
    while they are published."""
    from .public import render_status, visitor_status
    state = visitor_status()
    if state:
        return render_status(state)
    if not is_on(site.get("live")):
        abort(404)
    return None


@bp.route("/docs")
def index():
    return render_index(site.get("live"))


@bp.route("/docs/search.json")
def search():
    return search_index(site.get("live"))


@bp.route("/docs/<slug>")
def guide(slug):
    resp = render_guide(site.get("live"), slug)
    if resp is None:
        abort(404)
    return resp


def sitemap_urls(doc: dict, base: str) -> list[str]:
    if not is_on(doc):
        return []
    guides = [g["slug"] for g in doc["docs"].get("guides", []) if g.get("published", True)]
    return [f"{base}/docs"] + [f"{base}/docs/{slug}" for slug in guides]


def nav_link(s: "site.Renderer", where: str) -> dict | None:
    """The header's or footer's link to the docs, when they are on and the
    owner wants it there."""
    conf = s.doc.get("docs") or {}
    if not conf.get("enabled") and not (s.preview and conf.get("guides")):
        return None
    if not conf.get(where, True):
        return None
    href = url_for("admin.preview_docs") if s.preview else url_for("docs.index")
    return {"label": s.fill(conf.get("nav_label") or "Docs"), "url": href,
            "active": request.path.startswith(href)}
