# Documentation

Installing, configuring and running Flatout.

## Installing

Flatout runs as one Docker container with all its data in one volume: the
database, uploaded images and fonts, the Flatpak repository, its signing key
and the uploaded bundles.

```sh
mkdir flatout && cd flatout
curl -O https://raw.githubusercontent.com/hyprlab/flatout/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/hyprlab/flatout/main/.env.example
docker compose up -d
```

Open `http://<host>:8102`. The first visit opens the setup wizard, which
creates your account and names your app. There is no default account or
password. The admin is at `/admin`; the homepage is at `/`.

From a clone of the repository, `docker compose up -d --build` builds the
image from source instead: `docker-compose.override.yml` is picked up
automatically. Make the `.env` with `cp .env.example .env`.

### The .env file

Docker Compose reads a file named `.env` in the same folder as
`docker-compose.yml` and puts its values into the `${...}` placeholders of
the compose file, which hands them to the container. The second `curl` above
saves Flatout's `.env.example` as that file: every setting, commented, with
its default. Every setting is optional, so the file can stay as it comes, be
empty or not exist at all.

The format:

- One setting per line, `NAME=value`, with no spaces around the `=`.
- Values need no quotes. An empty value (`SECRET_KEY=`) means the default.
- Lines starting with `#` are comments.

A public site behind a reverse proxy with HTTPS needs two lines changed:

```sh
TRUST_PROXY=1
SESSION_COOKIE_SECURE=1
```

`SECRET_KEY` can stay empty: Flatout then generates one and keeps it in the
volume. To set your own, generate it with `openssl rand -hex 32`. Changing it
later signs everyone out.

After editing `.env`, run `docker compose up -d` to apply it. That recreates
the container with the new values; `docker compose restart` does not read
the file again. The data in the volume is untouched either way.
[Configuration](#configuration) lists every setting.

## Getting started

The admin's Overview lists the steps. Each ticks itself when Flatout sees it
done (the list says what it looks for), and any step can be ticked or unticked
by hand, which wins. **Hide this list** puts it away for anyone who would
rather set up their own way; a link under the tiles brings it back.

1. **Name the app and give it an icon**, under Content > Name and links, and
   Images.
2. **Choose the colors and fonts**, under Design.
3. **Write the homepage**, under Content: every section's text, which
   sections show, and their order.
4. **Create the repository's signing key**, under Signing and addresses.
5. **Upload the first release**, under Releases.
6. **Publish the site.** Until then visitors see the placeholder site.

## The site

Everything on the homepage is set in the admin; there is no template to edit.

- **Content** holds the parts every page shares (the app's name and links,
  images, the header, the footer, the install dialog, the page title, the
  page for an address with nothing at it) and the homepage's sections. A
  section can be shown or hidden, moved, duplicated or deleted, and new ones
  added: hero, feature cards, screenshots, highlight band, text, install
  guide, beta channel, what's new, Docker, questions, people, and a closing
  call to action.
  The footer's **Other projects** lists the maker's other work, each with an
  icon, a name, a short description and a link. The footer then shows a
  button that opens into a panel of them when a mouse rests on it or when
  it is tapped; each opens in a new tab. Its layout puts each name and
  description under its icon or beside it; phones list them one to a row,
  beside their icons. Set to **From Flatout Hub**, it lists the apps of the
  Hub set under Settings > Flatout Hub instead, less this one (see
  [Flatout Hub](#flatout-hub)). Its **Homepage link** puts a link with a label
  and an icon in the panel's lower left corner, such as `hyprlab.co` with the
  maker's mark, leading to the homepage that lists all of their projects
  (lower right when the panel opens rightward); an empty label hides it. The
  footer's **Made by** line credits the maker: a logo picture (with one for
  dark mode), or their **Icon** and name, the name written in the headings'
  font and the text color, so it suits both modes.
- **Design** sets every color, for light and dark separately: the switch at
  the top of Colors picks the mode being edited, and the preview follows it.
  Secondary buttons have a background, text and border color, an opacity
  for the background and for the border, and a shadow: none, soft, strong,
  or custom, with its offsets, blur, spread, color and opacity, at rest and
  under the pointer. The hero's buttons
  follow the hero until **Give the hero's buttons their own colors** is on
  for that mode; then its download and secondary buttons have their own
  settings, starting from the look they had, and the header's download
  button follows them while the header sits on the hero. The hero's
  announcement pill has its own color, opacity, text color and border. The badge icon above a
  text or call-to-action section's title has its own box and icon colors. A
  section's **Badge look** can give its own badge different colors, a
  border, a shadow, rounding and size. It also sets the icon palette, the fonts (Cantarell, Inter, system fonts, or an uploaded font
  file), the base text size, the heading weight, the corner rounding and the
  content width. A site can follow the visitor's light or dark setting, or
  start in one mode; with the header's light/dark switch on, visitors can
  still change it, and without it the site stays in that mode. **Custom CSS** is added after the theme, for a touch the
  settings don't reach; it can use and change the page's variables, such as
  `--accent`.
- **Pages** are extra pages at their own address, such as `/privacy`,
  written in Markdown and linked from the header or the footer. On tablets
  and phones, the header's links and light/dark switch are in a menu its
  menu button opens; the download button stays in the bar.
- **Docs** holds the documentation: guides at `/docs/<address>`, described
  under [Documentation](#documentation).
- **Media** holds uploaded images and fonts. A file the site uses can't be
  deleted until the site stops using it.

Every change saves to a draft at once, and the preview beside the form shows
the draft as visitors will see it, at desktop, tablet or phone width and in
either color mode. Text shows in the preview as it is typed, and the preview
stays where it is. A click on any part of the preview opens that part in the
editor at the field that holds it; on the Design page, it opens the color
that paints that part, in the mode the preview shows, such as the hero's
text color for its title or the card color for a card. With Ctrl or Cmd
held, a click acts as it would for a visitor, so a link opens in a new tab. **Publish** makes it live. **History** lists every
published version; restoring one puts it in the draft for review.

Every text box of more than one line takes Markdown and basic HTML tags,
except those for commands, code and custom CSS, and the search description,
which search engines show as plain text.

Text can use placeholders, filled in when the page is shown: `{app_name}`,
`{version}`, `{flatpakref_url}` and others, listed in the editor. Commands on
the install guide stay right after each release without being edited.

Sections have finer controls where a layout calls for them:

- **Hero**: the screenshot can lean back and straighten as the page scrolls,
  and the hero's color can fade into the page instead of ending at a straight
  edge. The background can be the hero color, a gradient from it into the
  accent, or the hero color with soft light behind the text; over the last
  two, the header starts clear. With a screenshot, the layout can put the
  text on the left and the screenshot beside it on a wide screen. Words set
  `*like this*` in the headline are shown in italic.
- **Docker**: a card for each container image (its name, what it is, a
  line of text, its tags and a link to its page), beside a code box with a
  title and a copy button for a compose file or commands.
- **Screenshots**: in one row, each picture's width share sets its column;
  the row can join the section above it.
- **Text**: a width, the buttons under the introduction or after the text,
  and whether it fades in as one, heading by heading, or not at all.
- **Beta channel**: an icon (its own, or the app's), the version shown or
  not, the button after the warning or after the text, a note under it, and
  a command in a copy box. It can also show the install guide's parts: what
  you'll need, the distro guide, and the closing text and buttons. Each one
  shows the install guide's own, the beta's own, or nothing.
  The button opens the beta's own install dialog, as the install button opens
  the release's: the machines the beta is built for, and its install file,
  bundles, repository and dnf and apt packages. `/#install-beta` opens it
  too. Switched off, the button downloads the beta's install file.
  **Hide once the release catches up** hides the section while the newest
  release is as new as the newest beta, and shows it again with the next beta.
- **Install guide**: a distro's command can come right after its text, its
  steps can have a heading of their own, and a note can close it; closing
  blocks put text and its buttons in turn after the guide. While the app has
  a beta but no release yet, its download button offers the beta, and a
  **Note while there is only a beta** shows under the introduction. Once the
  first release is out, both go back to the release with nothing to edit.
- **Install dialog**: every way to install has the same fields, in a fold of
  its own in the editor: whether it is offered, its name, text above and
  below its buttons (or its commands), and any number of folded tips, each
  with a title, text and a command to copy. In a tip, `{command}` is that
  format's own install command, for the release or the beta. The full
  download can also come from an address elsewhere, such as a GitHub release
  asset. Each format lists the machines it is built for, and each file has a
  download button per machine, named after the file, with its version and
  size. The macOS fold takes a Mac icon of its own, which the dialog shows
  above the Mac app's instructions. The Windows fold has a line of its own,
  Which one?, shown when there is both an `.exe` and an `.msi`. A new site's
  dialog keeps its text short: no version line, nothing above the buttons,
  and a Using Bazaar? tip under the install file that adds the repository,
  which is why adding the repository starts switched off as a format of its
  own.
- **Beta install dialog**: the dialog the Beta channel section's button
  opens. It uses the install dialog's settings, with the beta section's title
  and icon, until **Settings of its own** is on; then it has every field the
  install dialog has, starting from the install dialog's current settings,
  and its full download address is its own. The preview opens the dialog of
  whichever part is open, and the install dialog's part shows the beta's when
  only a beta is published.

In Markdown, `{: .center}`, `{: .left}` or `{: .note}` on the line after a
paragraph or list aligns it or sets it in small print, and `{#name}` after a
heading makes it a link target, `#name`.

Some sections follow the repository on their own: the beta section appears
only while a beta release is live and there is a release too (until the first
release, the install guide offers the beta itself), and What's new once a
release exists. Hiding the beta section never changes what the install
guide offers.

A page under Pages can show release notes (its **Shows** field): its text
as an introduction, then every version published on either channel with its
notes, sorted by version (newest or oldest first), filtered to stable or
beta while a beta exists, and with an index of versions to jump to. It reads
the repository as What's new does, so it needs no editing. Both count
packages as releases too: an app published only as AppImages, Windows
installers or other packages has its versions and their notes there, taken
from whichever upload of a version has notes. A new site has
one at `/releases`; its address, title, text and links in the header and
footer are set like any page's. What's new ends with a button to the first
published one, labeled in the section's settings (empty hides it).

### Documentation

Under **Docs**, a site can publish guides at `/docs`, written in Markdown in
the editor like everything else, with the same draft, preview, publishing
and history. The switch at the top publishes them; until then `/docs` is
not there for visitors, and the preview shows the draft.

- **Settings** hold the title and introduction of `/docs`, whether the
  header and the footer link to it and with what label, and the categories,
  in the order the sidebar shows them.
- **Guides** each have an address (`/docs/installation`), a title, a
  category, an icon, a summary and their text, and can be held back
  unpublished. Their order in the list is their order in the sidebar.

`/docs` shows every guide as a card under its category. A guide's page has
the sidebar of guides on the left, the guide with its reading time, the
guides before and after it at the end, and on a wide screen a list of its
headings on the right that marks the one being read. On a phone the sidebar
opens from a Menu button. Search opens with `/` or Ctrl+K and finds guides
by their titles, headings and text, linking to the heading that matches; it
runs in the visitor's browser over `/docs/search.json`.

In a guide's text:

- Headings get anchors of their own; hovering one shows a `#` link to it.
- A fenced code block that names its language (` ```yaml `, ` ```shell `,
  `json`, `toml`, `ini`, `python`, `rust`, `javascript`) is lightly colored,
  and every code block has a copy button. **Design > Code and command
  boxes** sets their colors for light and dark: the background, the text and
  the border (shared with the install commands and the Docker section), and
  the colors of comments, strings, numbers, keys and keywords.
- `!!! note`, `!!! tip` or `!!! warning`, an optional title in quotes, and
  the text indented under it make a callout.
- Tables, and links to other guides as `/docs/<address>`, work as anywhere
  else.

The guides are part of the site document, so the API (`PATCH /api/v1/site`
with a `docs` part) and the MCP server's `update_site` write them too.

### Cookie notice

**Content > Cookie notice** shows a banner on every page until a visitor
answers it: a message, a link to the privacy policy (`/privacy` by default),
**Accept** and **Decline** (an empty Decline label leaves one button), across
the bottom of the page or in a bottom corner. The answer stays in the
visitor's browser (local storage, `site-consent`), and a changed message or
policy address asks again. The footer's **Cookie settings** link lets a
visitor change it. The site sets no cookies for visitors of its own, so the
notice gates nothing by itself; a script added later can read the answer
from `<html data-consent="accepted">` or the `site:consent` event.

### Who sees the site

Publishing puts the draft's changes live; the site status, under Site status
in the sidebar, decides whether visitors get the site at all:

- **Live**: everyone sees the site.
- **Maintenance**: visitors see a "back soon" page in the site's design, with
  an optional time it is expected back. It answers 503 with `Retry-After`, so
  search engines keep the site's pages instead of indexing the notice.
- **Unpublished**: visitors see a "coming soon" page, and search engines are
  asked not to list the site.
- **Off**: no website, for an install that only wants the repository.
  Visitors to the site's address see a short page about the repository, with
  how to install the app once a stable release is live and a "Powered by
  Flatout" link to Flatout's source, or are sent to
  another address you give (the project's GitHub page, say). Search engines
  are asked not to list it. The site's editors fold away in the sidebar, and
  the getting-started list drops its website steps.

A new install is unpublished until its first publish, and then goes live on
its own; once a status has been chosen, publishing doesn't change it. The text
of each page can be edited in the same dialog. Anyone signed in still sees the
site, with a note on what visitors get. The repository, the install files and
the downloads keep working whatever the status, so installed copies go on
updating during maintenance. Scripts and agents switch it with
`PATCH /api/v1/site/status` or the MCP tool `set_site_status`.

## Releases

Releases holds every format Flatout publishes: Flatpak bundles here, and RPM
and Debian packages, AppImages and other files ([Packages](#packages)). Drop
all the files of a version at once, on one channel; each goes where its
format belongs. The page's history lists each version on each channel once,
with every file uploaded for it; **Files** opens the list, with each file's
details, job log and actions. The bar above the history filters it by
channel, by status (live, earlier, withdrawn, failed, or publishing while a
job runs) and by format, and finds a version by what you type; beside the
title, how many releases it shows. The page's address keeps the filters, so a
filtered view can be bookmarked.

**Withdraw** on a version takes it off its channel in every format at once,
and deletes its files: withdrawing a beta that went wrong is one click (and a
confirmation). Each file can also be withdrawn on its own from the version's
files. What happens to installed copies depends on the format: a Flatpak or
an AppImage goes back to the version before it, and a package stays where it
is (see each section below). A withdrawn version can't be brought back;
upload it again instead.

Flatout keeps a signed Flatpak repository at `/repo/` and the files that
install from it:

| Address | What it is |
| --- | --- |
| `/flatpak/<app-id>.flatpakref` | The install file for the stable channel |
| `/flatpak/<app-id>-beta.flatpakref` | The install file for the beta channel |
| `/flatpak/<remote>.flatpakrepo` | Adds the repository without installing anything |
| `/flatpak/<remote>.gpg` | The public signing key |
| `/download/<app-id>-<arch>.flatpak` | The newest uploaded bundle (`-beta-<arch>` for the beta) |

A release is a bundle made by `flatpak build-bundle`, one per architecture:

```sh
flatpak-builder --repo=build-repo build-dir org.example.App.yml
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
  build-repo org.example.App-x86_64.flatpak org.example.App
```

Upload it under Releases, on the stable or the beta channel. Several bundles
can be chosen or dropped at once, say one per architecture: they share the
version and notes typed with them and upload one after another, each its own
release. Flatout reads the app ID, the architecture and the version (from the
app's AppStream metainfo) from the bundle, signs it into the repository with a
fresh timestamp, regenerates the signed summary and the static deltas, and the
update reaches installed copies the next time they check. The job's log is
under the release's Details.

- **Promote to stable** copies the live beta to the stable channel without
  uploading it again.
- **Bring back** makes an earlier build of a channel live again. It goes out
  as a new commit, since Flatpak won't update to an older one.
- **End the beta** tells installed betas, with your message, that no more
  updates are coming.
- **Withdraw** takes a build out. A live build gives its place to the build
  before it on its channel, as a new commit, so installed copies go back to
  that one the next time they update. With no build before it, as with a
  first beta, the channel's branch for that architecture is removed: new
  installs can't get it, and installed copies keep it without updates until a
  new build is uploaded.

An app built for more than one architecture, say x86_64 and aarch64, is one
upload per architecture. Each is its own branch in the repository, and each
user's Flatpak picks the one for their machine; a new upload replaces only
its own architecture. The channel's version is the newest any architecture
has. Until every architecture has it, the Overview and Releases say which
one is behind, the site shows its version next to the others ("1.1 (ARM:
1.0)"), and the release history marks a version built for some machines
only. Release notes need to be on only one of the uploads.

Past builds kept for rollback default to ten per channel (Repository >
App); the newest three bundles of each channel and architecture stay
available to download.

### The app

Repository > App holds what the repository needs to know about the app,
and takes effect at once, without publishing the site:

- **Flatpak app ID**: the app the site installs (its install files, its
  download button, its commands). Left empty, the newest upload's app ID.
  Releases for another app ID stay in the repository, but the site leaves
  them out; Releases and the Overview say so.
- **Beta app ID**: for a beta published as a separate app, such as
  `org.example.App.Beta`, which installs beside the stable one. Its beta
  channel builds then appear on the site's beta section and in the beta
  install file. Left empty, the beta is the same app on the beta branch.
- **Remote name**: what `flatpak remote-add` calls the repository on the
  computers that install from it. Left empty, the app's name in lower case.
- **Runtime repository**: where installs get the app's runtime. Flathub
  unless the app's runtime lives elsewhere.
- **Builds kept for rollback**, per channel.

### The signing key

Create the key under Signing and addresses, or import one you already have
(exported without a passphrase: the server signs every update on its own).
**Download a backup of the secret key and keep it off the server.** If the key
is lost, every install has to add the repository again with a new one.

### Addresses

Install files and commands use the site's public address. Set it under
Signing and addresses (or in the setup wizard) once the site has its real
domain; until then Flatout uses the address each request arrives on.

## Packages

Beside the Flatpak repository, Flatout keeps a dnf repository for RPMs, an apt
repository for Debian packages, snaps, AppImages that update from the site, Mac apps
with a Sparkle appcast, Windows apps with a WinSparkle appcast, and a place for
any other file people download, such as a tarball. Each has a stable and a beta channel, like releases. Installs
that add the dnf or apt repository get every later version through their
system's own updates: `dnf upgrade`, `apt upgrade`, GNOME Software or KDE
Discover. An AppImage gets them through Gear Lever, AppImageLauncher or
AppImageUpdate, a Mac app through Sparkle and a Windows app through WinSparkle.

Upload under Releases, beside the bundles, or from CI (below). What a file
is comes from its first bytes:

- **An RPM** is read with `rpm`, signed with the repository's key
  (`rpmsign`, replacing any signature it came with) and indexed with
  `createrepo_c`. The index is signed too, so the `.repo` file turns on
  both `gpgcheck` and `repo_gpgcheck`. Source RPMs are refused.
- **A Debian package** is read with `dpkg-deb`. Flatout writes the archive's
  `Packages` and `Release` itself and signs them (`InRelease` and
  `Release.gpg`). Each channel is a suite: `stable` and `beta`, with one
  component, `main`.
- **A snap** is read with `unsquashfs` and offered with the commands that
  install it (see [Snaps](#snaps)).
- **An AppImage** is told where its updates are, and gets a zsync file for
  updaters to check (see [AppImages](#appimages)).
- **A Mac app**, a `.dmg`, a `.pkg`, or a `.zip` or tarball with the `.app`
  inside, is signed for Sparkle and listed in the appcast (see
  [Mac apps](#mac-apps)).
- **A Windows app**, an `.exe` or an `.msi`, is signed with the same key and
  listed in the WinSparkle appcast (see [Windows apps](#windows-apps)).
- **Anything else** is offered as a download, under its own name or a
  download name you give it. Its version comes from that name (or type one).
  A later upload under the same name replaces it at the same address.

| Address | What it is |
| --- | --- |
| `/rpm/<remote>.repo` | Adds the stable dnf repository (`/rpm/<remote>-beta.repo` for the beta) |
| `/rpm/<channel>/` | The dnf repository itself, the `.repo` file's `baseurl` |
| `/rpm/<remote>.asc` | The signing key, armored, which dnf imports |
| `/deb/<remote>.sources` | Adds the stable apt repository, key included (`-beta.sources` for the beta) |
| `/deb/` | The apt archive: `dists/<channel>/` and `pool/<channel>/` |
| `/deb/<remote>.gpg` | The signing key, for a `Signed-By` of your own |
| `/download/<name>-<arch>.rpm`, `.deb` | The newest package (`<name>-beta-<arch>` for the beta) |
| `/download/<name>-<arch>.snap` | The newest snap (`<name>-beta-<arch>` for the beta), by snapd's name for the machine (`amd64`) or its own (`x86_64`) |
| `/snap/<remote>.json`, `/snap/<remote>-beta.json` | The newest snap for each architecture, for an installed one to compare itself with |
| `/snap/<id>/<file>` | One version of a snap, which that feed names |
| `/download/<file>`, `/download/beta/<file>` | The newest AppImage, Mac or Windows app, or other file |
| `/download/<file>.zsync`, `/download/beta/<file>.zsync` | The newest AppImage's zsync file, which installed copies check for updates (the beta's gives the release once that is newer) |
| `/appimage/<id>/<file>` | One version of an AppImage, and its own `.zsync` beside it |
| `/sparkle/appcast.xml` | The Sparkle appcast for the stable channel, which a Mac app checks |
| `/sparkle/appcast-beta.xml` | The Sparkle appcast with the stable and beta channels together (only the betas, for a beta that is an app of its own) |
| `/macos/<id>/<file>` | One build of a Mac app, which the appcast names |
| `/winsparkle/appcast.xml` | The WinSparkle appcast for the stable channel, which a Windows app checks |
| `/winsparkle/appcast-beta.xml` | The WinSparkle appcast with the stable and beta channels together |
| `/windows/<id>/<file>` | One build of a Windows app, which the appcast names |

`<remote>` is the remote name under Repository > App. Adding the repository is
one command, then the package installs by name:

```sh
sudo curl -fsSLo /etc/yum.repos.d/myapp.repo https://app.example.org/rpm/myapp.repo
sudo dnf install myapp
```

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/myapp.sources https://app.example.org/deb/myapp.sources
sudo apt update && sudo apt install myapp
```

The `.sources` file carries the key inside it, which apt reads from version
2.4 on (Debian 12, Ubuntu 22.04). The site's install dialog shows these
commands once a package is published, and links each package for those who
want a single file; switch any of them off under Content > Install dialog.
The placeholders `{package_name}`, `{rpm_repo_file_url}` and
`{deb_sources_url}` put them in the site's own text.

**Versions.** The live version of a package is the newest by the rules dnf
and apt use (`1.10` after `1.9`, `1.0~rc1` before `1.0`, epochs first), not
the newest upload, because that is what they install. An older version
uploaded later stays behind it, available to anyone who asks for it by
version. Each channel keeps the three newest versions of every package and
architecture, for a downgrade (Releases > Versions kept); older ones are
deleted. A version already in the channel is refused: build it again with a
new version or release number.

**Withdraw** takes a version out of its repository and deletes it. New
installs then get the version before it, but dnf and apt never move an
installed copy to an older version on their own, so installs that already
have the withdrawn one keep it until a newer one is published (or someone
runs `dnf downgrade`). There is no rollback like a Flatpak's: publish a
fixed version instead.

**Promote to stable** copies the newest beta of every package and file to
stable, the same file, without uploading it again. An AppImage is the one
exception: its copy is told to update from stable instead of beta. A Mac or
Windows app is copied as it is, signature and all.

Changing the signing key signs every RPM and every index again with the new
one. Installs that added the repository have to fetch the new key, as with
Flatpak.

### Snaps

snapd takes updates from Canonical's store and from nowhere else. A snap
published here is downloaded and installed by hand, with the flag for a snap
the store hasn't checked:

```sh
curl -fLO https://app.example.org/download/myapp-amd64.snap
sudo snap install --dangerous ./myapp-amd64.snap
```

The same commands install the next version over it, once the app is closed:
snapd won't replace a running one. Its data and its connected interfaces stay.
The install dialog on the site shows these commands, with `$(uname -m)` in
place of the architecture when there is a build for more than one, and
`--classic` for a classic snap.

**Interfaces.** snapd connects the harmless interfaces itself and leaves the
rest to the user. List those the app needs, one per line, under Content >
Install dialog > Snap > Interfaces to connect, such as
`password-manager-service`. Each becomes a `sudo snap connect` command after
the install.

**Updates.** `/snap/<remote>.json` lists the newest snap for each
architecture, with its version, address, size and SHA-256. An app can check it
and tell its user that a new version is out; the checks count as installs under
Statistics. The beta's feed gives the release once that is newer.

```json
{"name": "myapp", "channel": "stable", "files": [
  {"arch": "amd64", "version": "1.2.0", "channel": "stable", "confinement": "strict",
   "url": "https://app.example.org/snap/12/myapp_1.2.0_amd64.snap",
   "size": 14680064, "sha256": "…", "published_at": "2026-12-22T10:00:00Z"}]}
```

Build one snap per architecture. The name, version and architecture come from
its `meta/snap.yaml`, and a beta's version may be written `1.3.0-beta.1`,
which ranks before `1.3.0`.

### AppImages

An AppImage carries the address it checks for updates inside the file, in its
update information. When one is uploaded, Flatout writes that address in
(replacing any it had) and makes a zsync file, which says the newest file's
SHA-1, where to get it, and a checksum of each block. An installed copy
fetches the zsync file, compares the SHA-1 with its own, and when they differ
downloads the new version: whole with Gear Lever, only the changed blocks with
AppImageLauncher and AppImageUpdate (`appimageupdatetool`). Nothing has to be
set up in the AppImage when it is built, and people need nothing but the
download.

The address is `/download/<name>.zsync`, where `<name>` is the AppImage's
name without its version: `App-1.2.0-x86_64.AppImage` is published as
`App-x86_64.AppImage`, and the next version takes the same address over. An
AppImage whose name says no architecture gets one added. Give a download name
when uploading to choose another; give the same one every time.

A beta's address, `/download/beta/<name>.zsync`, gives the release of the
same name once that is newer than the newest beta, so an installed beta moves
on to the final release, as Mac and Windows betas do. A beta published under a
name of its own, such as `App-Beta-x86_64.AppImage`, stays with its betas.

The address starts with the public address under Signing and addresses, or,
when none is pinned, the one the upload came in on. Installed copies keep the
address they were given, so pin the public address before the first AppImage
goes out.

A signed AppImage is left as it is: its signature covers the update
information, and changing it would break the signature. It is still published
with a zsync file; build it with `appimagetool -u
'zsync|https://app.example.org/download/App-x86_64.AppImage.zsync'` before
signing to have it update from the site.

Updaters compare checksums, not versions, so for an AppImage **Withdraw** is
a rollback: installed copies go back to the version before the next time they
check. AppImages published before Flatout set their updates were plain
downloads; they are listed as AppImages now, and the next upload under the
same name supersedes them, but copies already installed from them don't know
the site and stay as they are.

AppImageLauncher and AppImageUpdate ask for many blocks in one request (a
`Range` header with several ranges), which Flatout answers with
`multipart/byteranges`. A proxy in front has to pass those requests through.

### Mac apps

A Mac app updates itself with [Sparkle](https://sparkle-project.org): it
checks an appcast, a feed of versions, and installs the newest one it can run
once its signature checks out against the key in the app. Flatout writes the
appcast from what is published and signs every upload, so publishing a version
is uploading it.

The app needs two lines in its `Info.plist`, which Repository > Signing and
addresses shows ready to copy under Sparkle key for Mac and Windows apps:

```xml
<key>SUFeedURL</key>
<string>https://app.example.org/sparkle/appcast.xml</string>
<key>SUPublicEDKey</key>
<string>…</string>
```

Flatout makes the key with the first Mac upload. If the app already ships
with a key, import that one instead: export it on your Mac with Sparkle's
`generate_keys -x key.txt` and paste what the file holds. A key in Sparkle's
older format (made before Sparkle 2) can't be imported; make a new one here
and put its public key in the next version of the app. Replacing the key signs
every published Mac build again, but installed copies only accept the key in
their own `Info.plist`, so replace it only with the one the app has. Download
a backup of the key from the same place; `generate_keys -f` takes it back.

The beta appcast lists the stable builds too, so a tester's copy moves on to
the release when it is newer. A beta built as an app of its own, with its own
bundle identifier and name so it installs beside the stable app, can't take
the stable app's file, as Sparkle only installs an app with the running one's
name or identifier. When the betas' identifier differs from the stable
builds', the beta appcast lists only the betas, and the beta app moves on with
the next beta.

Sparkle compares the build number, `CFBundleVersion`, not the version people
read: an update needs a higher one, by Sparkle's rules (`10` after `9`, `1.0`
after `1.0b1`). Flatout reads the build number, the version, the lowest macOS
(`LSMinimumSystemVersion`) and the processors the app runs on from the app's
`Info.plist` and executable. A disk image is read with 7-Zip, which the Docker
image has; when a file can't be read, give the build number and lowest macOS
with the upload. A build already on the channel is refused.

Upload the app as a `.dmg`, a `.zip` made with `ditto -c -k --keepParent`, a
tarball, or an installer `.pkg`, which Sparkle runs as an installer. Its
download name is the file's name without the version, `MyApp-1.2.0.dmg`
becoming `MyApp.dmg`, and the site's install dialog offers it, chosen first
for visitors on a Mac. If the same build is uploaded as a `.zip` and a `.dmg`,
the appcast offers the `.zip`. Build for both kinds of Mac in one universal
app if you can. A build for Apple silicon only is marked so in the appcast,
which only Sparkle 2.9 and later understands; older ones would offer it to
Intel Macs too.

The stable appcast lists the stable channel only. The beta appcast lists the
stable and beta channels together, so beta testers move on to the release
when it is newer. Point a beta build's `SUFeedURL` at it, or switch to it in
the app (`feedURLString(for:)` in the updater's delegate) for people who ask
for betas. The release notes given with an upload are shown in Sparkle's
update window, and the release notes page, if the site has one, is its full
history.

**Withdraw** takes a build out of the appcast and deletes it. Sparkle never
moves to an older build, so Macs that installed it keep it until a newer one
is published.

### Windows apps

A Windows app updates itself with [WinSparkle](https://winsparkle.org), which
reads the same kind of appcast as Sparkle and checks the same kind of
signature. Flatout signs each Windows upload with the Sparkle key, the one
under Repository > Signing and addresses, and writes a WinSparkle appcast of
its own from what is published.

The app needs the appcast's address and the public key, in its resource file
(`.rc`), which Signing and addresses shows ready to copy:

```
FeedURL   APPCAST  {"https://app.example.org/winsparkle/appcast.xml"}
EdDSAPub  EDDSA    {"…"}
```

Or in code, before WinSparkle starts:

```c
win_sparkle_set_appcast_url("https://app.example.org/winsparkle/appcast.xml");
win_sparkle_set_eddsa_public_key("…");
win_sparkle_init();
```

Upload an installer `.exe` (Inno Setup, NSIS, WiX's bundles and others) or a
Windows Installer `.msi`, or both. Flatout reads the version from the
program's version resource (`ProductVersion`, else `FileVersion`) or the
package's `ProductVersion`, and the processor from the program's header or
the package's platform (`x64`, `Arm64`, `Intel`). A version or architecture
given with the upload wins, then what the file says, then the file's name.
msitools, which the Docker image has, reads an `.msi`; a program needs
nothing.

WinSparkle compares that version with the one the running app reports, the
`ProductVersion` in its own version resource unless it calls
`win_sparkle_set_app_build_version`, by Sparkle's
rules (`1.10` after `1.9`, and `1.4.0.0` after `1.4.0`). Upload with the
version written the way the app writes its own, or give it with the upload.
A version already on the channel is refused.

The appcast marks each build for one kind of Windows: `windows-x64`,
`windows-arm64` or `windows-x86`, and WinSparkle takes the newest build for
its own. That is the app's processor, not the installer's. Inno Setup and NSIS
make 32-bit installers whatever they install, so put `x64` or `arm64` in the
file's name, or give the architecture with the upload, for a 64-bit app. An
`.msi` is run with `/passive`, which shows its progress and asks nothing. If
the same version is uploaded as an `.exe` and an `.msi`, the appcast offers
the `.exe`.

The download name is the file's name without the version and with the
architecture, `MyApp-Setup-1.2.0.exe` becoming `MyApp-Setup-x86_64.exe`. The
site's install dialog offers every file, chosen first for visitors on
Windows, and says which to pick when there is both an `.exe` and an `.msi`.
The stable appcast lists the stable channel only and the beta appcast both,
as with Mac apps.

**Withdraw** takes a build out of the appcast and deletes it. WinSparkle
never moves to an older version, so installs that have it keep it until a
newer one is published.

## Publishing from CI or an agent

Make a token under API and agents with the scopes it needs: **site** to change
and publish the site, **releases** to publish releases. A token is shown once.

From a release workflow:

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" \
  -F file=@org.example.App-x86_64.flatpak -F channel=beta -F notes="$(cat NOTES.md)" \
  https://app.example.org/api/v1/releases
```

or have Flatout fetch the bundle itself, which suits release assets that are
already published somewhere:

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" -H "Content-Type: application/json" \
  -d '{"url": "https://github.com/me/app/releases/download/v1.2.0/app-x86_64.flatpak", "channel": "stable"}' \
  https://app.example.org/api/v1/releases
```

Behind a proxy that caps request bodies, send a large bundle in pieces:
`POST /api/v1/uploads` with its `size` answers with an `id` and the
`chunk_size` to use; `PUT /api/v1/uploads/<id>?offset=N` takes each piece as
the raw body (a piece sent twice is taken once; one out of place answers 409
with `received`, where to carry on); then the release is made from it:

```sh
api=https://app.example.org/api/v1; auth="Authorization: Bearer $FLATOUT_TOKEN"
file=org.example.App-x86_64.flatpak; size=$(stat -c %s "$file")
up=$(curl -fsS -H "$auth" -H "Content-Type: application/json" -d "{\"size\": $size}" $api/uploads)
id=$(echo "$up" | jq -r .id); chunk=$(echo "$up" | jq -r .chunk_size)
for ((offset = 0; offset < size; offset += chunk)); do
  tail -c +$((offset + 1)) "$file" | head -c $chunk |
    curl -fsS --retry 5 -H "$auth" -H "Content-Type: application/octet-stream" \
      -X PUT --data-binary @- "$api/uploads/$id?offset=$offset" >/dev/null
done
curl -fsS -H "$auth" -H "Content-Type: application/json" \
  -d "{\"upload\": \"$id\", \"channel\": \"stable\"}" $api/releases
```

Unfinished uploads are removed after a day.

Each way answers at once with the release and its job;
`GET /api/v1/releases/<id>` shows when it is live.

Packages and other files go to `/api/v1/packages` the same three ways, with
`channel` and `notes`, and for a file that isn't a package an optional
`name`, `version` and `arch`. A finished upload in pieces also sends its
`filename`.

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" \
  -F file=@myapp-1.2.0-1.fc44.x86_64.rpm -F channel=stable \
  https://app.example.org/api/v1/packages
```

An AppImage goes the same way. Its download name defaults to the file's name
without the version; send `name` only to choose another, and the same one
every time:

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" \
  -F file=@MyApp-1.2.0-x86_64.AppImage -F channel=stable \
  https://app.example.org/api/v1/packages
```

So does a Mac app. Flatout reads its build number from the app; send `build`
(its `CFBundleVersion`) and `minimum_system_version` only when it can't:

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" \
  -F file=@MyApp-1.2.0.dmg -F channel=stable \
  https://app.example.org/api/v1/packages
```

And a Windows app, with `version` and `arch` only when the file doesn't say
them, or says them another way than the app:

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" \
  -F file=@MyApp-Setup-1.2.0.exe -F channel=stable -F arch=x86_64 \
  https://app.example.org/api/v1/packages
```

Several files of one version can go in a loop:

```sh
for file in myapp-1.2.0-1.x86_64.rpm myapp_1.2.0_amd64.deb myapp_1.2.0_amd64.snap MyApp-1.2.0-x86_64.AppImage MyApp-1.2.0.dmg; do
  curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" \
    -F file=@"$file" -F channel=stable \
    https://app.example.org/api/v1/packages
done
```

`GET /api/v1/packages/<id>` shows when it is live and its job's log.

`GET /api/v1/versions` lists releases the way the admin does: each version on
each channel, newest first, with every Flatpak build, package and file of it.
Versions are matched the way people read them, so `1.4.0~beta.1` from an RPM
and `1.4.0-beta.1` from a bundle are one. To withdraw one in every format:

```sh
curl -fsS -H "Authorization: Bearer $FLATOUT_TOKEN" -H "Content-Type: application/json" \
  -d '{"channel": "beta", "version": "1.4.0-beta.1"}' \
  https://app.example.org/api/v1/versions/withdraw
```

`POST /api/v1/releases/<id>/withdraw` and `POST /api/v1/packages/<id>/withdraw`
withdraw one build or file.

The whole API is described in OpenAPI at `/api/v1/openapi.json`, and listed
in the admin under API and agents > Reference. Errors are
`{"error": "a sentence"}`; a site change that doesn't validate also lists
each problem with its path, such as `$.sections[2].title`.

### MCP

AI agents that speak the Model Context Protocol can connect to `/mcp` with a
token in the `Authorization` header. The server's tools cover the same ground
as the API: reading and changing the site, sections one at a time, media,
previewing the draft as text, publishing, releases, promotion, rollback,
withdrawing, packages, and install numbers. With Claude Code:

```sh
claude mcp add --transport http flatout https://app.example.org/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

An agent's changes go to the draft like anyone's; it publishes only with a
token that has the site scope and when it calls `publish_site`.

### Flatout Hub

A Flatout Hub lists a developer's apps on one homepage, each read from its own
Flatout. What it reads is the app card, `GET /api/v1/public/app`: public, with
no token, open to any origin and cached for five minutes. It comes from the
live site and the repository, never the draft, with every address absolute:

| Field | What it holds |
| --- | --- |
| `flatout` | This Flatout's version |
| `status` | `live`, `maintenance`, `unpublished` or `off` |
| `url`, `name` | The site's address and the app's name |
| `tagline`, `description` | The footer's tagline (else the search description), and the search description, as plain text |
| `headline`, `subtitle` | The first hero's headline and subheading, as plain text |
| `icon`, `wordmark`, `wordmark_dark`, `screenshot`, `screenshot_dark`, `social_image` | Image addresses, or null; the icon is null while it is the placeholder |
| `theme` | `light` and `dark`, each the theme's colors by name; `font_heading` and `font_body` |
| `links` | The header's links and icon links, then the footer's, each with `label`, `url` and `icon` |
| `source_url` | The GitHub, GitLab or Codeberg repository: the app's source code link, else the first such address among the links and the hero's buttons |
| `releases` | `stable` and `beta`: the newest `version` in any format and its `published_at`, or null |
| `recent` | The six most recently published versions on either channel, with `channel`, `published_at` and `notes_md` |
| `formats` | The formats with a live build: `flatpak`, `appimage`, `deb`, `rpm`, `snap`, `macos`, `windows`, `files` |
| `features` | The first feature cards section's cards, up to 12: `title`, `body_md`, `icon`, `color` |
| `pages` | Every published page's `title` and `url` |
| `updated_at` | When the site was last published |

Text is plain unless its name ends in `_md`, which is Markdown; placeholders
such as `{app_name}` are filled. While the site is unpublished or off, only
`flatout`, `status`, `url`, `name` and `icon` are filled, and the rest is null
or empty.

To report to a Hub, set its address under Settings > Flatout Hub, or with
`PATCH /api/v1/hub` and `{"hub_url": "https://hub.example.org"}` (an admin
only; `""` removes it). Then:

- Publishing the site, changing its status, and every job that changes what
  is live (a release, a package, a promotion, a rollback, a withdrawal) send
  `POST <hub>/api/v1/hooks/flatout` with `{"url": "<this site>"}`, so the Hub
  reads the card again. It is sent in the background with a five-second
  timeout; a Hub that is down changes nothing here, and the failure is only
  logged.
- The footer's Other projects can list the Hub's apps (Footer > Other
  projects > Source: From Flatout Hub). Flatout reads
  `GET <hub>/api/v1/public/projects` when the address is saved, then at most
  every 15 minutes, and keeps the last list if the Hub can't be reached.

`GET /api/v1/hub` answers with `hub_url`, the `projects` last read,
`projects_fetched_at`, and the last try's `error`, if it failed. The Hub may
be on the local network. With no Hub set, nothing is sent or read.

## Install numbers

The Installs page counts, per day, the distinct installs that checked the
repository for updates, and per release, the distinct installs that
downloaded it. Both come from ordinary repository requests; the app itself
reports nothing. No address is stored: each is hashed with a secret and the
day, so the hash changes daily, and the daily hashes are deleted after 60
days. Install files, bundle downloads and page visits aren't counted.

From those two signals the page shows:

- **Estimated installs**: the busiest day of update checks in the last 7
  days; until checks build up, the most-downloaded release of the last 14.
  With packages or AppImages published too, every format's together
- **Latest stable** and **Latest beta**: the installs that downloaded the
  current version since it came out, by architecture
- **Machines by architecture**: each architecture's share of release
  downloads in the last 30 days
- **Active today**, the **seven-day average**, and how many installs are **on
  an older release** than the latest stable or beta (Flatpak installs only:
  they are the ones whose version is known)
- **Releases in the last 30 days**, stable and beta
- **Installs by format**: each format's busiest day of update checks in the
  last 7 days, its share of all of them, how many checked today, and the
  stable and beta split
- Update checks per day over 30 days, 90 days or a year, as a chart or a
  table, with the busiest day
- Below the chart, one view at a time: installs and downloads **by
  release**, **by architecture** (the last 30 days and all time), and **each
  build**: every signed commit, uploaded, promoted or brought back, with when
  it was first and last downloaded. Long tables show their first 10 rows
  until you ask for all of them

The releases view shows every format together, a row per version with its
installs in each format, or one format at a time: Flatpak by version, or each
package and file of one format with its downloads and the installs checking
its repository.

Packages are counted the same way. An install with the dnf or apt
repository added fetches its index (`repomd.xml`, `InRelease`) when it
checks for updates, which dnf does daily with the `.repo` file Flatout
writes and apt does daily on most systems, so Installs by format shows the
installs checking each repository today and on the busiest day of the week.
An AppImage fetches its zsync file when its updater checks, a Mac app its
Sparkle appcast and a Windows app its WinSparkle appcast, once a day by
default, which count the same way, and so does a snap whose app checks the
snap feed. Each package and file also counts its
downloads, by dnf, apt, AppImage updaters, Sparkle and WinSparkle or from the
site, in the releases view below the chart.

`GET /api/v1/stats` returns the same, for scripts and agents.

## Configuration

Everything is optional. Put values in the `.env` file next to
`docker-compose.yml` ([how](#the-env-file)), then `docker compose up -d` to
apply.

| Variable | Default | What it does |
| --- | --- | --- |
| `IMAGE_TAG` | `latest` | The image to run: `latest` for stable, `beta`, or a version to pin |
| `SECRET_KEY` | generated | Signs sessions. If unset, one is generated and kept in the volume. The sign-in cookies are named after it so that other apps at the same address don't sign this one out |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` when the site is served over HTTPS |
| `TRUST_PROXY` | `0` | How many reverse proxies are in front; see below |
| `MAX_UPLOAD_MB` | `2048` | The largest bundle accepted |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | empty | Cloudflare Turnstile keys for the sign-in page; usually set in the admin instead |

The variables below are read by Flatout but are not in `docker-compose.yml`,
so a line in `.env` does not reach them. To set one, add it under
`environment:` in `docker-compose.yml`, for example
`- ALLOW_REGISTRATION=1`, then run `docker compose up -d`.
`ALLOW_REGISTRATION` is only the default for a fresh install: once an admin
turns sign-up on or off in Settings, that choice wins.

| Variable | Default | What it does |
| --- | --- | --- |
| `ALLOW_REGISTRATION` | `0` | Whether anyone can create their own account |
| `WORKER_MINUTES` | `60` | How often housekeeping runs (pruning old stats); `0` turns it off |
| `APP_NAME` | `Flatout` | What the admin calls itself |
| `DATA_DIR` | `/data` | Where everything is kept inside the container |

Every account can edit the site and publish releases; admins also manage
accounts and security, in Settings.

## Turnstile

[Cloudflare Turnstile](https://www.cloudflare.com/products/turnstile/) puts a
challenge on the sign-in page, which stops most automated password guessing.
It is off until an admin turns it on.

1. In the [Cloudflare dashboard](https://dash.cloudflare.com/?to=/:account/turnstile),
   add a widget and list the hostname the site is reached on.
2. In the admin, open Settings > Security, paste the site key and the secret
   key, and press **Verify and turn on**.
3. Complete the challenge that appears. The keys are saved only if Cloudflare
   accepts the answer, so a wrong key can't lock anyone out.

If sign-in becomes impossible anyway, turn it off from the server:

```sh
docker exec flatout flask turnstile off
```

## Channels

`IMAGE_TAG=beta` follows Flatout's own beta channel: previews of the next
minor release. Betas can break things; back up first. `IMAGE_TAG=1.4.0` pins
a version.

## Behind a reverse proxy

Behind Cloudflare Tunnel, Caddy, Traefik or nginx, set `TRUST_PROXY` to the
number of proxies in front, usually `1`. Flatout then takes the client's
address, the scheme and the host from the `X-Forwarded-*` headers, which the
install files, the sign-in throttle and the install numbers need. Setting it
higher than the real number lets a client forge its address. With HTTPS at
the proxy, also set `SESSION_COOKIE_SECURE=1`.

Uploads from the admin, bundles and backups alike, go in pieces of 90 MB, so
they get through proxies that cap request bodies, Cloudflare's 100 MB among
them. Only a bundle sent in one request from a script (`-F file=@…`, below)
needs the proxy to allow bodies as large as `MAX_UPLOAD_MB` (nginx's
`client_max_body_size`).

A CDN in front works: the repository's summary and signatures are sent with
`Cache-Control: no-store`, and content objects, which never change, may be
cached for good.

## Updating

```sh
docker compose pull && docker compose up -d
```

In Settings > About, an admin can check GitHub for a newer release and anyone
can open the release notes. A beta is compared with betas and stable releases,
a stable version with stable ones only. Flatout never checks by itself.
`GET /api/v1/updates` (an admin only) and the MCP tool `check_for_updates` ask
the same: `{"version": "2.27.3", "newer": "2.28.0"}`, with `newer` null when
this is the newest.

Migrations run by themselves at startup. A MAJOR version (`2.0.0`) means an
existing install needs something done by hand; the changelog says what.

To take every release that needs nothing done by hand, and never a MAJOR
one, set `IMAGE_TAG` to the major version, such as `2`: `hyprlab/flatout:2`
always carries the newest 2.x release.

## Backups

Settings > Backup (admins only) makes one file with everything: the
accounts, the site and its media, the repository with every build, the
signing keys (the repository's and Sparkle's) and the settings. It is encrypted with a passphrase you choose,
at least 12 characters, which the server forgets once the backup is made;
without it nobody can open the file. Making one runs in the background and
can take a while for a large repository; the newest backup stays on the
server until you download it, delete it or make another, and needs about as
much free disk space as the data itself.

To restore, start a fresh install and choose **Restore from a backup** in its
setup. The file uploads in pieces of 90 MB, each retried on its own, so
proxies that cap request bodies (Cloudflare's limit is 100 MB) let it through.
The passphrase is checked once the first piece is in. The fresh install's
data is replaced only after the whole file has arrived and proved intact;
then sign in with an account from the backup. The restoring install needs
free space for about twice the backup.

A large backup restores more easily from the server: copy it into the
volume, then on the fresh install

```sh
docker exec -it flatout flask restore-backup /data/flatout-backup-….tar.gpg
docker compose restart
```

A backup is a tar archive encrypted with standard OpenPGP, so it opens
without Flatout as well: `gpg --decrypt flatout-backup-….tar.gpg | tar -x`.
A backup made by a newer Flatout than the restoring one is refused; update
first.

Copying the volume by hand works too, with the container stopped:

```sh
docker compose stop
docker run --rm -v flatout_flatout-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/flatout-$(date +%F).tar.gz -C /data .
docker compose start
```

## Commands

Run inside the container:

| Command | What it does |
| --- | --- |
| `flask create-user EMAIL [--admin] [--name NAME]` | Create an account; asks for the password |
| `flask reset-password EMAIL` | Set a new password; the way back in for a locked-out admin |
| `flask backup PATH` | Write a consistent copy of the database |
| `flask restore-backup FILE` | Restore a backup from Settings > Backup onto a fresh install; restart afterwards |
| `flask turnstile status`, `flask turnstile off` | Show whether Turnstile is on; turn it off when nobody can sign in |

## Health

`GET /healthz` answers `{"ok": true, "version": "..."}` once Flatout can
reach its database. The image's `HEALTHCHECK` uses it.

## Troubleshooting

**Install files say the wrong address.** Set the public address under
Signing and addresses, or pass the Host header through the proxy and set
`TRUST_PROXY`. Then press **Re-sign the repository**.

**The site says there is no release, but Releases lists one as live.** The
release is for another app ID than the one set under Repository > App.
Releases and the Overview name both; set the app ID to the bundle's, or
upload a bundle for the site's app. A beta built as a separate app needs the
beta app ID instead.

**A release failed.** Its Details show the job's log; the last lines are
`flatpak`'s own message. A file that isn't a bundle, an app ID that doesn't
match, or a runtime bundle instead of an app are the usual causes.

**Clients say the signature is invalid after a key change.** Installs trust
the key they were installed with. After replacing it, every install has to
add the repository again; keep the old key's backup if you may need it.

**"Your session expired. Reload the page and try again."** The secret key
changed or the session cookie was cleared. Reload.

**The container stays unhealthy.** `docker compose logs` shows why. The usual
cause is a volume the container user (uid 1000) can't write to.
