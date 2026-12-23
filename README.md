<p align="center">
  <img src="flatout/static/img/icon.png" width="120" alt="Flatout logo">
</p>

<h1 align="center">Flatout</h1>

<p align="center">
  A self-hosted Flatpak, AppImage, DEB, RPM, macOS and Windows repo builder.
</p>

<p align="center">
  <a href="https://hyprlab.co">Website</a> ·
  <a href="docs/FEATURES.md">Features</a> ·
  <a href="docs/DOCUMENTATION.md">Documentation</a> ·
  <a href="https://github.com/hyprlab/flatout/releases">Releases</a> ·
  <a href="https://hub.docker.com/r/hyprlab/flatout">Docker Hub</a>
  <br>
  <img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-blue">
</p>

<p align="center">
  <img src="data/repo/screenshot-site.png" width="49%" alt="The site editor with the homepage's sections on the left and a live preview of the draft on the right">
  <img src="data/repo/screenshot-installs.png" width="49%" alt="The Installs page with estimated installs, the latest stable and beta and the installs checking for updates each day">
</p>

---

Flatout publishes a Linux app, and its Mac and Windows versions, from one
Docker container. It runs signed Flatpak, dnf and apt repositories, serves
snaps, AppImages, and Sparkle and WinSparkle appcasts that let the app update itself,
and gives the app a homepage that you edit in the browser or turn off. Upload
a file and the update reaches every install.

## Features

- Flatpak's own tools import each bundle, sign it and publish it with static
  deltas. Installs update through GNOME Software, KDE Discover or
  `flatpak update`.
- RPMs and DEBs go into signed dnf and apt repositories, and installs update
  with `dnf upgrade`, `apt upgrade` or the system's software app.
- Snaps get the commands that install them, and a feed the app can check to
  say a new version is out. snapd itself only updates from Canonical's store.
- AppImages check your site for updates and get zsync files, so
  AppImageLauncher and AppImageUpdate fetch only the blocks that changed.
- Mac apps (`.dmg`, `.pkg` or a zipped `.app`) and Windows apps (`.exe` or
  `.msi`) are signed and listed in Sparkle and WinSparkle appcasts, so they
  update themselves.
- Drop every file of a version on the Releases page and Flatout puts each one
  where its format belongs. Any other file, such as a tarball, gets a download
  address that stays the same.
- Stable and beta channels in every format. A beta is promoted to stable
  without uploading it again, and a version can be withdrawn in every format
  at once.
- The homepage's text, sections, colors, fonts and images are edited in the
  browser, with a live preview of the draft. Nothing goes live until you
  publish.
- Guides written in the admin are published at `/docs`, and a release notes
  page lists every release in the repository.
- The install files, download buttons and install commands follow the
  current release, key and address.
- Install numbers come from ordinary repository traffic, and the app reports
  nothing.
- An API and an MCP server with scoped tokens for CI and AI agents.
- Encrypted backups of everything, which a fresh install's setup can restore.

**[All features →](docs/FEATURES.md)**

## Installing

Flatout needs Docker with Docker Compose:

```sh
mkdir flatout && cd flatout
curl -O https://raw.githubusercontent.com/hyprlab/flatout/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/hyprlab/flatout/main/.env.example
docker compose up -d
```

Then open http://localhost:8102. The first visit opens the setup wizard and
the admin walks you through the rest. Every setting in `.env` is optional. A
public site needs a reverse proxy with HTTPS in front of it, and
`TRUST_PROXY=1` and `SESSION_COOKIE_SECURE=1` in `.env`
([how](docs/DOCUMENTATION.md#behind-a-reverse-proxy)).

Releases are uploaded in the admin under Releases, or from CI with a token
([publishing from CI or an agent](docs/DOCUMENTATION.md#publishing-from-ci-or-an-agent)).
[The .env file](docs/DOCUMENTATION.md#the-env-file),
[updating](docs/DOCUMENTATION.md#updating) and
[backups](docs/DOCUMENTATION.md#backups) are covered in the documentation.

## Documentation

| | |
| --- | --- |
| [Features](docs/FEATURES.md) | The full feature list |
| [Documentation](docs/DOCUMENTATION.md) | Setup, the site, releases, packages, the API and MCP, configuration and backups |
| [Architecture](docs/ARCHITECTURE.md) · [Design system](docs/DESIGN.md) | How the pieces fit and why, the admin's components and the site's theme tokens |
| [Contributing](docs/CONTRIBUTING.md) · [Releasing](docs/RELEASING.md) | Commits, prose style and tests, and how a release is made |
| [Security](docs/SECURITY.md) · [Credits](docs/CREDITS.md) | Reporting a problem, and who made what |
| [Changelog](CHANGELOG.md) | What changed in each release |

## Privacy

Everything Flatout stores stays in its Docker volume: the database, the
uploads, the repositories and their signing keys. Install numbers store no
address: each is hashed with a secret and the day, and the hashes are deleted
after 60 days. Flatout makes no requests of its own except to Cloudflare to
confirm a sign-in when Turnstile is on, to GitHub when an admin presses Check
for updates, to a Flatout Hub when one is set, and to fetch a release from an
address you give it. There is more in
[Install numbers](docs/DOCUMENTATION.md#install-numbers).

## AI notice

Flatout is built by a human maintainer who uses generative AI as a development
tool. The maintainer decides what gets built, reviews the results, tests every
release and signs off on everything that ships. The app itself contains no AI
and makes no requests to AI services.

Bug reports and pull requests are welcome whether or not AI tools were
involved, and everything merged is reviewed by a person.

## Contributing

Flatout is maintained by Hyprlab with the help of the open source community.
Bug reports, feature requests, design feedback, packaging and code are all
welcome, and a clear bug report is often as useful as a patch.
**[How to contribute →](docs/CONTRIBUTING.md)**

## Contact & support

- Website: [hyprlab.co](https://hyprlab.co)
- Issues: [github.com/hyprlab/flatout/issues](https://github.com/hyprlab/flatout/issues)
- Email: [hyprlab@proton.me](mailto:hyprlab@proton.me)
- Security issues: see [SECURITY.md](docs/SECURITY.md)
- [Buy me a coffee](https://buymeacoffee.com/hyprlab)

## License

Flatout is free software, licensed under the **GNU Affero General Public
License v3.0 or later** ([AGPL-3.0-or-later](LICENSE)). The fonts it bundles
are listed in [docs/CREDITS.md](docs/CREDITS.md).

© 2026 Hyprlab
