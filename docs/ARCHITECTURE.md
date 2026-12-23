# Architecture

One Flask process, SQLite and a Flatpak repository in one volume,
server-rendered HTML, and plain JavaScript with no build step. This page is
how the pieces fit and why.

## Layout

```
flatout/
  __init__.py      the app factory: database, sessions, CSRF, setup gate,
                   headers, error pages, template globals, migrations, threads
  config.py        every environment variable, each with a working default
  models.py        the models, and the runtime settings helpers
  site_schema.py   the public site as data: every field, section type, default
  site.py          the site document: draft, live, publishing, rendering helpers
  public.py        the homepage, pages, uploaded media
  docs.py          the documentation at /docs: guides from the site document,
                   their anchors and outline, and the search index
  media.py         storing uploaded images and fonts
  icons.py         the icon set the editor offers
  releases.py      what the site reads about releases
  repo.py          the repository on disk and the flatpak/ostree/gpg commands
  packages.py      the dnf and apt repositories, snaps, AppImages and other downloads:
                   on disk, rpm/createrepo_c/dpkg-deb, and which version is live
  snap.py          reading a snap's snap.yaml, the install commands, the feed
  appimage.py      an AppImage's update information, and its zsync file
  sparkle.py       Mac apps: reading their Info.plist, the Sparkle key and
                   signatures, the appcast
  windows.py       Windows apps: reading an .exe's version resource and an
                   .msi's properties, the WinSparkle appcast
  jobs.py          the thread that runs repository work, one job at a time
  backup.py        encrypted backups of everything, and restoring one
  chunks.py        large files sent in pieces, for proxies that cap bodies
  serve.py         what clients fetch: /repo, install files, bundles, packages,
                   snaps and their feed, AppImages and their zsync files, the
                   Sparkle and WinSparkle appcasts
  stats.py         install numbers from repository traffic
  api.py           the JSON API under /api/v1, and its tokens
  openapi.py       the API's OpenAPI description, built from the code
  mcp.py           the MCP server at /mcp, a wrapper over the API
  hub.py           Flatout Hub: the public app card, the ping, the Hub's projects
  admin.py         the admin pages
  auth.py          sign in, sign up, sign out, Turnstile, the sign-in throttle
  setup.py         the first-run wizard
  main.py          health, the account, and account administration
  cli.py           flask commands: create-user, reset-password, backup,
                   restore-backup
  worker.py        periodic housekeeping
  updates.py       the release notes link and the check for a newer release, on GitHub
  sanitize.py      allowlist HTML sanitizer, stdlib only
  static/          css, js (app.js, editor.js, admin.js), fonts, the site's assets
  templates/       the admin shell and pages, the public site, auth, setup
tools/             release and repository tooling
tests/             pytest
```

## Decisions

**The site is one JSON document, declared once.** `site_schema.py` declares
every field (its type, label, limit and default) and every section type. The
same declaration fills in a new install, validates every change, builds the
editor's forms (the editor reads it as JSON), and becomes the API's JSON
Schema. A new field is one line there and one use in a template; nothing else
needs to learn about it.

**The documentation is part of the site document.** Guides could have been
files on disk, but then the admin, the API and the MCP server couldn't write
them, and they would have no draft or history. As one more part of the
document they get all of that for nothing. Their headings get anchors after
sanitizing, from ids `docs.py` makes itself, so the ids always pass the
sanitizer's rule and the outline matches the page. Search runs in the
browser over a small JSON index: a few dozen guides need no search engine.

**A draft and a live copy.** Editing never touches what visitors see. The
editor saves the whole draft a moment after each change; publishing validates
it again (an image it uses may have been deleted since), copies it over the
live one, and keeps the result as a revision. Restoring a revision goes
through the draft too, so every change is reviewed the same way.

**Optimistic locking, optional.** A person, a script and an agent may all
edit the draft. A client that sends `X-Draft-Base` with the draft's
`updated_at` gets a 409 instead of overwriting someone else's save; the
editor always sends it. Scripts that don't are last-write-wins.

**One API for three callers.** The admin pages call `/api/v1` with the
session and its CSRF token; scripts call it with a bearer token; the MCP
server calls it in-process with the agent's token. A bearer request is judged
by its token alone, never by a session cookie riding along, so a token's
scopes always hold. Anything the admin can do can be automated, through the
same validation and with the same error messages.

**The theme is CSS variables.** The site's stylesheet only uses tokens; the
page head carries a small `<style>` with the theme's values for light and
dark. Changing a color is a change to the document, not to a file, and the
preview shows it at once.

**The preview is patched, not reloaded.** A moment after each change the
editor posts the draft in memory to the preview's own address, which renders
it without saving, and applies the difference to the page in the frame. It
diffs the new render against the previous render, not against the page, so
what `site.js` did to the page (reveals, code coloring, an open dialog) stays
wherever the render didn't change; a part that did change comes in new and
`FlatoutSite.enhance` sets it up. A click in the preview is matched back to
the field whose text it shows, by comparing the clicked element's text with
the draft's. On the Design page it is matched by the site's classes instead
(`DESIGN_PICKS` in `editor.js`), to the color that paints the part.

**Repository work runs in its own thread.** Importing a bundle and writing
static deltas take seconds to minutes, and an OSTree repository takes one
writer at a time. A request only queues a `Job` and answers; `jobs.py` runs
them in order and records each one's log. A job interrupted by a restart is
marked failed, not rerun: its release may be half imported.

**Flatpak's own tools do the repository work.** `flatpak build-import-bundle`
unpacks a bundle into a staging repository, `flatpak build-commit-from` signs
it into the served one under its channel's ref, and `flatpak build-update-repo`
signs the summary, writes static deltas and prunes. Promotion and rollback are
`build-commit-from` again from a different source. Every commit is stamped
with the current time, because Flatpak refuses an update older than what is
installed, which a rollback would otherwise be. Withdrawing a live build is a
rollback to the build before it; with none, the ref is deleted and the next
summary prunes its commits.

**Packages are what dnf and apt say they are.** An RPM or a Debian package
carries its own name, version and architecture, and the package manager
installs the highest version by its own rules, whatever order they were
uploaded in. So the live package is computed with rpm's and dpkg's version
comparisons (ported to Python, packages.py), not taken from the latest
upload, and the site never names a version the repository wouldn't install.
Since neither dnf nor apt downgrades on its own, there is no rollback for
packages; withdrawing is the only way back, and the admin says what it
does and doesn't do. dnf's index comes from `createrepo_c`, which knows the
format's details; apt's `Packages` and `Release` are plain text, written
from the control paragraph stored at upload, so indexing needs no tool and
the index is served by hash, which keeps a client between two updates
consistent. Every RPM is signed with the repository's key on the way in, so
one key in the `.repo` file covers packages and index alike. Package jobs go
through the same job thread as Flatpak ones: one writer, one log.

**Snaps are downloads with a feed.** snapd has one store built into it,
Canonical's, and no way to add another, so there is no repository to write as
for dnf and apt, and no signature it would check: a snap from anywhere else is
installed with `snap install --dangerous`. The next version installs over it
the same way and keeps its data and connected interfaces. What Flatout can add
is knowing: `/snap/<remote>.json` lists the newest file for each architecture
with its SHA-256, for the app to compare itself with, which also counts
installs the way the other formats' update checks do. A snap is a squashfs
image, so `unsquashfs -cat` reads its `meta/snap.yaml` without unpacking the
rest. Versions are ranked with dpkg's rules with a hyphen before a letter read
as `~`, since `1.4.0-beta.1` is how a snap writes a beta and snapd has no order
of its own.

**AppImages are told where to update from.** An AppImage names its update
source in its own runtime, a 1024-byte ELF section, as `zsync|<address>`;
Gear Lever, AppImageLauncher and AppImageUpdate read it. Flatout writes that
line into each upload, pointing at an address that always serves the newest
zsync file of the AppImage's name and channel, and only then makes the zsync
file (`zsyncmake`), so its SHA-1 is the file's as served. The section is
plain text made for this, so nothing else in the file moves. That zsync's URL
is rewritten on each request to the exact version, under `/appimage/<id>/`,
which never changes, so a client between two releases fetches the blocks its
checksums describe. A promoted AppImage is copied, not linked, and pointed at
its new channel. A signed AppImage is left alone: the signature covers the
section.

**Mac apps are signed here, and the appcast is written per request.**
Sparkle checks every update against an Ed25519 key whose public half is in
the app, so Flatout keeps the private half (`DATA_DIR/sparkle/`, the 32-byte
seed in base64, the form Sparkle's `generate_keys -x` exports) and signs each
upload once, storing the signature with the package. The appcast holds
nothing that isn't in the database, so it is written on each request, like
the install files. Sparkle compares `CFBundleVersion`, so that is what is
read from the upload and what ranks a Mac app's builds (Sparkle's comparator,
ported); a disk image's file system needs 7-Zip to read, the rest is
Python's own zip, tar, plist and XML modules. The stable feed has no beta
items at all rather than items tagged with `<sparkle:channel>`, which
Sparkle 1 ignores; the beta feed has both channels, so testers move on to
the release, unless the beta is an app of its own: Sparkle only installs an
app with the running one's name or bundle identifier, so that beta's feed
leaves out the stable app's builds.

**Windows apps share the Mac apps' key and feed.** WinSparkle reads Sparkle's
appcast format and checks the same Ed25519 signature over the whole file, so a
Windows upload is signed once with the Sparkle key, stored with the package,
and listed in a feed of its own (`/winsparkle/`) written per request by the
same code as the Mac one; one key to keep, and a key change signs both again.
WinSparkle compares the app's own version with the item's, so the version read
from the upload, or given with it, is the one that ranks the builds
(Sparkle's comparator again). An `.exe` is read here: its PE header gives the
machine and its VERSIONINFO resource the version, walked through the section
table in Python, with nothing to run. An `.msi` is a compound file whose
tables need a real reader, so `msiinfo` (msitools) gives its `Property` table
and summary information. Each item names the Windows it is for in
`sparkle:os`, which is the app's processor, not the installer's: the usual
installers are 32-bit programs whatever they install, so a file name that
says x64 or arm64 wins over a 32-bit installer's own header.

**One gunicorn worker, eight threads.** The job thread and the housekeeping
thread must each exist exactly once, and SQLite is happiest with one writing
process. Threads carry the concurrency.

**SQLite in WAL mode.** Readers don't wait for the writer, and
`busy_timeout` makes a writer wait for the lock instead of failing. The
sqlite3 driver's own transaction handling is turned off on connect and
SQLAlchemy emits `BEGIN` itself, so savepoints roll back as they should.

One case `busy_timeout` doesn't cover: a transaction that has only read can't
start writing once another connection has written since, and SQLite refuses
at once. So the job thread begins its transactions with `BEGIN IMMEDIATE`
(the write lock up front) and ends them before every long wait, in
`repo.run()` and before a download (`models.end_worker_transaction`). A
request that takes in a large file does the same by hand: the upload endpoint
ends its read before receiving the bundle and writes its row after storing it.
Any request that queues a job or writes rows for one ends its read first too
(`jobs.enqueue`, `api._write_fresh`): the job thread is often still publishing
the file uploaded just before.

**No migration framework.** Schema changes are steps in `_migrate()`: an
`ALTER TABLE` guarded by a column check, run at every boot, safe to run twice.
New tables come from `create_all`.

**Server-rendered HTML, plain JavaScript.** Jinja renders every page. `app.js`
is the admin shell (dialogs, settings, toasts); `editor.js` builds the site
editor and the media library from the schema; `admin.js` runs the release,
signing, installs and API pages. The public site has its own small `site.js`.
Nothing is compiled.

**Uploads are named by their content.** A media file is stored under a hash
of its bytes and served with a year-long cache: a new file is a new address.
Its type comes from its first bytes, not its name; an SVG with script in it
is refused, and SVGs are served with a sandboxing policy in case one is
opened directly.

**Install numbers without telemetry.** Every installed copy fetches the
repository summary on each update check, and a commit's `.commitmeta` once
per download. Counting distinct requesters per day, by a salted hash that
changes daily, gives the installs in use and each release's uptake.

**JSON errors for the API, pages for people.** Requests under `/api/` and
`/mcp`, or that sent `X-CSRF` or JSON, get `{"error": "..."}`; anything else
gets a page: the site's own 404 in its theme for public addresses, the admin's
error page elsewhere.

**Two kinds of setting.** Environment variables are fresh-install defaults.
Anything changed while Flatout runs is a row in `settings`, and the stored
value wins: the app ID, the remote name, the public address, the runtime
repository, the prune depth, the signing key's fingerprint. What the
repository needs lives there rather than in the site document, so it takes
effect at once instead of on the next publish, and the site document only
describes the website.

**The changelog is the single record.** A release's notes on GitHub are drafted
from its section of `CHANGELOG.md`, and the About section links to them, so the
app carries no copy. GitHub is asked for a newer release only when an admin
presses Check for updates.

**The first account is the admin.** No seeded account, no default password.
While there are no accounts every page goes to `/setup`, and the API and MCP
answer 503.

## A request

1. `ProxyFix` rewrites the client address, scheme and host, if `TRUST_PROXY`
   is set.
2. `steer_to_setup` sends everything to `/setup` while there are no users.
   Static files, `/healthz` and the repository are exempt.
3. `check_csrf` rejects a mutating request authenticated by the session
   without its token. Bearer-token and MCP requests are exempt: no browser
   sends those on its own.
4. The route runs. Admin pages need a session; API routes take a session or a
   token (`api.needs`); the public site and the repository are open.
5. `headers` adds `no-store` to HTML and the security headers. Frames are
   refused, except the editor's own preview of the draft.

## Where state lives

| | |
| --- | --- |
| `DATA_DIR/flatout.db` | Accounts, settings, the site document and its revisions, media, release and package records, jobs, tokens, install counts |
| `DATA_DIR/media/` | Uploaded images and fonts |
| `DATA_DIR/repo/` | The OSTree repository clients pull from |
| `DATA_DIR/staging/` | Scratch space for unpacking bundles |
| `DATA_DIR/gnupg/` | The signing key |
| `DATA_DIR/bundles/` | Uploaded bundles, for the download button |
| `DATA_DIR/packages/` | The dnf repository (`rpm/`), the apt archive (`deb/`), snaps (`snap/`), AppImages and their zsync files (`appimage/`), Mac apps (`macos/`), other downloads (`files/`), and uploads waiting for their job (`incoming/`) |
| `DATA_DIR/sparkle/` | The Sparkle key Mac builds are signed with |
| `DATA_DIR/.secret_key`, `.stats_salt` | Generated secrets |
| `DATA_DIR/backups/` | The newest backup made in Settings, waiting to be downloaded |
| `DATA_DIR/uploads/` | Bundles arriving in pieces, until their release is made |
| `DATA_DIR/restore/` | A backup arriving in the setup wizard, and what it unpacks to |

`DATA_DIR` is `/data` in Docker and `./var` locally. A backup (Settings >
Backup) is that directory, less `staging/`, `uploads/`, `backups/` and
`restore/`, with a consistent copy of the database (see
[DOCUMENTATION.md](DOCUMENTATION.md#backups)).
