# Features

Everything Flatout does. The [README](../README.md) has the short version, and
[DOCUMENTATION.md](DOCUMENTATION.md) covers setting things up.

**Contents**

- [Formats](#formats)
- [Releases](#releases)
- [The homepage](#the-homepage)
- [Install numbers](#install-numbers)
- [Automation](#automation)
- [Running it](#running-it)

## Formats

- Flatpak: Flatpak's own tools import each bundle, sign it and publish it with
  static deltas. Installs update through GNOME Software, KDE Discover or
  `flatpak update`. You can bring back an earlier build or end a channel with
  a message to its users.
- RPM: an uploaded `.rpm` is signed with the repository's key and added to a
  signed dnf repository. Installs update with `dnf upgrade` or the system's
  software app.
- DEB: an uploaded `.deb` goes into a signed apt repository. The `.sources`
  file people add carries the key inside it. Installs update with
  `apt upgrade` or the system's software app.
- Snap: an uploaded `.snap` is offered with the commands that install it and
  connect its interfaces. snapd takes updates only from Canonical's store, so
  each channel has a small feed the app can check to say a new version is out.
- AppImage: each upload is told to check your site for updates and gets a
  zsync file. Gear Lever, AppImageLauncher and AppImageUpdate bring each new
  version. The last two fetch only the blocks that changed.
- macOS: a `.dmg`, `.pkg` or zipped `.app` is signed with the site's Sparkle
  key and listed in its appcast, so the app updates itself with Sparkle.
  Flatout reads the build number from the app.
- Windows: an `.exe` or `.msi` is signed with the same key and listed in a
  WinSparkle appcast, so the app updates itself with WinSparkle. Flatout reads
  the version and processor from the file.
- Other downloads: any other file such as a tarball is offered as a download
  at an address that stays the same.

## Releases

- One place to upload: drop every file of a version on the Releases page.
  Flatout works out each file's format and puts it where it belongs.
- Stable and beta channels in every format. Promote a beta to stable without
  uploading it again or withdraw a version in every format at once.
- Install files that write themselves: the `.flatpakref`, `.flatpakrepo`,
  `.repo` and `.sources` files, the download buttons and every command in the
  install dialog follow the current release, key and address.
- Release notes from the repository: the homepage shows the newest releases
  and a release notes page lists them all, sorted by version and filtered by
  channel.

## The homepage

- A homepage you edit in the browser. Change every section's text, which
  sections show and in what order. Set the colors for light and dark, the
  fonts, the type size and the images.
- A live preview shows the draft and nothing goes live until you publish.
- You can also turn the site off and keep only the repositories.
- Documentation pages: write guides in the admin and publish them at `/docs`,
  with a sidebar by category, search and a list of each guide's headings.

## Install numbers

- Install numbers without telemetry. They come from ordinary repository
  traffic and the app reports nothing.

## Automation

- An API and an MCP server with scoped tokens for CI and AI agents. Scripts
  and AI agents can do all of it through them.

## Running it

- One Docker container and one volume.
- Encrypted backups of everything. A fresh install's setup can restore them.
- Accounts, a first-run setup wizard, Cloudflare Turnstile for sign-in, and
  light and dark themes.
