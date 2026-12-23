"""The site's finer controls: how sections lay out and move, the install
dialog's wording, the not-found page, Markdown's alignment and anchors, and
the owner's own CSS. All of it is in the document, so the editor, the API
and the MCP tools reach it like any other field."""
import re

import pytest

from flatout import site_schema


def h(csrf):
    return {"X-CSRF": csrf}


def section(client, csrf, sid, **values):
    resp = client.patch(f"/api/v1/site/sections/{sid}", json=values, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()


def preview(client):
    return client.get("/admin/preview").data.decode()


@pytest.fixture()
def repo_state(monkeypatch):
    """A stable release on two machines, a beta, and an RPM built for
    Intel/AMD only, without a repository on disk."""
    from flatout import releases
    real = releases.public_info

    def build(version):
        return {"version": version, "published_at": "2026-01-01T00:00:00Z", "notes": "",
                "arches": ["x86_64", "aarch64"], "bundles": {"x86_64": False, "aarch64": False},
                "builds": {a: {"version": version, "published_at": "2026-01-01T00:00:00Z", "bundle": False}
                           for a in ("x86_64", "aarch64")},
                "behind": []}

    def info(doc, base):
        out = real(doc, base)
        out["stable"], out["beta"] = build("1.0.0"), build("1.1.0-beta.1")
        out["packages"]["rpm"]["stable"] = {"name": "gnomish", "version": "1.0.0",
                                            "downloads": {"x86_64": base + "/download/gnomish-x86_64.rpm"}}
        out["packages"]["deb"]["stable"] = {"name": "gnomish", "version": "1.0.0",
                                            "downloads": {"amd64": base + "/download/gnomish-amd64.deb"}}
        return out
    monkeypatch.setattr(releases, "public_info", info)


def test_new_fields_leave_a_site_as_it_was(client, csrf, admin):
    """Every control added here defaults to the look a site already had."""
    doc = site_schema.default_document()
    assert site_schema.validate(doc) == doc
    hero = doc["sections"][0]
    assert (hero["tilt"], hero["fade"]) == (False, False)
    page = preview(client)
    assert "data-tilt" not in page and "hero--fade" not in page and "prose__part" not in page


def test_the_hero_screenshot_can_tilt(client, csrf, admin):
    section(client, csrf, "top", tilt=True, screenshot="https://example.com/shot.png",
            announcement={"text": "**New name**, same app.", "link_label": "", "link_url": ""})
    page = preview(client)
    assert '<div class="shot__stage" data-tilt>' in page
    assert 'loading="eager"' in page                     # the first screen's picture isn't deferred
    assert "<strong>New name</strong>, same app." in page


def test_screenshots_in_one_row_by_width_share(client, csrf, admin):
    section(client, csrf, "screenshots", enabled=True, layout="row", joined=True, items=[
        {"image": "https://example.com/a.png", "image_dark": "", "alt": "A", "title": "", "caption": "One",
         "share": 1000},
        {"image": "https://example.com/b.png", "image_dark": "", "alt": "B", "title": "", "caption": "Two",
         "share": 1325},
    ])
    page = preview(client)
    assert 'class="section section--joined"' in page
    assert "grid-template-columns: minmax(0, 1.000fr) minmax(0, 1.325fr)" in page
    assert 'style="--col: 2"' in page
    # Without shares, and without known picture shapes, it falls back to the grid.
    section(client, csrf, "screenshots", items=[
        {"image": "https://example.com/a.png", "image_dark": "", "alt": "A", "title": "", "caption": "", "share": 0},
        {"image": "https://example.com/b.png", "image_dark": "", "alt": "B", "title": "", "caption": "", "share": 0},
    ])
    assert "gallery gallery--2" in preview(client)


def test_a_text_section_s_width_buttons_and_fade(client, csrf, admin):
    section(client, csrf, "about", enabled=True, title="About", lead="Read the [license](/license).",
            body="### First {: .center }\n\nWords.\n\n### Second\n\nMore.", width=640, buttons_at="lead",
            buttons=[{"label": "Source", "url": "https://example.com", "icon": "", "style": "dark"}],
            reveal="headings")
    page = preview(client)
    block = page[page.index('id="about"'):]
    block = block[:block.index("</section>")]
    assert 'style="max-width: 688px"' in block                   # the text's width, plus the padding
    assert '<a href="/license">license</a>' in block               # links in the introduction
    assert block.index('class="actions reveal-me"') < block.index('class="prose"')   # buttons under it
    assert block.count('class="prose__part reveal-me"') == 2      # each heading fades in with its text
    assert '<h3 class="center">First</h3>' in block
    section(client, csrf, "about", reveal="none")
    block = preview(client).split('id="about"')[1].split("</section>")[0]
    assert "reveal-me" not in block


def test_the_beta_section_s_own_layout(client, csrf, admin, repo_state):
    section(client, csrf, "beta", icon="https://example.com/beta.png", show_version=False, tinted=False,
            body="The beta installs beside the app.",
            button_at="text", button_note="Opens in your app store.", command_intro="Or run:",
            command="flatpak install --from {beta_flatpakref_url}", after="Updates arrive by themselves.",
            width=640, reveal="whole")
    page = preview(client)
    block = page[page.index('id="beta"'):]
    block = block[:block.index("</section>")]
    assert 'class="section"' in block and "section--tint" not in block
    assert 'class="beta__icon" src="https://example.com/beta.png" alt="Gnomish beta app icon"' in block
    assert "Beta 1.1.0-beta.1" not in block
    assert block.index('class="prose beta__text') < block.index("Download beta")   # text, then the button
    assert "Opens in your app store." in block and "Or run:" in block
    assert re.search(r'<code id="beta-cmd">flatpak install --from http://localhost/flatpak/\S+-beta\.flatpakref</code>', block)
    assert 'style="max-width: 640px"' in block
    assert block.count("reveal-me") == 2                  # the heading, then everything under it


def test_an_install_guide_tab_laid_out_like_a_handset_page(client, csrf, admin):
    distro = {"name": "Mint", "status": "setup", "status_text": "One step", "body": "Installs as is, or run:",
              "command": "flatpak install x", "command_at": "body", "steps_title": "Remember passwords",
              "steps_intro": "Once:", "note": "Done then.",
              "steps": [{"text": "**Install the keyring**", "command": "sudo apt install seahorse"}]}
    section(client, csrf, "install", distros=[distro], after="", buttons=[], closing=[
        {"text": "Found a bug?", "buttons": [{"label": "Report it", "url": "https://example.com/issues",
                                              "icon": "", "style": "dark"}]},
        {"text": "Like it?", "buttons": [{"label": "Buy a coffee", "url": "https://example.com/coffee",
                                          "icon": "", "style": "coffee"}]},
    ])
    page = preview(client)
    panel = page[page.index('id="install-panel-1"'):]
    order = [panel.index(s) for s in ("Installs as is", "flatpak install x", "Remember passwords", "Once:",
                                      "Install the keyring", "Done then.")]
    assert order == sorted(order)
    order = [page.index(s) for s in ("Found a bug?", "Report it", "Like it?", "Buy a coffee")]
    assert order == sorted(order)


def test_the_footer_can_have_a_wordmark_of_its_own(client, csrf, admin):
    client.patch("/api/v1/site", json={"footer": {"wordmark": "https://example.com/wm.svg",
                                                  "wordmark_dark": "https://example.com/wm-dark.svg"}},
                 headers=h(csrf))
    page = preview(client)
    footer = page[page.index('<footer'):]
    assert 'class="brand__wordmark brand__wordmark--footer" src="https://example.com/wm.svg"' in footer
    assert 'srcset="https://example.com/wm-dark.svg"' in footer
    header = page[:page.index('<footer')]
    assert "wm.svg" not in header                       # the header keeps the name as text


def test_the_footer_lists_other_projects_that_open_in_a_new_tab(client, csrf, admin):
    assert 'data-projects' not in preview(client)       # hidden until a project has a name and a link
    projects = {"label": "More from Hyprlab", "items": [
        {"icon": "https://example.com/feed.svg", "name": "Hyprfeed", "description": "A feed reader.",
         "url": "https://hyprfeed.app"},
        {"name": "Cargo", "url": "https://cargo.example"},
        {"name": "Unlinked", "url": ""},
        {"name": "Sneaky", "url": "javascript:alert(1)"},
    ]}
    resp = client.patch("/api/v1/site", json={"footer": {"projects": projects}}, headers=h(csrf))
    assert resp.status_code == 422                      # a javascript: link is refused
    projects["items"].pop()
    resp = client.patch("/api/v1/site", json={"footer": {"projects": projects}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    footer = preview(client).split("<footer")[1]
    panel = footer[footer.index("data-projects"):footer.index("footer__legal")]
    assert "More from Hyprlab" in panel and 'aria-expanded="false"' in panel
    links = re.findall(r'<a class="project" href="([^"]+)" target="_blank" rel="noopener">', panel)
    assert links == ["https://hyprfeed.app", "https://cargo.example"]
    assert 'src="https://example.com/feed.svg"' in panel and "A feed reader." in panel
    assert 'project__icon--letter" aria-hidden="true">C<' in panel   # no icon: the first letter
    assert "Unlinked" not in panel and "--cols: 2" in panel
    assert "projects__grid--beside" not in panel                     # the icon above the name by default


def test_the_other_projects_can_sit_beside_their_icons(client, csrf, admin):
    items = [{"name": n, "url": f"https://{n}.example"} for n in ("a", "b", "c")]
    resp = client.patch("/api/v1/site", json={"footer": {"projects": {"layout": "beside", "items": items}}},
                        headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    footer = preview(client).split("<footer")[1]
    assert 'class="projects__grid projects__grid--beside" style="--cols: 2"' in footer
    resp = client.patch("/api/v1/site", json={"footer": {"projects": {"layout": "sideways"}}}, headers=h(csrf))
    assert resp.status_code == 422


def test_a_site_from_before_gets_an_empty_list_of_other_projects():
    doc = {"footer": {"tagline": "x"}}
    assert site_schema.add_footer_projects(doc)
    assert doc["footer"]["projects"] == {"label": "More projects", "layout": "stacked", "source": "manual", "items": [],
                                         "home": {"label": "", "url": "", "icon": ""}}
    assert not site_schema.add_footer_projects(doc)


def test_the_small_print_takes_links(client, csrf, admin):
    client.patch("/api/v1/site", json={"footer": {"legal": "© {year} [Hyprlab](https://hyprlab.co) · "
                                                           '<a href="https://example.com/license">AGPLv3</a>'}},
                 headers=h(csrf))
    footer = preview(client).split('class="container footer__legal"')[1]
    assert '<a href="https://hyprlab.co"' in footer and ">Hyprlab</a>" in footer
    assert '<a href="https://example.com/license"' in footer and ">AGPLv3</a>" in footer
    assert "&lt;a" not in footer and "<p><p>" not in footer


def test_the_install_dialog_s_wording(client, csrf, admin, repo_state):
    page = preview(client)
    # The built-in text to start with: no version, a Bazaar tip, nothing above the full download.
    assert "Install via Flatpakref" in page and "Version 1.0.0" not in page
    assert "<summary>Using Bazaar?</summary>" in page and "Update repo bundled" in page
    resp = client.patch("/api/v1/site", json={"install": {
        "show_version": True, "ref_title": "Install file",
        "ref_tips": [{"title": "Using Bazaar?", "text": "Add the repository once:",
                      "command": "flatpak remote-add x {site_url}/x"},
                     {"title": "Prefer the terminal?", "text": "", "command": "{command}"}],
        "bundle_url": "https://github.com/x/y/releases/latest/download/App-{arch}.flatpak",
        "bundle_below": "Built for **{arch_name}**.", "bundle_above": ""}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    page = preview(client)
    assert "Version 1.0.0" in page and "Install file" in page and "Install via Flatpakref" not in page
    assert "<summary>Using Bazaar?</summary>" in page and "flatpak remote-add x http://localhost/x" in page
    # Its tips in order, the second with the install command in place of {command}.
    ref = page[page.index('data-method="ref"'):page.index("</section>", page.index('data-method="ref"'))]
    assert ref.index("Using Bazaar?") < ref.index("Prefer the terminal?")
    assert "flatpak install --from http://localhost/" in ref and "{command}" not in ref
    # The full download from the owner's address, though nothing was uploaded here:
    # a button per machine, named after its file, and one command for either.
    assert 'href="https://github.com/x/y/releases/latest/download/App-x86_64.flatpak"' in page
    assert 'href="https://github.com/x/y/releases/latest/download/App-aarch64.flatpak"' in page
    assert "<span>App-aarch64.flatpak</span>" in page
    assert "curl -LO https://github.com/x/y/releases/latest/download/App-$(uname -m).flatpak\n" \
           "flatpak install ./App-$(uname -m).flatpak" in page
    assert '<strong><span class="dl-arch-name">Intel/AMD or ARM</span></strong>' in page
    # No machine to pick, so nothing is greyed out.
    assert "install-arch" not in page and "data-arches" not in page
    # The RPM: its chips name Intel/AMD alone, and its file has its own button.
    rpm = page[page.index('value="rpm"'):page.index("</label>", page.index('value="rpm"'))]
    assert '<span class="arch-chip" data-arch="x86_64">Intel/AMD</span>' in rpm and 'data-arch="aarch64"' not in rpm
    # The list names the method; its instructions don't repeat the name.
    assert "how__title" not in page
    # The Debian package's amd64 is Flatpak's x86_64, so it is shown as Intel/AMD.
    deb = page[page.index('value="deb"'):page.index("</label>", page.index('value="deb"'))]
    assert '<span class="arch-chip" data-arch="x86_64">Intel/AMD</span>' in deb and "amd64" not in deb
    assert 'class="btn btn--ghost dl-list__btn" href="http://localhost/download/gnomish-x86_64.rpm"' in page


def test_every_format_has_text_above_and_below_its_buttons_and_tips(client, csrf, admin, repo_state):
    install = site_schema.DOCUMENT.fields["install"].fields
    for m in ("ref", "bundle", "repo", "rpm", "deb", "appimage", "files"):
        assert {f"{m}_method", f"{m}_title", f"{m}_above", f"{m}_below", f"{m}_tips"} \
            == {k for k in install if k.startswith(m + "_")} - {"bundle_url"}
    resp = client.patch("/api/v1/site", json={"install": {
        "bundle_url": "https://example.org/App-{arch}.flatpak",
        "bundle_above": "Before the files.", "bundle_below": "After the files.",
        "bundle_tips": [{"title": "One", "text": "First tip.", "command": ""},
                        {"title": "Two", "text": "", "command": "echo two"},
                        {"title": "", "text": "No title, so not shown.", "command": ""}]}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    page = preview(client)
    bundle = page[page.index('data-method="bundle"'):page.index("</section>", page.index('data-method="bundle"'))]
    assert bundle.index("Before the files.") < bundle.index("dl-list__btn") < bundle.index("After the files.") \
        < bundle.index("<summary>One</summary>") < bundle.index("<summary>Two</summary>")
    assert "echo two" in bundle and "No title" not in bundle and "Prefer the terminal?" not in bundle
    # An old field is refused with the one that took its place.
    resp = client.patch("/api/v1/site", json={"install": {"bundle_after": "x"}}, headers=h(csrf))
    assert resp.status_code == 422 and "now install.bundle_below" in resp.get_json()["error"]


def test_an_install_dialog_from_before_the_shared_fields_keeps_its_text():
    doc = site_schema.default_document()
    install = doc["install"]
    for m in ("ref", "bundle", "repo", "rpm", "deb", "appimage", "files"):
        for part in ("above", "below", "tips"):
            install.pop(f"{m}_{part}")
    install.pop("files_title")
    for field in [k for k in install if k.startswith(("snap_", "macos_", "windows_"))]:   # formats added since
        install.pop(field)
    install.update({
        "show_arch_picker": True, "ref_desc": "", "ref_button": "Get it", "ref_after": "Open it.",
        "ref_tip_title": "Using Bazaar?", "ref_tip_text": "Add it once:", "ref_tip_command": "flatpak remote-add x",
        "ref_terminal_intro": "", "ref_terminal_after": "",
        "bundle_desc": "Under the files.", "bundle_after": "", "bundle_button": "x",
        "bundle_terminal_intro": "Or:", "bundle_terminal_after": "",
        "repo_desc": "For app stores.", "repo_lead": "Add it:",
        "rpm_desc": "", "rpm_lead": "Once:", "rpm_after": "Fedora.", "rpm_files_title": "Prefer a download?",
        "rpm_files_text": "", "rpm_files_button": "x",
        "deb_desc": "", "deb_lead": "", "deb_after": "", "deb_files_title": "", "deb_files_text": "As a file.",
        "deb_files_button": "x", "appimage_desc": "One file.", "appimage_after": "", "appimage_terminal": "chmod +x it.",
    })
    legacy = dict(install)
    assert site_schema.upgrade_install(doc)
    clean = site_schema.validate(doc)["install"]
    assert clean["ref_above"] == "" and clean["ref_below"] == "Open it."
    assert clean["ref_tips"] == [{"title": "Using Bazaar?", "text": "Add it once:", "command": "flatpak remote-add x"},
                                 {"title": "Prefer the terminal?", "text": "", "command": "{command}"}]
    assert clean["bundle_above"] == "" and clean["bundle_below"] == "Under the files."
    assert clean["bundle_tips"] == [{"title": "Prefer the terminal?", "text": "Or:", "command": "{command}"}]
    assert clean["repo_above"] == "For app stores.\n\nAdd it:"
    assert clean["rpm_above"] == "Once:" and clean["rpm_below"] == "Fedora."
    assert clean["deb_below"] == "As a file."
    assert clean["appimage_above"] == "One file."
    assert clean["appimage_tips"] == [{"title": "Prefer the terminal?", "text": "chmod +x it.", "command": ""}]
    assert not site_schema.upgrade_install(clean)          # once only
    # A whole document in the old shape validates as the new one, as a PUT
    # from a client that saved it before.
    old = site_schema.default_document()
    old["install"] = legacy
    assert "bundle_desc" in old["install"] and "bundle_below" not in old["install"]
    assert site_schema.validate(old)["install"]["bundle_below"] == "Under the files."


def test_the_install_dialog_s_fields_fold_by_format():
    """The editor shows each format's fields behind a fold of its own, named
    as the site names that format; the dialog's own settings stay out of them."""
    install = site_schema.schema_json()["document"]["fields"]["install"]
    folds = {f["key"]: f for f in install["folds"]}
    assert list(folds) == ["ref", "bundle", "repo", "rpm", "deb", "snap", "appimage", "macos", "windows", "files"]
    assert all(f["title_field"] == k + "_title" for k, f in folds.items())
    assert folds["bundle"]["fields"] == ["bundle_method", "bundle_title", "bundle_url", "bundle_above",
                                         "bundle_below", "bundle_tips"]
    folded = [n for f in install["folds"] for n in f["fields"]]
    assert len(folded) == len(set(folded))
    assert set(install["fields"]) - set(folded) == {"title", "flatpak_setup_url", "footer", "show_version"}


def test_a_site_saved_before_the_wording_fields_gets_the_built_in_text(app, client, csrf, admin, repo_state):
    from flatout import site
    from flatout.models import SiteDocument, db
    with app.app_context():
        doc = site.get("draft")
        wording = [k for k in doc["install"] if k.startswith(("ref_", "bundle_", "repo_", "rpm_", "deb_"))
                   and not k.endswith("_method")] + ["show_version"]
        for key in wording:
            del doc["install"][key]
        del doc["not_found"]
        row = db.session.get(SiteDocument, "draft")
        import json
        row.data = json.dumps(doc)
        db.session.commit()
    page = preview(client)
    assert "Install via Flatpakref" in page and "Update repo bundled" in page and "Version 1.0.0" not in page
    assert "<summary>Using Bazaar?</summary>" in page and "<summary>Prefer the terminal?</summary>" in page


def test_the_not_found_page_s_wording(app, client, csrf, admin):
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    client.patch("/api/v1/site/status", json={"status": "published"}, headers=h(csrf))
    visitor = app.test_client()
    page = visitor.get("/no-such-page")
    assert page.status_code == 404 and b"It may have been moved or never existed." in page.data
    client.patch("/api/v1/site", json={"not_found": {"title": "Lost in the mail", "message": "Not here.",
                                                     "button": "Back to home"}}, headers=h(csrf))
    client.post("/api/v1/site/publish", json={}, headers=h(csrf))
    page = visitor.get("/no-such-page").data.decode()
    assert "Lost in the mail" in page and "Not here." in page and "Back to home" in page


def test_markdown_may_align_a_block_and_name_a_heading_only():
    from flatout.sanitize import sanitize_html
    import markdown
    html = markdown.markdown("## Counts {#install-counts}\n\nA date.\n{: .note }\n\nOdd.\n{: .x }\n\n"
                             "### Bad {#Bad\" onmouseover=x}", extensions=["extra"])
    clean = sanitize_html(html, site=True)
    assert '<h2 id="install-counts">Counts</h2>' in clean and '<p class="note">A date.</p>' in clean
    assert 'class="x"' not in clean and "onmouseover" not in clean and 'id="Bad' not in clean
    # Foreign HTML (release notes) keeps none of it.
    assert "id=" not in sanitize_html(html) and "class=" not in sanitize_html(html)


def test_the_owner_s_css_comes_last_and_cannot_close_its_element(client, csrf, admin):
    resp = client.patch("/api/v1/site", json={"theme": {
        "custom_css": ".hero { color: red; }</style><script>alert(1)</script>"}}, headers=h(csrf))
    assert resp.status_code == 200
    page = preview(client)
    style = page[page.index('<style id="site-theme">'):page.index("</style>", page.index('<style id="site-theme">'))]
    assert style.rstrip().endswith(".hero { color: red; }<\\/style><script>alert(1)<\\/script>")
    assert "<script>alert(1)</script>" not in page


def test_the_chosen_install_option_has_a_color_of_its_own(client, csrf, admin):
    doc = client.get("/api/v1/site").get_json()["document"]
    assert (doc["theme"]["light"]["chosen"], doc["theme"]["dark"]["chosen"]) == ("#dee8ff", "#242559")
    resp = client.patch("/api/v1/site", json={"theme": {"light": {"chosen": "#ffe2c8"}}}, headers={"X-CSRF": csrf})
    assert resp.status_code == 200, resp.get_json()
    page = client.get("/admin/preview").data.decode()
    assert "--chosen: #ffe2c8;" in page and "--chosen: #242559;" in page
    bad = client.patch("/api/v1/site", json={"theme": {"dark": {"chosen": "orange"}}}, headers={"X-CSRF": csrf})
    assert bad.status_code == 422 and any("chosen" in e["path"] for e in bad.get_json()["errors"])


def test_an_older_site_keeps_the_chosen_shade_it_showed(app, client, csrf, admin):
    import json as _json
    from flatout import _migrate
    from flatout.models import SiteDocument, db
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = _json.loads(row.data)
            for mode in ("light", "dark"):
                doc["theme"][mode].pop("chosen")
            doc["theme"]["light"].update(accent="#e66100", surface="#ffffff")
            row.data = _json.dumps(doc)
        db.session.commit()
        _migrate(app)
        _migrate(app)
        for row in SiteDocument.query.all():
            theme = _json.loads(row.data)["theme"]
            # 13% of the orange accent over white, as the stylesheet mixed it; dark from its own colors.
            assert theme["light"]["chosen"] == "#fceade"
            assert theme["dark"]["chosen"] == "#242559"


def test_a_restored_revision_keeps_its_chosen_shade(app):
    from flatout import site_schema
    doc = site_schema.default_document()
    for mode in ("light", "dark"):
        doc["theme"][mode].pop("chosen")
    doc["theme"]["dark"]["accent"] = "#ff7800"
    assert site_schema.add_chosen_color(doc)
    assert doc["theme"]["dark"]["chosen"] == site_schema.chosen_color("#ff7800", doc["theme"]["dark"]["surface"])
    assert not site_schema.add_chosen_color(doc)


def test_hover_has_a_color_apart_from_panels(app, client, csrf, admin):
    import json as _json
    from flatout import _migrate
    from flatout.models import SiteDocument, db
    theme = client.get("/api/v1/site").get_json()["document"]["theme"]
    assert (theme["light"]["hover"], theme["dark"]["hover"]) == ("#eef3ff", "#15123a")
    schema = site_schema.schema_json()["document"]["fields"]["theme"]["fields"]
    assert (schema["light"]["label"], schema["dark"]["label"]) == ("Light colors", "Dark colors")
    assert schema["light"]["fields"]["background_alt"]["label"] == "Panels"
    resp = client.patch("/api/v1/site", json={"theme": {"dark": {"hover": "#30305a"}}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    page = client.get("/admin/preview").data.decode()
    assert "--hover: #30305a;" in page and "--bg-tint: #15123a;" in page
    # A site from before: its hover stays its panels color, once.
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = _json.loads(row.data)
            for mode in ("light", "dark"):
                doc["theme"][mode].pop("hover")
            doc["theme"]["light"]["background_alt"] = "#f0e6dd"
            row.data = _json.dumps(doc)
        db.session.commit()
        _migrate(app)
        _migrate(app)
        for row in SiteDocument.query.all():
            theme = _json.loads(row.data)["theme"]
            assert (theme["light"]["hover"], theme["dark"]["hover"]) == ("#f0e6dd", theme["dark"]["background_alt"])
    doc = site_schema.default_document()
    doc["theme"]["light"].pop("hover")
    assert site_schema.add_hover_color(doc) and doc["theme"]["light"]["hover"] == doc["theme"]["light"]["background_alt"]
    assert not site_schema.add_hover_color(doc)


def test_the_card_hover_border_has_a_color_of_its_own(app, client, csrf, admin):
    import json as _json
    from flatout import _migrate
    from flatout.models import SiteDocument, db
    theme = client.get("/api/v1/site").get_json()["document"]["theme"]
    # The defaults are the shades the old mix gave: 22% of the accent over the borders.
    for mode in ("light", "dark"):
        assert theme[mode]["card_hover"] == site_schema.mix_colors(theme[mode]["accent"], theme[mode]["border"], .22)
    resp = client.patch("/api/v1/site", json={"theme": {"light": {"card_hover": "#ff8800"}}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    assert "--card-hover-line: #ff8800;" in client.get("/admin/preview").data.decode()
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = _json.loads(row.data)
            for mode in ("light", "dark"):
                doc["theme"][mode].pop("card_hover")
            doc["theme"]["dark"].update(accent="#ff9a3c", border="#3a3448")
            row.data = _json.dumps(doc)
        db.session.commit()
        _migrate(app)
        _migrate(app)
        for row in SiteDocument.query.all():
            assert _json.loads(row.data)["theme"]["dark"]["card_hover"] == \
                site_schema.mix_colors("#ff9a3c", "#3a3448", .22)
    doc = site_schema.default_document()
    doc["theme"]["light"].pop("card_hover")
    assert site_schema.add_card_hover_color(doc) and not site_schema.add_card_hover_color(doc)



def test_buttons_and_the_hero_pill_have_settings(app, client, csrf, admin):
    import json as _json
    from flatout import _migrate
    from flatout.models import SiteDocument, db
    theme = client.get("/api/v1/site").get_json()["document"]["theme"]
    # The defaults are the old look: secondary buttons in the surface, text and
    # border colors; the hero's buttons following the hero.
    for mode in ("light", "dark"):
        t = theme[mode]
        assert (t["secondary"], t["secondary_text"], t["secondary_border"]) == (t["surface"], t["text"], t["border"])
        assert t["hero_buttons_own"] is False and t["hero_pill"] == t["hero_text"] and t["hero_pill_opacity"] == 16
    page = client.get("/admin/preview").data.decode()
    assert "--hero-btn: var(--hero-ink);" in page and "--hero-primary: var(--button);" in page

    resp = client.patch("/api/v1/site", json={"theme": {"dark": {
        "secondary_opacity": 0, "secondary_shadow": "none",
        "hero_buttons_own": True, "hero_primary": "#222222", "hero_primary_text": "#fafafa",
        "hero_button": "#fff7cc", "hero_button_opacity": 95, "hero_button_text": "#111111",
        "hero_button_border_opacity": 0, "hero_button_shadow": "strong",
        "hero_pill": "#000000", "hero_pill_opacity": 8}}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    page = client.get("/admin/preview").data.decode()
    light, dark = page.split(':root[data-theme="dark"] {', 1)
    dark = dark.split("}", 1)[0]
    for part in ("--secondary-alpha: 0%;", "--secondary-shadow: none;", "--hero-primary: #222222;",
                 "--hero-primary-ink: #fafafa;", "--hero-btn: #fff7cc;", "--hero-btn-ink: #111111;",
                 "--hero-btn-alpha: 95%;", "--hero-btn-alpha-hover: 100%;", "--hero-btn-line-alpha: 0%;",
                 "--hero-btn-shadow: var(--shadow-md);", "--hero-btn-shadow-hover: var(--shadow-lg);",
                 "--hero-pill: #000000;", "--hero-pill-alpha: 8%;"):
        assert part in dark, part
    # Light still follows the hero: the switch is each mode's own.
    assert "--hero-btn: var(--hero-ink);" in light and "--secondary-shadow: var(--shadow-sm);" in light
    resp = client.patch("/api/v1/site", json={"theme": {"light": {"hero_button_opacity": 101}}}, headers=h(csrf))
    assert resp.status_code == 422

    # A site from before keeps the look it had, from its own colors.
    new = [k for k in site_schema.LIGHT if k.startswith(("secondary", "hero_primary", "hero_button", "hero_pill"))]
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = _json.loads(row.data)
            for mode in ("light", "dark"):
                for key in new:
                    doc["theme"][mode].pop(key)
            doc["theme"]["light"].update(hero_text="#241a34", surface="#fdfdf0", button="#f7e01d")
            row.data = _json.dumps(doc)
        db.session.commit()
        _migrate(app)
        _migrate(app)
        for row in SiteDocument.query.all():
            light = _json.loads(row.data)["theme"]["light"]
            assert (light["hero_button"], light["hero_button_border"], light["hero_pill"]) == ("#241a34",) * 3
            assert (light["secondary"], light["hero_primary"], light["hero_buttons_own"]) == ("#fdfdf0", "#f7e01d", False)
            assert light["hero_button_opacity"] == 12
    doc = site_schema.default_document()
    doc["theme"]["dark"].pop("secondary")
    assert site_schema.add_button_controls(doc) and not site_schema.add_button_controls(doc)


def test_a_button_shadow_can_be_set_measure_by_measure(app, client, csrf, admin):
    resp = client.patch("/api/v1/site", json={"theme": {"light": {
        "secondary_shadow": "custom", "secondary_shadow_x": -2, "secondary_shadow_y": 4,
        "secondary_shadow_blur": 12, "secondary_shadow_spread": 1, "secondary_shadow_color": "#102030",
        "secondary_shadow_opacity": 25, "secondary_shadow_hover_y": 14, "secondary_shadow_hover_opacity": 40,
        "hero_buttons_own": True, "hero_button_shadow": "custom", "hero_button_shadow_blur": 0}}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    light = client.get("/admin/preview").data.decode().split(':root[data-theme="dark"]', 1)[0]
    assert "--secondary-shadow: -2px 4px 12px 1px color-mix(in srgb, #102030 25%, transparent);" in light
    assert "--secondary-shadow-hover: 0px 14px 30px 0px color-mix(in srgb, #241a34 40%, transparent);" in light
    assert "--hero-btn-shadow: 0px 3px 0px 0px color-mix(in srgb, #241a34 8%, transparent);" in light
    # A measure out of range is refused, with its path.
    resp = client.patch("/api/v1/site", json={"theme": {"light": {"secondary_shadow_blur": 500}}}, headers=h(csrf))
    assert resp.status_code == 422
    assert any(e["path"].endswith("secondary_shadow_blur") for e in resp.get_json()["errors"])


def test_the_announcement_pill_has_text_and_border_colors(app, client, csrf, admin):
    import json as _json
    from flatout import _migrate
    from flatout.models import SiteDocument, db
    theme = client.get("/api/v1/site").get_json()["document"]["theme"]
    assert all(theme[m]["hero_pill_text"] == theme[m]["hero_text"] for m in ("light", "dark"))
    assert all(theme[m]["hero_pill_border_opacity"] == 0 for m in ("light", "dark"))
    resp = client.patch("/api/v1/site", json={"theme": {"light": {
        "hero_pill_text": "#123456", "hero_pill_border": "#abcdef", "hero_pill_border_opacity": 60,
        "hero_pill_border_width": 2}}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    page = client.get("/admin/preview").data.decode()
    for part in ("--hero-pill-ink: #123456;", "--hero-pill-line: #abcdef;", "--hero-pill-line-alpha: 60%;",
                 "--hero-pill-line-width: 2px;"):
        assert part in page, part
    # A site that took 2.14.0's button settings keeps its pill text: the hero's.
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = _json.loads(row.data)
            for mode in ("light", "dark"):
                doc["theme"][mode].pop("hero_pill_text")
                doc["theme"][mode].pop("hero_pill_border")
            doc["theme"]["light"]["hero_text"] = "#241a34"
            row.data = _json.dumps(doc)
        db.session.commit()
        _migrate(app)
        _migrate(app)
        for row in SiteDocument.query.all():
            light = _json.loads(row.data)["theme"]["light"]
            assert (light["hero_pill_text"], light["hero_pill_border"]) == ("#241a34", "#241a34")
    doc = site_schema.default_document()
    doc["theme"]["dark"].pop("hero_pill_text")
    assert site_schema.add_pill_colors(doc) and not site_schema.add_pill_colors(doc)


def test_the_badge_icon_has_colors_of_its_own(app, client, csrf, admin):
    import json as _json
    from flatout import _migrate
    from flatout.models import SiteDocument, db
    theme = client.get("/api/v1/site").get_json()["document"]["theme"]
    # The defaults are the old look: the accent, shaded, with its text color.
    for mode in ("light", "dark"):
        t = theme[mode]
        assert (t["badge"], t["badge_text"], t["badge_gradient"]) == (t["accent"], t["accent_text"], True)
    resp = client.patch("/api/v1/site", json={"theme": {"dark": {
        "badge": "#f7e01d", "badge_text": "#222222", "badge_gradient": False}}}, headers=h(csrf))
    assert resp.status_code == 200, resp.get_json()
    page = client.get("/admin/preview").data.decode()
    light, dark = page.split(':root[data-theme="dark"] {', 1)
    dark = dark.split("}", 1)[0]
    assert "--badge: #f7e01d;" in dark and "--badge-ink: #222222;" in dark and "--badge-fill: var(--badge);" in dark
    assert "--badge-fill: linear-gradient(160deg, color-mix(in srgb, var(--badge) 70%, white), var(--badge));" in light
    # A site from before keeps its accent's look.
    with app.app_context():
        for row in SiteDocument.query.all():
            doc = _json.loads(row.data)
            for mode in ("light", "dark"):
                for key in ("badge", "badge_gradient", "badge_text"):
                    doc["theme"][mode].pop(key)
            doc["theme"]["light"].update(accent="#123456", accent_text="#fefefe")
            row.data = _json.dumps(doc)
        db.session.commit()
        _migrate(app)
        _migrate(app)
        for row in SiteDocument.query.all():
            light = _json.loads(row.data)["theme"]["light"]
            assert (light["badge"], light["badge_text"], light["badge_gradient"]) == ("#123456", "#fefefe", True)
    doc = site_schema.default_document()
    doc["theme"]["dark"].pop("badge")
    assert site_schema.add_badge_colors(doc) and not site_schema.add_badge_colors(doc)


def test_a_text_section_badge_can_have_its_own_look(app, client, csrf, admin):
    doc = client.get("/api/v1/site").get_json()["document"]
    doc["sections"].append({"id": "open", "type": "text", "icon": "github", "title": "Free and open source"})
    assert client.put("/api/v1/site", json=doc, headers=h(csrf)).status_code == 200
    doc = client.get("/api/v1/site").get_json()["document"]
    sec = next(s for s in doc["sections"] if s["id"] == "open")
    # Off by default: the theme's badge, as before.
    assert sec["badge"]["own"] is False
    page = client.get("/admin/preview").data.decode()
    assert '<div class="badge-icon reveal-me">' in page
    sec["badge"].update(own=True, box="#ffffff", box_dark="#212830", box_opacity=90, gradient=False,
                        icon="#212830", icon_dark="#f7df1e", border_opacity=40, border_width=2,
                        shadow="none", radius=20, size=96)
    assert client.put("/api/v1/site", json=doc, headers=h(csrf)).status_code == 200
    page = client.get("/admin/preview").data.decode()
    assert 'class="badge-icon badge-icon--own badge-icon--shadow-none reveal-me"' in page
    for part in ("--bl: #ffffff;", "--bd: #212830;", "--ba: 90%;", "--il: #212830;", "--id: #f7df1e;",
                 "--la: 40%;", "--lw: 2px;", "--br: 20px;", "--bz: 96px"):
        assert part in page, part
    # A value out of range is refused, with its path.
    sec["badge"]["size"] = 400
    resp = client.put("/api/v1/site", json=doc, headers=h(csrf))
    assert resp.status_code == 422
    assert any(e["path"].endswith(".badge.size") for e in resp.get_json()["errors"])
    assert site_schema.SECTION_TYPES["text"].fields["badge"].to_json()["switch"] == "own"


def test_a_text_section_stored_before_the_badge_look_still_renders(app, client, csrf, admin):
    import json as _json
    from flatout.models import SiteDocument, db
    doc = client.get("/api/v1/site").get_json()["document"]
    doc["sections"].append({"id": "open", "type": "text", "icon": "github", "title": "Free and open source"})
    assert client.put("/api/v1/site", json=doc, headers=h(csrf)).status_code == 200
    with app.app_context():
        row = db.session.get(SiteDocument, "draft")
        stored = _json.loads(row.data)
        for sec in stored["sections"]:
            sec.pop("badge", None)
        row.data = _json.dumps(stored)
        db.session.commit()
    resp = client.get("/admin/preview")
    assert resp.status_code == 200 and '<div class="badge-icon reveal-me">' in resp.data.decode()


def test_the_beta_section_shows_the_install_guide_s_parts(client, csrf, admin, repo_state):
    def beta_block():
        page = preview(client)
        block = page[page.index('id="beta"'):]
        return block[:block.index("</section>")]
    section(client, csrf, "install", requirements_title="Before you start",
            requirements=[{"title": "64-bit Linux", "body": "Any distribution."}], requirements_note="A *note*",
            closing=[{"text": "Found a bug?", "buttons": [{"label": "Report it", "url": "https://example.com/issues",
                                                          "icon": "github", "style": "ghost"}]}])
    # A beta section from before shows none of them.
    block = beta_block()
    assert "reqs" not in block and "oscompat" not in block and "Found a bug?" not in block
    # The install guide's: one copy for both.
    section(client, csrf, "beta", show_icon=True, requirements={"source": "install"},
            distros={"source": "install"}, closing={"source": "install"})
    block = beta_block()
    assert 'class="beta__icon" src="' in block
    assert "Before you start" in block and "64-bit Linux" in block and "<em>note</em>" in block
    assert 'class="oscompat reveal-me" data-tabs' in block and 'id="beta-tab-1"' in block
    assert "Found a bug?" in block and "https://example.com/issues" in block
    # Its own, and one part hidden.
    section(client, csrf, "beta", requirements={"source": "own", "title": "Beta needs",
                                                "items": [{"title": "A recent kernel", "body": ""}]},
            distros={"source": "off"}, closing={"source": "own", "after": "Beta feedback welcome."})
    block = beta_block()
    assert "Beta needs" in block and "A recent kernel" in block and "64-bit Linux" not in block
    assert "oscompat" not in block
    assert "Beta feedback welcome." in block and "Found a bug?" not in block
    # The install guide itself is unchanged by any of it.
    page = preview(client)
    guide = page[page.index('id="install"'):]
    assert "Before you start" in guide[:guide.index("</section>")]


def test_a_new_beta_section_starts_with_the_install_guide_s_parts():
    sec = site_schema.new_section("beta", set())
    assert [sec[p]["source"] for p in ("requirements", "distros", "closing")] == ["install"] * 3
    assert site_schema.SECTION_TYPES["beta"].fields["requirements"].to_json()["switch_on"] == "own"
