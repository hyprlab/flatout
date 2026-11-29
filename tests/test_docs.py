"""The documentation (docs.py), the Docker section and the hero's
background and layout."""
import json
import re

import pytest

from flatout import docs, site_schema
from flatout.sanitize import sanitize_html


def h(csrf):
    return {"X-CSRF": csrf}


GUIDE = """Intro paragraph.

## Before you begin

Text with `code`.

```yaml
services:
  app:
    image: "hyprlab/flatout:2"  # pinned
```

!!! tip "Good to know"
    Callouts work.

## Before you begin

### 1. Install it

<div class="x"><script>alert(1)</script>kept</div>
"""


def with_docs(client, csrf, guides, enabled=True, publish=True, **conf):
    body = {"docs": {"enabled": enabled, "categories": [{"name": "Getting started"}, {"name": "Running"}],
                     "guides": guides, **conf}}
    resp = client.patch("/api/v1/site", json=body, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    if publish:
        client.post("/api/v1/site/publish", json={"note": "docs"}, headers=h(csrf))


def guide(slug, title, category="Getting started", body=GUIDE, **extra):
    return {"slug": slug, "title": title, "category": category, "icon": "rocket",
            "summary": f"About {title}.", "body": body, **extra}


def test_a_new_site_has_its_docs_off_and_empty():
    doc = site_schema.default_document()
    assert doc["docs"]["enabled"] is False and doc["docs"]["guides"] == []
    assert "docs" in site_schema.RESERVED_SLUGS


def test_an_older_site_gets_the_docs_part_once():
    doc = site_schema.default_document()
    del doc["docs"]
    assert site_schema.add_docs(doc) and doc["docs"]["guides"] == []
    assert not site_schema.add_docs(doc)


def test_guide_addresses_are_checked():
    doc = site_schema.default_document()
    doc["docs"]["guides"] = [guide("Bad Slug", "A"), guide("ok", "B"), guide("ok", "C"), guide("search", "D")]
    with pytest.raises(site_schema.Invalid) as err:
        site_schema.validate(doc)
    messages = {e["path"]: e["message"] for e in err.value.errors}
    assert messages["$.docs.guides[0].slug"] == "lower-case letters, digits and dashes"
    assert "used twice" in messages["$.docs.guides[2].slug"]
    assert "search" in messages["$.docs.guides[3].slug"]


def test_docs_are_not_there_until_published(client, csrf, admin):
    with_docs(client, csrf, [guide("start", "Quick start")], enabled=False)
    assert client.get("/docs").status_code == 404
    assert client.get("/docs/start").status_code == 404
    assert b"Quick start" in client.get("/admin/preview/docs").data


def test_the_index_lists_guides_by_category_in_order(client, csrf, admin):
    with_docs(client, csrf, [guide("ops", "Backups", "Running"), guide("start", "Quick start"),
                             guide("misc", "Odds and ends", "Other")])
    page = client.get("/docs").get_data(as_text=True)
    assert page.index("Getting started") < page.index("Running") < page.index("Other")
    assert page.index("Quick start") < page.index("Backups") < page.index("Odds and ends")
    assert 'href="/docs"' in client.get("/").get_data(as_text=True)   # the header link


def test_a_guide_has_anchors_an_outline_and_safe_html(client, csrf, admin):
    with_docs(client, csrf, [guide("start", "Quick start"), guide("next", "Next one")])
    page = client.get("/docs/start").get_data(as_text=True)
    assert '<h2 id="before-you-begin">' in page and '<h2 id="before-you-begin-2">' in page
    assert '<h3 id="s-1-install-it">' in page
    assert 'href="#before-you-begin" data-toc-link' in page
    assert '<code class="language-yaml">' in page
    assert re.search(r'<blockquote class="tip">\s*<p class="callout-title">Good to know</p>', page)
    assert "<script>" not in page.split("</main>")[0] and "kept" in page
    assert "<div" not in page.split('class="prose docs-prose">')[1].split("</article>")[0]
    assert "Next one" in page.split('class="docs-pager"')[1]
    assert "1 min read" in page


def test_unpublished_guides_show_only_in_the_preview(client, csrf, admin):
    with_docs(client, csrf, [guide("start", "Quick start"), guide("draft", "Half done", published=False)])
    assert client.get("/docs/draft").status_code == 404
    assert b"Half done" not in client.get("/docs").data
    assert b"not published" in client.get("/admin/preview/docs/draft").data


def test_search_has_every_published_guide_and_its_headings(client, csrf, admin):
    with_docs(client, csrf, [guide("start", "Quick start"), guide("draft", "Half done", published=False)])
    index = client.get("/docs/search.json").get_json()
    assert [i["url"] for i in index] == ["/docs/start"]
    assert {"id": "before-you-begin", "text": "Before you begin"} in index[0]["headings"]
    assert "Callouts work" in index[0]["text"] and "#" not in index[0]["text"][:40]
    preview = client.get("/admin/preview/docs/search.json").get_json()
    assert [i["url"] for i in preview] == ["/admin/preview/docs/start", "/admin/preview/docs/draft"]


def test_the_sitemap_lists_the_guides(client, csrf, admin):
    with_docs(client, csrf, [guide("start", "Quick start")])
    assert b"/docs/start</loc>" in client.get("/sitemap.xml").data


def test_the_docs_follow_the_site_status(app, client, csrf, admin):
    with_docs(client, csrf, [guide("start", "Quick start")])
    assert client.patch("/api/v1/site/status", json={"status": "maintenance"}, headers=h(csrf)).status_code == 200
    visitor = app.test_client()
    assert visitor.get("/docs/start").status_code == 503


def test_the_editor_has_a_docs_page(client, admin):
    page = client.get("/admin/docs").get_data(as_text=True)
    assert 'data-scope="docs"' in page and 'href="/admin/docs"' in page


def test_slugs_fit_the_sanitizers_rule():
    assert docs.slugify("1. Install it!") == "s-1-install-it"
    assert docs.slugify("") == "section"
    assert docs.slugify("Ünïcode only") == "n-code-only"
    assert len(docs.slugify("x" * 80)) == 48


def test_only_language_classes_survive_on_code():
    html = '<pre><code class="language-yaml">a</code></pre><code class="evil">b</code>'
    out = sanitize_html(html, site=True)
    assert '<code class="language-yaml">' in out and 'class="evil"' not in out
    assert 'class="language-yaml"' not in sanitize_html(html)


def test_the_docker_section_shows_images_and_code(client, csrf, admin):
    section = {"type": "docker", "id": "docker", "title": "Run it with Docker",
               "images": [{"name": "hyprlab/flatout", "title": "The server", "body": "One container.",
                           "tags": "latest, 2 beta", "url": "https://hub.docker.com/r/hyprlab/flatout"}],
               "code": "services:\n  flatout:\n    image: hyprlab/flatout:2\n"}
    resp = client.post("/api/v1/site/sections", json={"type": "docker", "values": section}, headers=h(csrf))
    assert resp.status_code in (200, 201), resp.get_json()
    page = client.get("/admin/preview").get_data(as_text=True)
    assert "hyprlab/flatout" in page and page.count("docker-image__tag") == 3
    assert 'data-copy="#docker-code"' in page and 'class="language-yaml"' in page


def test_the_hero_can_glow_and_sit_beside_its_screenshot(client, csrf, admin):
    doc = client.get("/api/v1/site?version=draft").get_json()["document"]
    hero = doc["sections"][0]
    hero.update(background="gradient", layout="side", title="Private *and* yours")
    hero["screenshot"] = ""
    client.put("/api/v1/site", data=json.dumps(doc), content_type="application/json", headers=h(csrf))
    page = client.get("/admin/preview").get_data(as_text=True)
    assert "hero--gradient" in page and "nav--clear" in page
    assert "hero--side" not in page   # beside needs a screenshot
    assert "Private <em>and</em> yours" in page
