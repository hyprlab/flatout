"""The shape of the public site, as data.

Everything an owner can change about their homepage lives in one JSON document:
the app's identity, the theme, the header and footer, the install dialog, the
extra pages, and an ordered list of sections. This module declares that
document once. The same declaration:

* fills in a new install's placeholder content (``default_document``),
* checks and cleans every change, from the editor or the API (``validate``),
* drives the editor's forms and the API's JSON Schema (``schema_json``).

Text fields may use placeholders such as ``{app_name}``; they are filled in
when the page renders (``site.placeholders``).
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field as dc_field
from typing import Any

from .icons import ICONS

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")

# Page slugs live at the site root (/privacy), so they can't shadow a route.
RESERVED_SLUGS = {
    "admin", "api", "login", "logout", "register", "setup", "healthz", "media",
    "flatpak", "repo", "rpm", "deb", "static", "mcp", "preview", "download", "account",
    "settings", "search", "robots.txt", "sitemap.xml", "favicon.ico", "items", "docs",
    "windows", "winsparkle",
}


# Fields that left the document, and where they went, so a client that still
# sends them is told rather than just refused.
MOVED = {
    "$.app.app_id": "now a repository setting: Repository > App, or PATCH /api/v1/repo/settings",
    "$.app.remote_name": "now a repository setting: Repository > App, or PATCH /api/v1/repo/settings",
}


def take_moved(doc: dict) -> dict:
    """Remove the fields that became repository settings from a document
    (one saved before they moved, or an old revision) and return them."""
    app = doc.get("app") if isinstance(doc, dict) else None
    if not isinstance(app, dict):
        return {}
    return {k: app.pop(k) for k in ("app_id", "remote_name") if k in app}


class Invalid(Exception):
    """Collects every problem in a document, each with the path to it."""

    def __init__(self, errors: list[dict]):
        super().__init__("; ".join(f"{e['path']}: {e['message']}" for e in errors))
        self.errors = errors


# ———————————————————————————— Fields ————————————————————————————

@dataclass
class F:
    """One field. ``type`` is one of: text, textarea, markdown, url, image,
    color, bool, select, int, icon, list, group."""
    type: str
    label: str
    default: Any = None
    help: str = ""
    max: int | None = None          # characters for text; items for list; value for int
    min: int | None = None          # value for int
    choices: list | None = None     # select: [(value, label), ...]
    item: "F | None" = None         # list: the item's field (usually a group)
    fields: dict | None = None      # group: name -> F
    item_label: str = ""            # list: what one item is called in the editor
    title_field: str = ""           # list of groups: the field that names an item
    folds: list | None = None       # group: [{key, label, fields}], drawn as folds in the editor
    switch: str = ""                # group: a field; the editor shows the others only while it is switch_on
    switch_on: Any = True           # group: the switch's value that shows the others

    def to_json(self) -> dict:
        out: dict[str, Any] = {"type": self.type, "label": self.label}
        if self.help:
            out["help"] = self.help
        if self.max is not None:
            out["max"] = self.max
        if self.min is not None:
            out["min"] = self.min
        if self.choices is not None:
            out["choices"] = [{"value": v, "label": lbl} for v, lbl in self.choices]
        if self.type == "list":
            out["item"] = self.item.to_json()
            out["item_label"] = self.item_label or "item"
            if self.title_field:
                out["title_field"] = self.title_field
        if self.type == "group":
            out["fields"] = {k: f.to_json() for k, f in self.fields.items()}
            if self.folds:
                out["folds"] = self.folds
            if self.switch:
                out["switch"] = self.switch
                out["switch_on"] = self.switch_on
        if self.type not in ("list", "group") or (self.type == "list" and self.default):
            out["default"] = self.default
        return out

    def default_value(self):
        if self.type == "group":
            return {k: f.default_value() for k, f in self.fields.items()}
        if self.type == "list":
            return copy.deepcopy(self.default) if self.default is not None else []
        return copy.deepcopy(self.default)


def text(label, default="", max=200, help=""):
    return F("text", label, default, help, max=max)


def textarea(label, default="", max=2000, help=""):
    return F("textarea", label, default, help, max=max)


def markdown(label, default="", max=20000, help="Markdown: **bold**, *italic*, [links](https://…), lists, `code`. Basic HTML tags work too."):
    return F("markdown", label, default, help, max=max)


def url(label, default="", help=""):
    return F("url", label, default, help, max=2000)


def image(label, default="", help=""):
    return F("image", label, default, help, max=2000)


def color(label, default):
    return F("color", label, default)


def boolean(label, default=False, help=""):
    return F("bool", label, default, help)


def select(label, choices, default, help=""):
    return F("select", label, default, help, choices=choices)


def integer(label, default, min, max, help=""):
    return F("int", label, default, help, min=min, max=max)


def icon(label="Icon", default="", help="A built-in icon, or the URL of an uploaded image."):
    return F("icon", label, default, help, max=2000)


def group(label, fields, help="", folds=None):
    """``folds`` gathers fields the editor shows behind a fold of their own:
    [(key, label), ...], each taking the fields named ``<key>_…``. A fold's
    ``title_field`` is its ``<key>_title``, when there is one, so the fold
    reads as the site names it. Fields in no fold come first."""
    out = F("group", label, help=help, fields=fields)
    if folds:
        out.folds = [{"key": k, "label": lbl,
                      "fields": [n for n in fields if n.startswith(k + "_")],
                      **({"title_field": k + "_title"} if k + "_title" in fields else {})}
                     for k, lbl in folds]
    return out


def items(label, item, default=None, max=50, item_label="item", title_field="", help=""):
    return F("list", label, default or [], help, max=max, item=item,
             item_label=item_label, title_field=title_field)


# ———————————————————————————— Shared pieces ————————————————————————————

BUTTON_STYLES = [
    ("primary", "Primary"), ("ghost", "Outline"), ("dark", "Dark"),
    ("discord", "Discord blurple"), ("coffee", "Buy me a coffee yellow"),
]

PALETTE = [
    ("purple", "Purple"), ("blue", "Blue"), ("green", "Green"),
    ("yellow", "Yellow"), ("teal", "Teal"), ("pink", "Pink"),
]


# Around each screenshot of a gallery: the theme's panel color, the card
# color, a wash of the accent or a palette color, or nothing.
FRAMES = [("tint", "Panel color"), ("surface", "Card color"), ("accent", "Accent")] + PALETTE + [("none", "No frame")]


def button_item():
    return group("Button", {
        "label": text("Label", max=60),
        "url": url("Link", help="Leave empty to hide the button. #install opens the install dialog."),
        "icon": icon(),
        "style": select("Style", BUTTON_STYLES, "ghost"),
    })


def buttons(label="Buttons", default=None, max=6):
    return items(label, button_item(), default, max=max, item_label="button", title_field="label")


def link_item():
    return group("Link", {
        "label": text("Label", max=60),
        "url": url("Link"),
    })


# The footer's button that opens into a panel of the maker's other projects,
# each with its icon, name and a line about it, opening in a new tab.
PROJECT_LAYOUTS = [("stacked", "Icon above the name"), ("beside", "Icon beside the name")]
PROJECT_SOURCES = [("manual", "Listed here"), ("hub", "From Flatout Hub")]

PROJECTS = group("Other projects", {
    "label": text("Button label", "More projects", max=40,
                  help="The footer shows the button once a project has a name and a link."),
    "layout": select("Layout", PROJECT_LAYOUTS, "stacked",
                     help="Beside puts each name and description to the right of its icon, in up to two "
                          "columns; above centers them under it, in up to three. Phones list them one to a "
                          "row with the words beside the icon either way."),
    "source": select("Source", PROJECT_SOURCES, "manual",
                     help="From Flatout Hub lists the apps of the Hub set under Settings > Flatout Hub, "
                          "less this one, and keeps the list up to date. The list below is then not shown."),
    "items": items("Projects", group("Project", {
        "icon": image("Icon", help="Square, at least 96 px. SVG or PNG. Without one, the name's first letter."),
        "name": text("Name", max=60),
        "description": text("Short description", max=120, help="One line under the name."),
        "url": url("Link", help="Opens in a new tab."),
    }), [], max=24, item_label="project", title_field="name"),
    # A link to the developer's homepage, where every project is listed: in
    # the corner of the panel's bottom row that the button leaves free.
    "home": group("Homepage link", {
        "label": text("Label", "", max=60,
                      help="Such as hyprlab.co. A link in the panel's lower left corner to your homepage, where "
                           "all your projects are. Leave it empty to hide it."),
        "url": url("Link", help="Opens in a new tab."),
        "icon": image("Icon", help="Your own mark, such as your homepage's icon. Square, SVG or PNG."),
    }),
})


def add_footer_projects(doc: dict) -> bool:
    """Give a document made before the footer could list other projects its
    empty projects part. False when it has one already."""
    footer = doc.get("footer")
    if not isinstance(footer, dict) or "projects" in footer:
        return False
    footer["projects"] = PROJECTS.default_value()
    return True


def add_projects_source(doc: dict) -> bool:
    """Give a document made before the footer's projects could come from a
    Flatout Hub the list kept by hand. False when it says already."""
    projects = (doc.get("footer") or {}).get("projects") if isinstance(doc, dict) else None
    if not isinstance(projects, dict) or "source" in projects:
        return False
    projects["source"] = "manual"
    return True


PAGE_KINDS = [("text", "Text"), ("releases", "Release notes")]


def release_notes_page(slug: str = "releases") -> dict:
    """The release notes page a new site starts with, and the one an older
    site is given once (flatout._migrate)."""
    return {"slug": slug, "title": "Release notes", "kind": "releases", "body": "", "published": True,
            "in_footer": False, "in_nav": False}


def add_release_notes_page(doc: dict) -> bool:
    """Give a document made before pages could be release notes its page,
    at /releases, or /release-notes when an owner's page has that address.
    False when it has one already."""
    pages = doc.setdefault("pages", [])
    if any(p.get("kind") == "releases" for p in pages):
        return False
    taken = {p.get("slug") for p in pages}
    slug = next((x for x in ("releases", "release-notes", "changes") if x not in taken), None)
    if slug is None or len(pages) >= 40:
        return False
    pages.append(release_notes_page(slug))
    return True


# ———————————————————————————— Section types ————————————————————————————

BADGE_SHADOWS = [("none", "None"), ("soft", "Soft"), ("strong", "Strong")]


def badge_look() -> F:
    """A section's badge icon, styled on its own instead of by the theme's
    Badge icons colors: box, icon and border colors for each mode, and the
    box's opacity, shading, shadow, rounding and size."""
    out = group("Badge look", {
        "own": boolean("Give this badge its own look", False,
                       help="Off, it uses the Badge icons colors under Design. Turned on, it starts from them."),
        "box": color("Badge box color in light mode", "#004eff"),
        "box_dark": color("Badge box color in dark mode", "#7d97ff"),
        "box_opacity": integer("Badge box opacity (%)", 100, 0, 100,
                               help="0 shows the page through the box, 100 is the solid color."),
        "gradient": boolean("Badge box gradient", True,
                            help="Shades the box from lighter at the top to its color at the foot."),
        "icon": color("Badge icon color in light mode", "#ffffff"),
        "icon_dark": color("Badge icon color in dark mode", "#0d0b1f"),
        "border": color("Badge border color in light mode", "#ffffff"),
        "border_dark": color("Badge border color in dark mode", "#ffffff"),
        "border_opacity": integer("Badge border opacity (%)", 0, 0, 100, help="0 hides the border."),
        "border_width": integer("Badge border width (px)", 1, 0, 8),
        "shadow": select("Badge shadow", BADGE_SHADOWS, "soft"),
        "radius": integer("Badge corner rounding (px)", 6, 0, 80),
        "size": integer("Badge box size (px)", 76, 40, 160, help="The icon is drawn at a little over half of it."),
    })
    out.switch = "own"
    return out


# One distro of an install guide's distro tabs.
DISTRO = group("Distro", {
    "name": text("Name", max=40),
    "status": select("Status", [("ready", "Works out of the box"), ("setup", "Needs a one-time setup")], "ready"),
    "status_text": text("Status label", max=100),
    "body": markdown("Text", max=4000),
    "steps": items("Steps", group("Step", {
        "text": markdown("Text", max=1200),
        "command": textarea("Command", max=600, help="Shown in a copyable box."),
    }), max=10, item_label="step", title_field="text"),
    "command": textarea("Final command", max=600, help="Shown in a copyable box."),
    "command_at": select("The command goes", [("end", "After the steps"), ("body", "Right after the text")],
                         "end"),
    "steps_title": text("Steps heading", max=120, help="Optional, above the steps."),
    "steps_intro": markdown("Before the steps", max=2000),
    "note": markdown("Note at the end", max=2000),
})


# Where the beta section takes a part of the install guide from.
PART_SOURCES = [("install", "Same as the install guide"), ("own", "Its own"), ("off", "Hidden")]


def install_part(label: str, fields: dict) -> F:
    """One part of the install guide as the beta section shows it: the
    install guide's own, the beta's own (the fields), or none. Hidden until
    chosen, so a beta section from before looks as it did; a new one starts
    with the install guide's (new_section)."""
    out = group(label, {"source": select(
        "Shows", PART_SOURCES, "off",
        help="Same as the install guide keeps one copy for both. Its own gives the beta different content."),
        **fields})
    out.switch, out.switch_on = "source", "own"
    return out


@dataclass
class SectionType:
    label: str
    description: str
    fields: dict
    defaults: dict = dc_field(default_factory=dict)


SECTION_TYPES: dict[str, SectionType] = {
    "hero": SectionType(
        "Hero", "The first screen: the icon, the headline, the download button.",
        {
            "announcement": group("Announcement pill", {
                "text": text("Text", max=160, help="Leave empty to hide the pill. **Bold** works."),
                "link_label": text("Link label", max=60),
                "link_url": url("Link"),
            }),
            "show_icon": boolean("Show the app icon", True),
            "title": text("Headline", max=160),
            "subtitle": markdown("Subheading", max=600),
            "download_label": text("Download button label", "Download", max=60,
                                   help="Opens the install dialog. Leave empty to hide it."),
            "buttons": buttons("More buttons"),
            "badges": items("Badges", group("Badge", {
                "text": text("Text", max=60),
                "color": select("Dot color", PALETTE, "green"),
            }), max=6, item_label="badge", title_field="text"),
            "screenshot": image("Screenshot", help="Shown under the headline, framed by the hero."),
            "screenshot_dark": image("Screenshot in dark mode", help="Optional. Used when the visitor is in dark mode."),
            "screenshot_alt": text("Screenshot description", max=300, help="Read aloud by screen readers."),
            "tilt": boolean("Tilt the screenshot as the page scrolls",
                            help="It leans back as it comes into view, stands upright as it rises, and tips "
                                 "forward as it leaves. Still for visitors who ask for less motion."),
            "fade": boolean("Fade into the page",
                            help="The hero's color blends into the page below it, behind the screenshot "
                                 "if there is one, instead of ending at a straight edge."),
            "fade_length": integer("Fade length (px)", 470, 80, 1200,
                                   help="How far the blend runs on a wide screen. Phones use about half."),
            "background": select("Background", [("flat", "The hero color"),
                                                ("gradient", "A gradient from the hero color into the accent"),
                                                ("glow", "The hero color with soft light behind the text")], "flat",
                                 help="The colors are the theme's hero and accent colors, under Design."),
            "layout": select("Layout", [("stacked", "Centered, the screenshot under the text"),
                                        ("side", "The text on the left, the screenshot beside it")], "stacked",
                             help="Beside the text needs a screenshot; phones always stack."),
        },
    ),
    "features": SectionType(
        "Feature cards", "A grid of short cards, each with an icon.",
        {
            "eyebrow": text("Eyebrow", max=60, help="A small label above the title."),
            "title": text("Title", max=160),
            "lead": markdown("Introduction", max=None),
            "columns": select("Columns on wide screens", [("2", "Two"), ("3", "Three"), ("4", "Four")], "4"),
            "cards": items("Cards", group("Card", {
                "icon": icon(),
                "color": select("Icon color", PALETTE, "purple"),
                "title": text("Title", max=120),
                "body": markdown("Text", max=1200),
                "link_label": text("Link label", max=60,
                                   help="A link at the foot of the card. The links of cards side by side line up."),
                "link_url": url("Link", help="#install opens the install dialog."),
            }), max=24, item_label="card", title_field="title"),
            "tinted": boolean("Tinted background"),
        },
    ),
    "gallery": SectionType(
        "Screenshots", "Framed screenshots with captions. A click opens them full size.",
        {
            "eyebrow": text("Eyebrow", max=60),
            "title": text("Title", max=160),
            "lead": markdown("Introduction", max=600),
            "layout": select("Layout", [("grid", "Equal columns"),
                                        ("row", "One row, the pictures all the same height")], "grid",
                             help="One row suits two or three uploaded pictures of different shapes."),
            "joined": boolean("Join the section above",
                              help="No gap of its own: the screenshots sit right under the section before."),
            "frame": select("Frame", FRAMES, "tint",
                            help="The panel around each screenshot. The colors are the theme's, so they follow dark mode."),
            "items": items("Screenshots", group("Screenshot", {
                "image": image("Image"),
                "image_dark": image("Image in dark mode", help="Optional."),
                "alt": text("Description", max=300, help="Read aloud by screen readers."),
                "title": text("Caption title", max=120),
                "caption": markdown("Caption", max=600),
                "share": integer("Width share", 0, 0, 10000,
                                 help="In the one-row layout: its width against the others' (1000 and 1325 make "
                                      "the second 1.325 times as wide). 0 sizes it by its picture's shape."),
            }), max=12, item_label="screenshot", title_field="title"),
            "tinted": boolean("Tinted background"),
        },
    ),
    "band": SectionType(
        "Highlight band", "A full-width colored band with a checklist and a big number.",
        {
            "eyebrow": text("Eyebrow", max=60),
            "title": text("Title", max=160),
            "lead": markdown("Introduction", max=600),
            "items": items("Checklist", group("Point", {
                "title": text("Title", max=120),
                "body": markdown("Text", max=600),
            }), max=8, item_label="point", title_field="title"),
            "stat_value": text("Big number", max=12, help="Leave empty to hide the card."),
            "stat_label": text("Label under it", max=120),
            "tinted": boolean("Tinted background", help="The tint of the other sections and dark text, instead of the band color."),
        },
    ),
    "text": SectionType(
        "Text", "A title and free text, for an about section, a story or a manifesto.",
        {
            "eyebrow": text("Eyebrow", max=60),
            "title": text("Title", max=160),
            "lead": markdown("Introduction", max=600),
            "body": markdown("Text", help="Markdown: **bold**, *italic*, [links](https://…), lists, `code`. "
                                          "{: .center} or {: .left} on the line after a paragraph or list "
                                          "aligns it on its own; {#name} after a heading makes it #name."),
            "icon": icon("Badge icon", help="Optional, shown above the title."),
            "badge": badge_look(),
            "align": select("Alignment", [("center", "Centered"), ("left", "Left")], "center"),
            "tinted": boolean("Tinted background"),
            "width": integer("Text width (px)", 712, 400, 1100, help="How wide the title and text may run."),
            "buttons": buttons(),
            "buttons_at": select("Buttons go", [("end", "After the text"), ("lead", "Under the introduction")],
                                 "end"),
            "reveal": select("Fade in as it scrolls into view",
                             [("blocks", "The title, the introduction and the text, one after another"),
                              ("headings", "The same, with each heading and what follows it on its own"),
                              ("none", "No: shown as it is")], "blocks"),
        },
    ),
    "install": SectionType(
        "Install guide", "The download button, what visitors need, and per-distro setup steps.",
        {
            "show_icon": boolean("Show the app icon", True),
            "title": text("Title", "Install {app_name}", max=160),
            "lead": markdown("Introduction", max=600),
            "beta_note": markdown("Note while there is only a beta", max=1000,
                                  help="While the app has a beta but no release yet, the download button offers the "
                                       "beta and this note is shown under the introduction, such as: {app_name} is in "
                                       "beta and updates to the first release by itself. Gone once a release is out."),
            "download_label": text("Download button label", "Download", max=60),
            "requirements_title": text("Requirements title", "What you'll need", max=120),
            "requirements": items("Requirements", group("Requirement", {
                "title": text("Title", max=120),
                "body": markdown("Text", max=1200),
            }), max=10, item_label="requirement", title_field="title"),
            "requirements_note": markdown("Note under the requirements", max=2000),
            "distros_title": text("Distro guide title", "Will it run on my distro?", max=120),
            "distros": items("Distros", DISTRO, max=12, item_label="distro", title_field="name"),
            "after": markdown("Text after the guide", max=4000),
            "buttons": buttons(),
            "closing": items("Closing blocks", group("Block", {
                "text": markdown("Text", max=2000),
                "buttons": buttons(),
            }), max=6, item_label="block", title_field="text",
                help="Text and buttons in turn, after everything above: a word on bug reports and its "
                     "button, then one on donations and its button."),
            "tinted": boolean("Tinted background"),
        },
    ),
    "beta": SectionType(
        "Beta channel", "How to install the beta. Shown only while a beta release exists and there is a release "
                        "too: until the first release, the install guide offers the beta itself.",
        {
            "show_icon": boolean("Show the app icon", False,
                                 help="Above the title, as the install guide shows it. An icon chosen below is "
                                      "shown instead."),
            "icon": image("Icon", help="Optional, above the title: the beta's own app icon, say."),
            "title": text("Title", "Install {app_name} beta", max=160),
            "lead": markdown("Introduction", max=600),
            "show_version": boolean("Show the beta's version", False),
            "hide_after_release": boolean("Hide once the release catches up", False,
                                          help="Hidden while the newest release is as new as the newest beta, or "
                                               "newer, and shown again with the next beta."),
            "warning": markdown("Warning box", max=2000),
            "body": markdown("Text", max=4000),
            "button_label": text("Button label", "Download beta", max=60),
            "chooser": boolean("Button opens the install dialog", True,
                               help="The beta's own dialog: its machines and every way it is published, as the "
                                    "install dialog has the stable release's. Off, the button downloads the "
                                    "beta's install file."),
            "button_at": select("Button goes", [("warning", "After the warning"), ("text", "After the text")],
                                "text"),
            "button_note": text("Note under the button", max=300),
            "command_intro": text("Before the command", max=300,
                                  help="Such as: Prefer the terminal? Install it with:"),
            "command": textarea("Command", max=600,
                                help="Shown in a copyable box, such as flatpak install --from {beta_flatpakref_url}"),
            "after": markdown("Small print after the command", max=2000),
            # The install guide's parts, after the beta's own.
            "requirements": install_part("What you'll need", {
                "title": text("Requirements title", "What you'll need", max=120),
                "items": items("Requirements", group("Requirement", {
                    "title": text("Title", max=120),
                    "body": markdown("Text", max=1200),
                }), max=10, item_label="requirement", title_field="title"),
                "note": markdown("Note under the requirements", max=2000),
            }),
            "distros": install_part("Distro guide", {
                "title": text("Distro guide title", "Will it run on my distro?", max=120),
                "items": items("Distros", DISTRO, max=12, item_label="distro", title_field="name"),
            }),
            "closing": install_part("Closing text and buttons", {
                "after": markdown("Text after the guide", max=4000),
                "buttons": buttons(),
                "blocks": items("Closing blocks", group("Block", {
                    "text": markdown("Text", max=2000),
                    "buttons": buttons(),
                }), max=6, item_label="block", title_field="text"),
            }),
            "width": integer("Text width (px)", 712, 400, 1100, help="How wide everything under the title may run."),
            "tinted": boolean("Tinted background", True),
            "reveal": select("Fade in as it scrolls into view",
                             [("parts", "Each part under the title, one after another"),
                              ("whole", "The title, then everything under it as one")], "parts"),
        },
    ),
    "releases": SectionType(
        "What's new", "The newest releases and their notes, straight from the repository.",
        {
            "title": text("Title", "What's new", max=160),
            "lead": markdown("Introduction", max=600),
            "count": integer("How many releases", 3, 1, 20),
            "channel": select("Channel", [("stable", "Stable only"), ("all", "Stable and beta")], "stable"),
            "notes_label": text("Button to all release notes", "All release notes", max=60,
                                help="Under the list, to the release notes page (under Pages), while it is "
                                     "published. Leave empty to hide the button."),
            "tinted": boolean("Tinted background"),
        },
    ),
    "docker": SectionType(
        "Docker", "Container images, and a compose file or commands to copy.",
        {
            "eyebrow": text("Eyebrow", max=60),
            "title": text("Title", max=160),
            "lead": markdown("Introduction", max=600),
            "images": items("Images", group("Image", {
                "name": text("Image", max=120, help="As people pull it, such as hyprlab/flatout."),
                "title": text("What it is", max=80),
                "body": markdown("Text", max=1200),
                "tags": text("Tags", max=200, help="Separated by spaces or commas, such as latest beta 2."),
                "url": url("Link", help="Its page on Docker Hub, say."),
                "link_label": text("Link label", "Docker Hub", max=40),
            }), max=8, item_label="image", title_field="title"),
            "code_title": text("Code box title", "docker-compose.yml", max=120),
            "code": textarea("Code", max=8000, help="A compose file or commands, shown in a box with a copy button."),
            "code_note": markdown("Under the code", max=2000),
            "buttons": buttons(),
            "tinted": boolean("Tinted background"),
        },
    ),
    "faq": SectionType(
        "Questions", "Questions and answers that open on a click.",
        {
            "title": text("Title", "Questions", max=160),
            "lead": markdown("Introduction", max=600),
            "items": items("Questions", group("Question", {
                "question": text("Question", max=200),
                "answer": markdown("Answer", max=4000),
            }), max=40, item_label="question", title_field="question"),
            "tinted": boolean("Tinted background"),
        },
    ),
    "people": SectionType(
        "People", "Credits: contributors, translators, sponsors.",
        {
            "title": text("Title", "Thanks", max=160),
            "lead": markdown("Introduction", max=600),
            "people": items("People", group("Person", {
                "name": text("Name", max=80),
                "url": url("Link"),
                "note": markdown("What they did", max=400),
            }), max=100, item_label="person", title_field="name"),
            "after": markdown("Text after the list", max=2000),
            "tinted": boolean("Tinted background", True),
        },
    ),
    "cta": SectionType(
        "Call to action", "A centered closing block with buttons.",
        {
            "show_icon": boolean("Show the app icon", False),
            "icon": icon("Badge icon", help="Shown when the app icon is off."),
            "badge": badge_look(),
            "title": text("Title", max=160),
            "lead": markdown("Introduction", max=600),
            "buttons": buttons(),
            "note": markdown("Small print", max=2000),
            "tinted": boolean("Tinted background"),
        },
    ),
}

SECTION_COMMON = {
    "id": text("Section id", max=48, help="Also the anchor: /#features jumps here."),
    "type": text("Type", max=20),
    "enabled": boolean("Shown", True),
}


# ———————————————————————————— The theme ————————————————————————————

# A custom shadow's measures, at rest and under the pointer: the field
# suffix, its label and the range it takes (lengths in px).
SHADOW_PARTS = [("x", "X offset (px)", -40, 40), ("y", "Y offset (px)", -40, 40),
                ("blur", "blur (px)", 0, 100), ("spread", "spread (px)", -40, 40)]


def shadow_fields(key: str, label: str, d: dict) -> dict:
    """A custom shadow for ``key``: offsets, blur, spread, color and opacity,
    then the same under the pointer, each label naming what it sets."""
    out = {}
    for state, words in (("", "shadow"), ("_hover", "hover shadow")):
        for part, what, lo, hi in SHADOW_PARTS:
            name = f"{key}{state}_{part}"
            out[name] = integer(f"{label} {words} {what}", d[name], lo, hi)
        out[f"{key}{state}_color"] = color(f"{label} {words} color", d[f"{key}{state}_color"])
        out[f"{key}{state}_opacity"] = integer(f"{label} {words} opacity (%)", d[f"{key}{state}_opacity"], 0, 100)
    return out


def shadow_defaults(key: str, ink: str, rest: int, hover: int) -> dict:
    """A custom shadow's starting measures: soft below the button, and
    larger and deeper under the pointer."""
    return {f"{key}_x": 0, f"{key}_y": 3, f"{key}_blur": 10, f"{key}_spread": 0, f"{key}_color": ink,
            f"{key}_opacity": rest, f"{key}_hover_x": 0, f"{key}_hover_y": 10, f"{key}_hover_blur": 30,
            f"{key}_hover_spread": 0, f"{key}_hover_color": ink, f"{key}_hover_opacity": hover}


def mode_colors(d: dict, label: str) -> F:
    return group(label, {
        "accent": color("Accent: links, focus, highlights", d["accent"]),
        "accent_text": color("Text on the accent", d["accent_text"]),
        "button": color("Download button", d["button"]),
        "button_text": color("Text on the download button", d["button_text"]),
        "highlight": color("Checkmarks and the big number", d["highlight"]),
        "highlight_text": color("Text on the highlight", d["highlight_text"]),
        "hero": color("Hero and header background", d["hero"]),
        "hero_text": color("Text on the hero", d["hero_text"]),
        "band": color("Highlight band background", d["band"]),
        "band_text": color("Text on the band", d["band_text"]),
        "background": color("Page background", d["background"]),
        "background_alt": color("Panels", d["background_alt"]),
        "hover": color("Hover", d["hover"]),
        "chosen": color("Chosen option in the install dialog", d["chosen"]),
        "section_alt": color("Tinted sections and footer", d["section_alt"]),
        "surface": color("Cards and dialogs", d["surface"]),
        "text": color("Text", d["text"]),
        "text_muted": color("Secondary text", d["text_muted"]),
        "border": color("Borders", d["border"]),
        "card_hover": color("Card hover border", d["card_hover"]),
        # Code and command boxes: install commands, the Docker section, and
        # code blocks in guides and pages, with their light coloring by
        # language (```yaml): comments, strings, numbers, keys, keywords.
        "code": color("Code box background", d["code"]),
        "code_text": color("Code box text", d["code_text"]),
        "code_border": color("Code box border", d["code_border"]),
        "code_comment": color("Comments", d["code_comment"]),
        "code_string": color("Strings", d["code_string"]),
        "code_number": color("Numbers", d["code_number"]),
        "code_property": color("Keys and properties", d["code_property"]),
        "code_keyword": color("Keywords", d["code_keyword"]),
        "secondary": color("Secondary button background", d["secondary"]),
        "secondary_opacity": integer("Secondary button background opacity (%)", d["secondary_opacity"], 0, 100,
                                     help="0 shows what is behind the button, 100 is the solid color."),
        "secondary_text": color("Secondary button text", d["secondary_text"]),
        "secondary_border": color("Secondary button border", d["secondary_border"]),
        "secondary_border_opacity": integer("Secondary button border opacity (%)", d["secondary_border_opacity"], 0, 100),
        "secondary_shadow": select("Secondary button shadow", SHADOWS, d["secondary_shadow"]),
        **shadow_fields("secondary_shadow", "Secondary button", d),
        # The badge icon above a text or call-to-action section's title.
        "badge": color("Badge icon box", d["badge"]),
        "badge_gradient": boolean("Badge icon box gradient", d["badge_gradient"],
                                  help="Shades the box from lighter at the top to its color at the foot."),
        "badge_text": color("Badge icon", d["badge_text"]),
        # The hero's buttons follow the hero unless the owner gives them
        # colors of their own; the pill always has its own.
        "hero_buttons_own": boolean("Give the hero's buttons their own colors", d["hero_buttons_own"],
                                    help="Off, the download button is the same as everywhere else and secondary "
                                         "buttons are a wash of the hero's text color. Turned on, they start "
                                         "from that look. The header's download button follows them while the "
                                         "header sits on the hero."),
        "hero_primary": color("Hero download button", d["hero_primary"]),
        "hero_primary_text": color("Hero download button text", d["hero_primary_text"]),
        "hero_button": color("Hero secondary button background", d["hero_button"]),
        "hero_button_opacity": integer("Hero secondary button background opacity (%)", d["hero_button_opacity"], 0, 100,
                                       help="0 shows the hero through the button, 100 is the solid color."),
        "hero_button_text": color("Hero secondary button text", d["hero_button_text"]),
        "hero_button_border": color("Hero secondary button border", d["hero_button_border"]),
        "hero_button_border_opacity": integer("Hero secondary button border opacity (%)", d["hero_button_border_opacity"], 0, 100),
        "hero_button_shadow": select("Hero secondary button shadow", SHADOWS, d["hero_button_shadow"]),
        **shadow_fields("hero_button_shadow", "Hero secondary button", d),
        "hero_pill": color("Hero announcement pill", d["hero_pill"]),
        "hero_pill_text": color("Hero announcement pill text", d["hero_pill_text"]),
        "hero_pill_border": color("Hero announcement pill border", d["hero_pill_border"]),
        "hero_pill_border_opacity": integer("Hero announcement pill border opacity (%)",
                                            d["hero_pill_border_opacity"], 0, 100,
                                            help="0 hides the border, 100 is the solid color."),
        "hero_pill_border_width": integer("Hero announcement pill border width (px)", d["hero_pill_border_width"], 0, 8),
        "hero_pill_opacity": integer("Hero announcement pill opacity (%)", d["hero_pill_opacity"], 0, 100),
    })


SHADOWS = [("none", "None"), ("soft", "Soft"), ("strong", "Strong"), ("custom", "Custom")]
# What buttons and the pill showed before they had settings (2.14.0):
# secondary buttons in the surface color with the borders' color; on the
# hero, the hero's text color washed over the hero.
BUTTON_LOOK = {"secondary_opacity": 100, "secondary_border_opacity": 100, "secondary_shadow": "soft",
               "hero_buttons_own": False, "hero_button_opacity": 12, "hero_button_border_opacity": 42,
               "hero_button_shadow": "soft", "hero_pill_opacity": 16,
               "hero_pill_border_opacity": 0, "hero_pill_border_width": 1}


LIGHT = {
    "accent": "#004eff", "accent_text": "#ffffff", "button": "#fec11e", "button_text": "#3a2b00",
    "highlight": "#f6b40a", "highlight_text": "#3a2b00", "hero": "#005bff", "hero_text": "#ffffff",
    "band": "#005bff", "band_text": "#ffffff", "background": "#ffffff", "background_alt": "#eef3ff",
    "hover": "#eef3ff", "chosen": "#dee8ff", "section_alt": "#f2f4f6", "surface": "#ffffff", "text": "#241a34", "text_muted": "#5b5170",
    "border": "#e2e9fb", "card_hover": "#b0c7fc", "code": "#241a34", "code_text": "#f4eefc",
    "code_border": "#3d334c", "code_comment": "#968fa2", "code_string": "#69cfa4", "code_number": "#f5c553",
    "code_property": "#6ea4eb", "code_keyword": "#e98dc4",
    "secondary": "#ffffff", "secondary_text": "#241a34", "secondary_border": "#e2e9fb",
    "hero_primary": "#fec11e", "hero_primary_text": "#3a2b00", "hero_button": "#ffffff", "hero_button_text": "#ffffff",
    "hero_button_border": "#ffffff", "hero_pill": "#ffffff", "hero_pill_text": "#ffffff",
    "hero_pill_border": "#ffffff", **BUTTON_LOOK,
    "badge": "#004eff", "badge_gradient": True, "badge_text": "#ffffff",
    **shadow_defaults("secondary_shadow", "#241a34", 8, 12), **shadow_defaults("hero_button_shadow", "#241a34", 8, 12),
}
DARK = {
    "accent": "#7d97ff", "accent_text": "#0d0b1f", "button": "#fec11e", "button_text": "#3a2b00",
    "highlight": "#f6b40a", "highlight_text": "#3a2b00", "hero": "#16309c", "hero_text": "#ffffff",
    "band": "#1b2b8f", "band_text": "#ffffff", "background": "#0d0b1f", "background_alt": "#15123a",
    "hover": "#15123a", "chosen": "#242559", "section_alt": "#0f0d2a", "surface": "#171440", "text": "#ece8ff", "text_muted": "#b1a9d8",
    "border": "#2b2660", "card_hover": "#3d3f83", "code": "#07061a", "code_text": "#e8e2ff",
    "code_border": "#222035", "code_comment": "#837f98", "code_string": "#66cca5", "code_number": "#f2c254",
    "code_property": "#6ba0ec", "code_keyword": "#e68ac4",
    "secondary": "#171440", "secondary_text": "#ece8ff", "secondary_border": "#2b2660",
    "hero_primary": "#fec11e", "hero_primary_text": "#3a2b00", "hero_button": "#ffffff", "hero_button_text": "#ffffff",
    "hero_button_border": "#ffffff", "hero_pill": "#ffffff", "hero_pill_text": "#ffffff",
    "hero_pill_border": "#ffffff", **BUTTON_LOOK,
    "badge": "#7d97ff", "badge_gradient": True, "badge_text": "#0d0b1f",
    **shadow_defaults("secondary_shadow", "#000000", 30, 45), **shadow_defaults("hero_button_shadow", "#000000", 30, 45),
}

def chosen_color(accent: str, surface: str) -> str:
    """The chosen install option's color before it was a setting: the accent
    at 13% over the surface, as the stylesheet mixed it."""
    def rgb(h):
        h = h.lstrip("#")
        h = "".join(c * 2 for c in h) if len(h) == 3 else h[:6]
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(a * .13 + b * .87):02x}" for a, b in zip(rgb(accent), rgb(surface)))


def add_chosen_color(doc: dict) -> bool:
    """Give a document from before the chosen install option had a color of
    its own (2.5.0) the one it showed, from its accent and surface, in each
    mode. False when it has them already."""
    changed = False
    for mode, base in (("light", LIGHT), ("dark", DARK)):
        colors = doc.get("theme", {}).get(mode)
        if not isinstance(colors, dict) or "chosen" in colors:
            continue
        try:
            colors["chosen"] = chosen_color(colors.get("accent", base["accent"]), colors.get("surface", base["surface"]))
        except ValueError:
            colors["chosen"] = base["chosen"]
        changed = True
    return changed


def add_hover_color(doc: dict) -> bool:
    """Give a document from before hover had a color of its own (2.6.0) the
    one it showed: its panels color, in each mode. False when it has them."""
    changed = False
    for mode, base in (("light", LIGHT), ("dark", DARK)):
        colors = doc.get("theme", {}).get(mode)
        if not isinstance(colors, dict) or "hover" in colors:
            continue
        colors["hover"] = colors.get("background_alt") or base["hover"]
        changed = True
    return changed


def add_docs(doc: dict) -> bool:
    """Give a document made before sites had documentation its docs part,
    off and empty. False when it has one already."""
    if "docs" in doc:
        return False
    doc["docs"] = DOCS.default_value()
    return True


def add_install_beta(doc: dict) -> bool:
    """Give a document made before the beta's install dialog could have
    settings of its own its install_beta part, using the release's as it
    did. False when it has one already."""
    if "install_beta" in doc:
        return False
    doc["install_beta"] = DOCUMENT.fields["install_beta"].default_value()
    return True


def mix_colors(a: str, b: str, share: float) -> str:
    """``share`` of color a over color b, as CSS color-mix() in sRGB does."""
    def rgb(h):
        h = h.lstrip("#")
        h = "".join(c * 2 for c in h) if len(h) == 3 else h[:6]
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02x}" for x, y in zip(rgb(a), rgb(b)))


def add_card_hover_color(doc: dict) -> bool:
    """Give a document from before the card hover border had a color of its
    own (2.7.0) the one it showed: 22% of its accent over its borders, in
    each mode. False when it has them already."""
    changed = False
    for mode, base in (("light", LIGHT), ("dark", DARK)):
        colors = doc.get("theme", {}).get(mode)
        if not isinstance(colors, dict) or "card_hover" in colors:
            continue
        try:
            colors["card_hover"] = mix_colors(colors.get("accent", base["accent"]), colors.get("border", base["border"]), .22)
        except ValueError:
            colors["card_hover"] = base["card_hover"]
        changed = True
    return changed


def add_button_controls(doc: dict) -> bool:
    """Give a document from before buttons and the hero's pill had settings
    (2.14.0) the look they had, from its own colors, in each mode: secondary
    buttons in its surface, text and border colors; the hero's buttons
    following the hero, set to start from what they showed. False when it
    has them already."""
    changed = False
    for mode, base in (("light", LIGHT), ("dark", DARK)):
        colors = doc.get("theme", {}).get(mode)
        if not isinstance(colors, dict) or "secondary" in colors:
            continue

        def own(key):
            v = colors.get(key)
            return v if isinstance(v, str) and HEX_RE.match(v) else base[key]
        ink = own("hero_text")
        colors.update(secondary=own("surface"), secondary_text=own("text"), secondary_border=own("border"),
                      hero_primary=own("button"), hero_primary_text=own("button_text"),
                      hero_button=ink, hero_button_text=ink, hero_button_border=ink, hero_pill=ink,
                      hero_pill_text=ink, hero_pill_border=ink, **BUTTON_LOOK)
        changed = True
    return changed


def add_badge_colors(doc: dict) -> bool:
    """Give a document from before the badge icon had colors of its own
    (2.17.0) the ones it showed: its accent, shaded, with the accent's text
    color for the icon, in each mode. False when it has them already."""
    changed = False
    for mode, base in (("light", LIGHT), ("dark", DARK)):
        colors = doc.get("theme", {}).get(mode)
        if not isinstance(colors, dict) or "badge" in colors:
            continue

        def own(key):
            v = colors.get(key)
            return v if isinstance(v, str) and HEX_RE.match(v) else base[key]
        colors.update(badge=own("accent"), badge_gradient=True, badge_text=own("accent_text"))
        changed = True
    return changed


def add_pill_colors(doc: dict) -> bool:
    """Give a document from before the hero's announcement pill had a text
    and a border color (2.15.0) the hero text color it showed, in each
    mode; the border starts hidden. False when it has them already."""
    changed = False
    for mode, base in (("light", LIGHT), ("dark", DARK)):
        colors = doc.get("theme", {}).get(mode)
        if not isinstance(colors, dict):
            continue
        ink = colors.get("hero_text")
        ink = ink if isinstance(ink, str) and HEX_RE.match(ink) else base["hero_text"]
        for key in ("hero_pill_text", "hero_pill_border"):
            if key not in colors:
                colors[key] = ink
                changed = True
    return changed


FONT_CHOICES = [
    ("cantarell", "Cantarell (GNOME)"), ("inter", "Inter"), ("system", "The visitor's system font"),
    ("serif", "A serif system font"), ("mono", "A monospace system font"),
]

THEME = group("Design", {
    "mode": select("Color mode", [("system", "Follow the visitor's system"), ("light", "Always light"), ("dark", "Always dark")], "system"),
    "show_toggle": boolean("Show the light/dark switch in the header", True),
    "light": mode_colors(LIGHT, "Light colors"),
    "dark": mode_colors(DARK, "Dark colors"),
    "palette": group("Icon palette", {
        "purple": color("Purple", "#004eff"), "blue": color("Blue", "#3584e4"),
        "green": color("Green", "#2ec27e"), "yellow": color("Yellow", "#f6b40a"),
        "teal": color("Teal", "#00b0b5"), "pink": color("Pink", "#e56db1"),
    }, help="The colors feature-card icons and badges choose from."),
    "font_body": F("font", "Body font", "cantarell", "A built-in font, or an uploaded font file.", max=2000, choices=FONT_CHOICES),
    "font_heading": F("font", "Heading font", "cantarell", "A built-in font, or an uploaded font file.", max=2000, choices=FONT_CHOICES),
    "font_size": integer("Base text size (px)", 16, 13, 22, help="Everything on the page scales with it."),
    "heading_weight": select("Heading weight", [("600", "Semibold"), ("700", "Bold"), ("800", "Extra bold"), ("900", "Black")], "800"),
    "radius": integer("Corner rounding (px)", 18, 0, 32),
    "width": integer("Content width (px)", 1120, 880, 1440),
    "custom_css": textarea("Custom CSS", "", max=20000,
                           help="Added after the theme's colors, for touches the settings don't reach: "
                                "a hand-picked shade, a font stack. The page's own variables, such as "
                                "--accent and --c-blue, can be used and changed."),
})


# ———————————————————————————— The install dialog's formats ————————————————————————————

# The built-in tip under a Flatpak format: the same install, as a command.
_TERMINAL_TIP = {"title": "Prefer the terminal?", "text": "", "command": "{command}"}
# Bazaar finds apps only in repositories it knows, so it can't open the install file.
_BAZAAR_TIP = {"title": "Using Bazaar?",
               "text": "Bazaar does not install from this file yet: it only finds apps in repositories it already "
                       "knows. Add the {app_name} repository once, then search for {app_name} in Bazaar:",
               "command": "flatpak remote-add --if-not-exists {remote_name} {flatpakrepo_url}"}

INSTALL_TIP = group("Tip", {
    "title": text("Title", "", max=80, help="Shown folded, such as: Using Bazaar?"),
    "text": markdown("Text", "", max=2000),
    "command": textarea("Command", "", max=600,
                        help="Shown in a box with a Copy button. {command} is this format's own install "
                             "command, for the release or the beta, whichever dialog it is in."),
})


def _install_format(key, offer, title, above, below, tips, url=None, help="", extra=None, offered=True):
    """One way to install's fields, the same for each: offered or not, its
    name, the text above and below its buttons (or commands), and its tips.
    A format's own fields (extra) come before its text."""
    out = {
        f"{key}_method": boolean(offer, offered, help=help),
        f"{key}_title": text("Name", title, max=80),
    }
    if url is not None:
        out[f"{key}_url"] = url
    for name, field in (extra or {}).items():
        out[f"{key}_{name}"] = field
    out[f"{key}_above"] = markdown("Above the buttons", above, max=2000)
    out[f"{key}_below"] = markdown("Below the buttons", below, max=2000)
    out[f"{key}_tips"] = items("Tips", INSTALL_TIP, copy.deepcopy(tips), max=6, item_label="tip", title_field="title")
    return out


# The fields each format had before they all had the same ones (1.15.0).
# upgrade_install() carries a document's text across; the API names the
# new field for a client still sending an old one.
INSTALL_RETIRED = {
    "show_arch_picker": "no longer used: every file has a button per machine",
    "ref_button": "no longer used: the button is named after the file",
    "bundle_button": "no longer used: each button is named after its file",
    "rpm_files_button": "no longer used: each button is named after its file",
    "deb_files_button": "no longer used: each button is named after its file",
    "rpm_files_title": "no longer used: the files' buttons follow the commands",
    "deb_files_title": "no longer used: the files' buttons follow the commands",
}
for _k in ("ref", "repo", "rpm", "deb", "appimage"):
    INSTALL_RETIRED[f"{_k}_desc"] = f"now install.{_k}_above"
for _k in ("repo", "rpm", "deb"):
    INSTALL_RETIRED[f"{_k}_lead"] = f"now install.{_k}_above"
INSTALL_RETIRED["bundle_desc"] = "now install.bundle_below"
for _k in ("ref", "bundle", "rpm", "deb", "appimage"):
    INSTALL_RETIRED[f"{_k}_after"] = f"now install.{_k}_below"
for _k in ("rpm", "deb"):
    INSTALL_RETIRED[f"{_k}_files_text"] = f"now install.{_k}_below"
for _k in ("ref_tip_title", "ref_tip_text", "ref_tip_command", "ref_terminal_intro", "ref_terminal_after"):
    INSTALL_RETIRED[_k] = "now install.ref_tips"
for _k in ("bundle_terminal_intro", "bundle_terminal_after"):
    INSTALL_RETIRED[_k] = "now install.bundle_tips"
INSTALL_RETIRED["appimage_terminal"] = "now install.appimage_tips"


def upgrade_install(doc: dict) -> bool:
    """Carry a document's install dialog from the fields each format had
    before 1.15.0 to the ones they all share. Text moves to where it showed:
    descriptions and leads above, after-texts below, the tip and the
    terminal wording into tips. True if anything changed.

    Only a dialog wholly in the old shape: one that already has the shared
    fields (an old field patched onto a current site) is left for the
    validator, which names the field that took the old one's place."""
    conf = doc.get("install") if isinstance(doc, dict) else None
    if not isinstance(conf, dict) or not any(k in conf for k in INSTALL_RETIRED):
        return False
    if any(k.endswith(("_above", "_below", "_tips")) for k in conf):
        return False
    old = {k: conf.pop(k) for k in list(conf) if k in INSTALL_RETIRED}

    def join(*keys):
        return "\n\n".join(v.strip() for v in (old.get(k) for k in keys) if isinstance(v, str) and v.strip())

    def put(key, value):
        conf.setdefault(key, value)

    for k in ("ref", "appimage"):
        put(f"{k}_above", join(f"{k}_desc"))
    for k in ("repo", "rpm", "deb"):
        put(f"{k}_above", join(f"{k}_desc", f"{k}_lead"))
    put("ref_below", join("ref_after"))
    put("bundle_above", "")
    put("bundle_below", join("bundle_desc", "bundle_after"))   # its description had moved under the buttons
    put("repo_below", "")
    for k in ("rpm", "deb"):
        put(f"{k}_below", join(f"{k}_after", f"{k}_files_text"))
    put("appimage_below", join("appimage_after"))

    def terminal(intro, after):
        return {"title": "Prefer the terminal?", "text": join(intro, after), "command": "{command}"}

    ref_tips = []
    if isinstance(old.get("ref_tip_title"), str) and old["ref_tip_title"].strip():
        ref_tips.append({"title": old["ref_tip_title"].strip(), "text": old.get("ref_tip_text") or "",
                         "command": old.get("ref_tip_command") or ""})
    ref_tips.append(terminal("ref_terminal_intro", "ref_terminal_after"))
    put("ref_tips", ref_tips)
    put("bundle_tips", [terminal("bundle_terminal_intro", "bundle_terminal_after")])
    put("appimage_tips", [{"title": "Prefer the terminal?", "text": join("appimage_terminal"), "command": ""}]
        if join("appimage_terminal") else [])
    return True


def install_fields(title: str) -> dict:
    """The install dialog's fields: the release's (install) and the beta's
    own (install_beta) have the same ones."""
    return {
        "title": text("Title", title, max=120),
        "show_version": boolean("Show the version under the title", False),
        "flatpak_setup_url": url("Flatpak setup guide", "https://flatpak.org/setup/"),
        "footer": markdown("Small print", "", max=2000),
        # Every way to install has the same fields, in a fold of its own in
        # the editor: whether it's offered, its name in the list, text above
        # and below its buttons (or its commands), and folded tips. Every
        # default is the built-in text; emptying a field leaves that piece out.
        # The list already names each format and its machines, so the text is
        # kept to what the buttons and commands don't say.
        **_install_format("ref", "Offer the install file (.flatpakref)", "Install via Flatpakref",
                          "", "Update repo bundled",
                          [_BAZAAR_TIP, _TERMINAL_TIP]),
        **_install_format("bundle", "Offer the full .flatpak download", "Full Flatpak download",
                          "", "Update repo bundled",
                          [_TERMINAL_TIP],
                          url=url("Address",
                                  help="Empty serves the bundles uploaded here. Another address, such as a GitHub "
                                       "release asset, offers the download from there; {arch} in it becomes "
                                       "x86_64 or aarch64.")),
        **_install_format("repo", "Offer adding the repository", "Add the repository",
                          "For app stores that only search repositories they know.\n\n"
                          "Add the repository once, then find {app_name} in your app store or install it from "
                          "a terminal:",
                          "", [], offered=False,
                          help="The install file's Bazaar tip adds the repository too."),
        **_install_format("rpm", "Offer the dnf repository", "Fedora package", "", "",
                          [], help="Shown once an RPM is published under Releases."),
        **_install_format("deb", "Offer the apt repository", "Debian and Ubuntu package", "", "",
                          [], help="Shown once a Debian package is published under Releases."),
        **_install_format("snap", "Offer the snap", "Snap", "",
                          "snapd doesn't update a snap installed this way. For a new version, quit the app and run "
                          "the same commands.",
                          [], help="Shown once a snap is published under Releases.",
                          extra={"connect": textarea("Interfaces to connect", "", max=600,
                                                     help="The plugs snapd leaves unconnected, one per line, such as "
                                                          "password-manager-service. Each adds a snap connect "
                                                          "command after the install.")}),
        **_install_format("appimage", "Offer the AppImage", "AppImage", "", "",
                          [], help="Shown once an AppImage is published under Releases."),
        **_install_format("macos", "Offer the Mac app", "macOS",
                          "",
                          "**Open the download** and move {app_name} to your Applications folder.",
                          [], help="Shown once a Mac app is published under Releases. Chosen first for visitors "
                                   "on a Mac.",
                          extra={"icon": image("Mac icon", help="Shown above the Mac app's instructions, 96 px wide. "
                                                                "Optional.")}),
        **_install_format("windows", "Offer the Windows app", "Windows",
                          "",
                          "**Open the download** and follow the installer.",
                          [], help="Shown once a Windows app (.exe or .msi) is published under Releases. Chosen "
                                   "first for visitors on Windows.",
                          extra={"which": markdown("Which one?", "**Which one?** The `.exe` installs it for you. "
                                                   "The `.msi` is for administrators who install it on many "
                                                   "computers at once.", max=600,
                                                   help="Shown when both an .exe and an .msi are offered.")}),
        **_install_format("files", "Offer other downloads", "Other downloads", "",
                          "Downloaded files don't update themselves: come back here for a new version.",
                          [], help="Tarballs and other files published under Releases."),
    }


INSTALL_FOLDS = [("ref", "Install file (.flatpakref)"), ("bundle", "Full .flatpak download"),
                 ("repo", "Flatpak repository"), ("rpm", "dnf repository"), ("deb", "apt repository"), ("snap", "Snap"),
                 ("appimage", "AppImage"), ("macos", "macOS"), ("windows", "Windows"), ("files", "Other downloads")]


# ———————————————————————————— The document ————————————————————————————

DOC_BODY_HELP = ("Markdown: **bold**, *italic*, [links](/docs/another-guide), lists, tables, `code`, and fenced "
                 "code blocks with a language (```yaml) for coloring. !!! note, !!! tip or !!! warning, then the "
                 "text indented, makes a callout. Headings get anchors and fill the On this page list.")

DOCS = group("Documentation", {
    "enabled": boolean("Publish the documentation", False,
                       help="Guides at /docs, with a sidebar, search and a list of each guide's headings."),
    "title": text("Title", "Documentation", max=80),
    "lead": markdown("Introduction", "Guides to installing, running and using {app_name}.", max=600),
    "in_nav": boolean("Linked in the header", True),
    "nav_label": text("Header and footer link", "Docs", max=40),
    "in_footer": boolean("Linked in the footer", True),
    "categories": items("Categories", group("Category", {
        "name": text("Name", max=60),
    }), [], max=20, item_label="category", title_field="name",
        help="The sidebar's groups, in this order. Guides in a category not listed here follow them."),
    "guides": items("Guides", group("Guide", {
        "slug": text("Address", max=48, help="The guide lives at /docs/<address>, such as /docs/installation."),
        "title": text("Title", max=160),
        "category": text("Category", max=60, help="One of the categories above."),
        "icon": icon("Icon", "book"),
        "summary": markdown("Summary", max=300, help="Under the title, on the index's cards and in search results. Markdown works; search shows it as plain text."),
        "body": markdown("Text", max=100000, help=DOC_BODY_HELP),
        "published": boolean("Published", True),
    }), [], max=150, item_label="guide", title_field="title"),
})


# A banner asking visitors about cookies. Their answer stays in their
# browser (localStorage "site-consent"), with a fingerprint of the message so
# a changed message asks again; scripts that need consent read
# <html data-consent> or listen for the "site:consent" event.
COOKIE_NOTICE = group("Cookie notice", {
    "show": boolean("Show a cookie notice", False,
                    help="A banner on every page until a visitor answers it. Their answer is kept in their own "
                         "browser, and they are asked again if the message changes."),
    "message": markdown("Message", "This site keeps a few small things in your browser to work and to remember "
                                   "your choices.", max=600,
                        help="**Bold** and [links](https://…) work."),
    "policy_label": text("Policy link", "Privacy policy", max=60, help="Leave it empty to hide the link."),
    "policy_url": url("Policy address", "/privacy", help="Such as /privacy, a page of this site."),
    "accept_label": text("Accept button", "Accept", max=40),
    "decline_label": text("Decline button", "Decline", max=40,
                          help="Leave it empty for a notice with the one button."),
    "position": select("Where it shows", [("bar", "Across the bottom"), ("left", "Bottom left corner"),
                                          ("right", "Bottom right corner")], "bar"),
    "settings_label": text("Footer link", "Cookie settings", max=40,
                           help="Lets a visitor change their answer later. Leave it empty to hide it."),
})


DOCUMENT = group("Site", {
    # The Flatpak app ID and the remote name are repository settings, not
    # part of the site: Repository > App, PATCH /api/v1/repo/settings.
    "app": group("Name and links", {
        "name": text("App name", "Your App", max=80),
        "tagline": text("Tagline", "A short line about what it does.", max=160,
                        help="Used in the footer and as the page description."),
        "source_url": url("Source code", help="Used by {source_url}."),
        "issues_url": url("Bug reports", help="Used by {issues_url}."),
        "license": text("License", "", max=80, help="Shown in the footer, such as GPL-3.0-or-later."),
    }),
    "images": group("Images", {
        "icon": image("App icon", help="Square, at least 256 px. SVG or PNG."),
        "favicon": image("Browser tab icon", help="Defaults to the app icon."),
        "wordmark": image("Wordmark", help="Replaces the app name in the header and footer."),
        "wordmark_dark": image("Wordmark in dark mode", help="Optional."),
        "social": image("Social preview", help="1200 x 630, shown when a link to the site is shared."),
    }),
    "seo": group("Search and sharing", {
        "title": text("Page title", "{app_name}: {app_tagline}", max=160),
        "description": textarea("Description", "{app_tagline}", max=300),
    }),
    "nav": group("Header", {
        "links": items("Links", link_item(), [], max=8, item_label="link", title_field="label"),
        "icon_links": items("Icon links", group("Icon link", {
            "icon": icon(),
            "label": text("Label", max=60, help="Read aloud by screen readers."),
            "url": url("Link"),
        }), [], max=6, item_label="icon link", title_field="label"),
        "cta_label": text("Button label", "Get {app_name}", max=60,
                          help="Opens the install dialog. Leave empty to hide it."),
    }),
    "footer": group("Footer", {
        "wordmark": image("Wordmark", help="Optional, the footer's own: shown here even when the header keeps "
                                           "the name as text. Empty uses the site's wordmark, if any."),
        "wordmark_dark": image("Wordmark in dark mode", help="Optional."),
        "tagline": text("Tagline", "{app_tagline}", max=200),
        "links": items("Links", link_item(), [], max=12, item_label="link", title_field="label"),
        "show_install_link": boolean("Link to the install dialog", True),
        "show_admin_link": boolean("Link to the admin sign-in", False),
        "made_by": group("Made by", {
            "label": text("Label", "Built by", max=40),
            "name": text("Name", "", max=80, help="Leave the name and logos empty to hide the line."),
            "url": url("Link"),
            "icon": image("Icon", help="A small mark beside the name, such as the maker's icon. Without a logo, "
                                       "the name is written out beside it in the headings' font."),
            "logo": image("Logo", help="A wordmark picture shown instead of the icon and the name."),
            "logo_dark": image("Logo in dark mode"),
        }),
        "buttons": buttons("Buttons", [], max=6),
        "projects": PROJECTS,
        "legal": text("Small print", "© {year} {app_name}", max=300,
                       help="**Bold** and [links](https://…) work."),
    }),
    "install": group("Install dialog", install_fields("Install {app_name}"), folds=INSTALL_FOLDS),
    # The beta section's dialog. Until "own" is on it uses the release's
    # settings above, with the beta section's title and icon.
    "install_beta": group("Beta install dialog", {
        "own": boolean("Settings of its own", False,
                       help="Off, the beta's dialog uses the install dialog's settings, with the Beta section's "
                            "title and icon. On, everything below sets it up instead."),
        **install_fields("Install the {app_name} beta"),
    }, folds=INSTALL_FOLDS),
    "cookies": COOKIE_NOTICE,
    "not_found": group("Page not found", {
        "title": text("Title", "Page not found", max=120),
        "message": markdown("Message", "We couldn't find that page. It may have been moved or never existed.", max=600),
        "button": text("Button label", "Back to home", max=60),
    }),
    "sections": items("Sections", group("Section", {}), max=60, item_label="section"),
    "pages": items("Pages", group("Page", {
        "slug": text("Address", max=48, help="The page lives at /<address>, such as /privacy."),
        "title": text("Title", max=160),
        "kind": select("Shows", PAGE_KINDS, "text",
                       help="Release notes shows the text as an introduction, then every release and its "
                            "notes, sorted by version. The What's new section's button opens it."),
        "body": markdown("Text", max=100000,
                         help="Markdown: **bold**, *italic*, [links](https://…), lists, `code`. {: .note} on the line "
                              "after a paragraph sets it in small print; {#name} after a heading makes it #name."),
        "published": boolean("Published", True),
        "in_footer": boolean("Linked in the footer", True),
        "in_nav": boolean("Linked in the header", False),
    }), max=40, item_label="page", title_field="title"),
    "docs": DOCS,
    "theme": THEME,
})


# ———————————————————————————— Placeholder content ————————————————————————————

def _section(sid: str, stype: str, enabled: bool = True, **values) -> dict:
    out = {"id": sid, "type": stype, "enabled": enabled}
    fields = SECTION_TYPES[stype].fields
    for name, f in fields.items():
        out[name] = copy.deepcopy(values[name]) if name in values else f.default_value()
    unknown = set(values) - set(fields)
    assert not unknown, f"{stype}: {unknown}"
    return out


def _distros() -> list[dict]:
    """The install guide's starting distros, each filled out with the distro
    fields' defaults."""
    blank = SECTION_TYPES["install"].fields["distros"].item.default_value()
    return [dict(blank, **d) for d in _distro_text()]


def _distro_text() -> list[dict]:
    install = "flatpak install --from {flatpakref_url}"
    return [
        {"name": "Fedora", "status": "ready", "status_text": "Works out of the box",
         "body": "Fedora ships Flatpak with Flathub ready to use. Install {app_name}:",
         "steps": [], "command": install},
        {"name": "Ubuntu", "status": "setup", "status_text": "A one-time setup, then it works",
         "body": "Ubuntu doesn't include Flatpak, so add it once:",
         "steps": [
             {"text": "**Install Flatpak** and the plugin that lets GNOME Software use it:",
              "command": "sudo apt install flatpak gnome-software-plugin-flatpak"},
             {"text": "**Add Flathub**, where the shared runtimes come from:",
              "command": "flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo"},
             {"text": "**Restart**, or sign out and back in.", "command": ""},
         ], "command": install},
        {"name": "Debian", "status": "setup", "status_text": "A one-time setup, then it works",
         "body": "Install Flatpak and add Flathub once:",
         "steps": [
             {"text": "**Install Flatpak:**", "command": "sudo apt install flatpak"},
             {"text": "**Add Flathub:**",
              "command": "flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo"},
             {"text": "**Restart**, or sign out and back in.", "command": ""},
         ], "command": install},
        {"name": "Linux Mint", "status": "ready", "status_text": "Works out of the box",
         "body": "Linux Mint ships Flatpak with Flathub ready to use. Install {app_name}:",
         "steps": [], "command": install},
        {"name": "Arch", "status": "setup", "status_text": "A one-time setup, then it works",
         "body": "Install Flatpak, which adds Flathub on its own:",
         "steps": [{"text": "**Install Flatpak:**", "command": "sudo pacman -S flatpak"}],
         "command": install},
    ]


def default_document() -> dict:
    """A new install's site: placeholder text in every section an app is
    likely to want, ready to be rewritten."""
    doc = DOCUMENT.default_value()
    doc["sections"] = [
        _section("top", "hero",
                 title="A short headline about what {app_name} does",
                 subtitle="One or two sentences that tell a visitor why they want it. "
                          "Edit this text, the colors, the icon and every section below in the admin.",
                 buttons=[{"label": "View on GitHub", "url": "{source_url}", "icon": "github", "style": "ghost"}],
                 badges=[{"text": "Free and open source", "color": "green"},
                         {"text": "Updates through your app store", "color": "blue"},
                         {"text": "Flatpak", "color": "yellow"}]),
        _section("features", "features",
                 cards=[dict(card, link_label="", link_url="") for card in [
                     {"icon": "bolt", "color": "purple", "title": "Fast",
                      "body": "Say what makes it quick to start and pleasant to use."},
                     {"icon": "palette", "color": "blue", "title": "Looks at home",
                      "body": "Say how it fits the desktop it runs on."},
                     {"icon": "shield", "color": "green", "title": "Private",
                      "body": "Say what it does, and doesn't do, with the user's data."},
                     {"icon": "refresh", "color": "yellow", "title": "Always up to date",
                      "body": "Updates arrive through Flatpak, like any other app."},
                 ]]),
        _section("screenshots", "gallery", enabled=False),
        _section("why", "band",
                 eyebrow="Why {app_name}", title="A reason to choose it.",
                 lead="Explain in a sentence or two what sets it apart.",
                 items=[{"title": "First reason", "body": "One line about it."},
                        {"title": "Second reason", "body": "One line about it."},
                        {"title": "Third reason", "body": "One line about it."}],
                 stat_value="0", stat_label="a number worth bragging about"),
        _section("about", "text", enabled=False, title="About {app_name}",
                 body="Tell the story behind the app, or what it stands for."),
        _section("install", "install",
                 lead="Install it from this site's Flatpak repository. Updates arrive "
                      "through your app store or `flatpak update`.",
                 requirements=[
                     {"title": "64-bit Linux, Intel/AMD or ARM.", "body": ""},
                     {"title": "For Flatpak installs: Flatpak with Flathub enabled.",
                      "body": "{app_name} runs on a shared runtime from Flathub, so installing it pulls that runtime as well."},
                 ],
                 distros=_distros(),
                 closing=[{"text": "Find a bug or have a feature idea? The best way to reach the project is to open an "
                                   "issue. Please search existing issues first, then include your {app_name} version, "
                                   "your distro and the steps to reproduce.",
                           "buttons": [{"label": "Report an issue on GitHub", "url": "{issues_url}",
                                        "icon": "github", "style": "dark"}]}]),
        _section("beta", "beta",
                 warning="**Beta builds may be buggy and unstable.**\n\n"
                         "These are preview builds for testing: features may change, break or disappear.",
                 command_intro="Prefer the terminal? Install it with:",
                 command="flatpak install --from {beta_flatpakref_url}",
                 after="Find something broken? Please [report it]({issues_url}) and mention the beta version "
                       "you're using from the app's About window, along with your package format, architecture "
                       "and OS version."),
        _section("whats-new", "releases"),
        _section("questions", "faq", enabled=False,
                 items=[{"question": "Is it free?", "answer": "Say how it is licensed."}]),
        _section("thanks", "people", enabled=False),
    ]
    doc["pages"] = [
        {"slug": "privacy", "title": "Privacy Policy", "kind": "text", "published": False, "in_footer": True, "in_nav": False,
         "body": "Say what {app_name} and this site collect, and what they don't."},
        {"slug": "terms", "title": "Terms of Service", "kind": "text", "published": False, "in_footer": True, "in_nav": False,
         "body": "The terms that apply to {app_name} and this site."},
        release_notes_page(),
    ]
    return doc


def new_section(stype: str, existing_ids: set[str]) -> dict:
    """An empty section of a type, with an id not yet used on the page. A
    new beta section shows the install guide's parts too."""
    base = stype if stype != "cta" else "call-to-action"
    sid, n = base, 2
    while sid in existing_ids:
        sid, n = f"{base}-{n}", n + 1
    out = _section(sid, stype)
    if stype == "beta":
        for part in ("requirements", "distros", "closing"):
            out[part]["source"] = "install"
    return out


# ———————————————————————————— Validation ————————————————————————————

URL_RE = re.compile(r"^(https?://[^\s<>\"]+|mailto:[^\s<>\"]+|/[^\s<>\"]*|#[A-Za-z0-9_-]*|\{[a-z_]+\}[^\s<>\"]*)$")


def _check(value, f: F, path: str, errors: list, media_ok) -> Any:
    def err(message):
        errors.append({"path": path, "message": message})
        return f.default_value()

    if f.type == "group":
        if not isinstance(value, dict):
            return err("expected an object")
        out = {}
        for name, sub in f.fields.items():
            out[name] = _check(value[name], sub, f"{path}.{name}", errors, media_ok) if name in value else sub.default_value()
        for extra in set(value) - set(f.fields):
            moved = MOVED.get(f"{path}.{extra}") or (INSTALL_RETIRED.get(extra) if path == "$.install" else None)
            errors.append({"path": f"{path}.{extra}", "message": moved or "not a field here"})
        return out
    if f.type == "list":
        if not isinstance(value, list):
            return err("expected a list")
        if f.max is not None and len(value) > f.max:
            return err(f"at most {f.max} {f.item_label}s")
        return [_check(v, f.item, f"{path}[{i}]", errors, media_ok) for i, v in enumerate(value)]
    if f.type == "bool":
        if not isinstance(value, bool):
            return err("expected true or false")
        return value
    if f.type == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            if isinstance(value, str) and value.strip().lstrip("-").isdigit():
                value = int(value)
            else:
                return err("expected a whole number")
        if not f.min <= value <= f.max:
            return err(f"must be between {f.min} and {f.max}")
        return value
    if not isinstance(value, str):
        return err("expected text")
    value = value.replace("\r\n", "\n")
    if f.type in ("text", "url", "image", "color", "icon", "select", "font"):
        value = value.strip()
    if f.max is not None and len(value) > f.max:
        return err(f"at most {f.max} characters")
    if f.type == "text" and "\n" in value:
        return err("one line only")
    if f.type == "color" and not HEX_RE.match(value):
        return err("a color like #1a2b3c")
    if f.type == "select" and value not in [c[0] for c in f.choices]:
        return err("one of: " + ", ".join(c[0] for c in f.choices))
    if f.type == "url" and value and not URL_RE.match(value):
        return err("a link starting with https://, mailto:, / or #")
    if f.type in ("image", "icon", "font") and value:
        if f.type == "icon" and value in ICONS:
            return value
        if f.type == "font" and value in [c[0] for c in f.choices]:
            return value
        if value.startswith("/media/"):
            if not media_ok(value, f.type):
                return err("no uploaded file has this address")
            return value
        if f.type == "image" and URL_RE.match(value) and value.startswith(("https://", "http://", "/static/")):
            return value
        what = {"icon": "an icon name or an uploaded image", "font": "a built-in font or an uploaded font",
                "image": "an uploaded image (/media/…) or an https:// address"}[f.type]
        return err(f"expected {what}")
    return value


def _check_section(value, path: str, errors: list, media_ok) -> dict | None:
    if not isinstance(value, dict):
        errors.append({"path": path, "message": "expected an object"})
        return None
    stype = value.get("type")
    if stype not in SECTION_TYPES:
        errors.append({"path": f"{path}.type", "message": "one of: " + ", ".join(SECTION_TYPES)})
        return None
    sid = value.get("id")
    if not isinstance(sid, str) or not SLUG_RE.match(sid):
        errors.append({"path": f"{path}.id", "message": "lower-case letters, digits and dashes"})
        return None
    enabled = value.get("enabled", True)
    if not isinstance(enabled, bool):
        errors.append({"path": f"{path}.enabled", "message": "expected true or false"})
        enabled = True
    fields = SECTION_TYPES[stype].fields
    out = {"id": sid, "type": stype, "enabled": enabled}
    for name, f in fields.items():
        out[name] = _check(value[name], f, f"{path}.{name}", errors, media_ok) if name in value else f.default_value()
    for extra in set(value) - set(fields) - {"id", "type", "enabled"}:
        errors.append({"path": f"{path}.{extra}", "message": f"not a field of a {stype} section"})
    return out


def validate(doc: Any, media_ok=lambda url, kind: True) -> dict:
    """A cleaned copy of ``doc``, or ``Invalid`` listing every problem.

    Missing fields take their defaults, so a client may send only what it
    knows about. ``media_ok(url, kind)`` says whether an uploaded file exists.
    """
    errors: list[dict] = []
    if not isinstance(doc, dict):
        raise Invalid([{"path": "$", "message": "expected an object"}])
    if isinstance(doc.get("install"), dict) and any(k in doc["install"] for k in INSTALL_RETIRED):
        doc = {**doc, "install": dict(doc["install"])}
        upgrade_install(doc)
    body = {k: v for k, v in doc.items() if k not in ("sections", "pages")}
    out = _check(body, DOCUMENT, "$", errors, media_ok)
    out.pop("sections", None)
    out.pop("pages", None)
    # The two lists the generic walk can't describe: sections differ by type,
    # and both need ids that are unique.
    sections = doc.get("sections", default_document()["sections"])
    if not isinstance(sections, list):
        errors.append({"path": "$.sections", "message": "expected a list"})
        sections = []
    if len(sections) > DOCUMENT.fields["sections"].max:
        errors.append({"path": "$.sections", "message": "too many sections"})
        sections = []
    out["sections"], seen = [], set()
    for i, s in enumerate(sections):
        clean = _check_section(s, f"$.sections[{i}]", errors, media_ok)
        if clean is None:
            continue
        if clean["id"] in seen:
            errors.append({"path": f"$.sections[{i}].id", "message": f"\"{clean['id']}\" is used twice"})
        seen.add(clean["id"])
        out["sections"].append(clean)
    pages = _check(doc.get("pages", default_document()["pages"]), DOCUMENT.fields["pages"], "$.pages", errors, media_ok)
    slugs = set()
    for i, page in enumerate(pages):
        slug = page["slug"]
        if not SLUG_RE.match(slug):
            errors.append({"path": f"$.pages[{i}].slug", "message": "lower-case letters, digits and dashes"})
        elif slug in RESERVED_SLUGS:
            errors.append({"path": f"$.pages[{i}].slug", "message": f"/{slug} is used by Flatout itself"})
        elif slug in slugs:
            errors.append({"path": f"$.pages[{i}].slug", "message": f"/{slug} is used twice"})
        slugs.add(slug)
    out["pages"] = pages
    guide_slugs = set()
    for i, guide in enumerate(out["docs"]["guides"]):
        slug, where = guide["slug"], f"$.docs.guides[{i}].slug"
        if not SLUG_RE.match(slug):
            errors.append({"path": where, "message": "lower-case letters, digits and dashes"})
        elif slug == "search":
            errors.append({"path": where, "message": "/docs/search is the docs' own search"})
        elif slug in guide_slugs:
            errors.append({"path": where, "message": f"/docs/{slug} is used twice"})
        guide_slugs.add(slug)
    if errors:
        raise Invalid(errors)
    return out


# ———————————————————————————— For the editor and the API ————————————————————————————

def schema_json() -> dict:
    """The whole declaration as JSON: what the editor builds its forms from,
    and what an API client reads to learn the document's shape."""
    from .icons import ICONS as _icons
    return {
        "document": DOCUMENT.to_json(),
        "section_common": {k: f.to_json() for k, f in SECTION_COMMON.items()},
        "section_types": {
            k: {"label": t.label, "description": t.description,
                "fields": {n: f.to_json() for n, f in t.fields.items()}}
            for k, t in SECTION_TYPES.items()
        },
        "icons": {k: {"label": v["label"], "kind": v["kind"], "svg": v["svg"]} for k, v in _icons.items()},
        "placeholders": PLACEHOLDER_HELP,
        "reserved_slugs": sorted(RESERVED_SLUGS),
    }


PLACEHOLDER_HELP = {
    "{app_name}": "The app's name",
    "{app_tagline}": "The tagline",
    "{app_id}": "The Flatpak app ID",
    "{version}": "The newest stable version",
    "{beta_version}": "The newest beta version",
    "{site_url}": "This site's address",
    "{site_host}": "This site's host name",
    "{repo_url}": "The Flatpak repository's address",
    "{remote_name}": "The name flatpak remote-add uses",
    "{flatpakref_url}": "The stable install file",
    "{beta_flatpakref_url}": "The beta install file",
    "{flatpakrepo_url}": "The repository file",
    "{package_name}": "The package dnf and apt install",
    "{rpm_repo_file_url}": "The .repo file that adds the dnf repository",
    "{deb_sources_url}": "The .sources file that adds the apt repository",
    "{source_url}": "The source code link",
    "{issues_url}": "The bug report link",
    "{year}": "The current year",
    "{command}": "In an install dialog tip: that format's install command",
}
