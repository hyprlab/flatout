# Changelog

All notable changes to Flatout are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## Unreleased

## [2.30.3] — 2026-12-29

### Changed
- The interface kit shared by the Hyprlab apps is updated. Nothing in Flatout looks or works differently

## [2.30.2] — 2026-12-29

### Changed
- Sign out asks first, just above your name in the sidebar

## [2.30.1] — 2026-12-23

### Fixed
- Flatout and another app at the same address on a different port no longer sign each other out. Everyone signs in once more after this update

## [2.30.0] — 2026-12-23

### Added
- Snaps: upload a `.snap` for the stable or beta channel and Flatout offers it at `/download/<name>-<arch>.snap`, with a Snap tab in the site's install dialog, promotion, withdrawal and download counts like the other formats. snapd only updates snaps from Canonical's store, so each channel also has a feed, `/snap/<remote>.json`, that an app can check to say a new version is out.
- Install dialog: Interfaces to connect lists the plugs snapd leaves unconnected, and the dialog adds a `snap connect` command for each.

## [2.29.1] — 2026-12-18

### Fixed
- A switch inside a form field is drawn like any other switch, without a text field's border, padding and focus ring.

## [2.29.0] — 2026-12-17

### Changed
- The admin's look now comes from the Hyprlab UI kit, shared with the other Hyprlab apps: field labels in sentence case, 38px fields with 14px text, the kit's segmented controls and dropdown arrows, a neutral fill under the account card, and a sign-in page without a card around it. Color values in Design are set in a monospace font. The public site is unchanged.

## [2.28.2] — 2026-12-15

### Changed
- The account card at the foot of the sidebar fills with the accent under the pointer instead of underlining the name, and the dark theme's accent is now yellow.

## [2.28.1] — 2026-12-15

### Changed
- The admin's accent is slate in the dark theme too, in place of yellow.
- The account sits in a card at the foot of the sidebar, with the light and dark switch beside Settings and Sign out; the switch has left the bar at the top of each page.
- Buttons in the admin have a new look: bordered by default, with the main action filled.

## [2.28.0] — 2026-12-11

### Added
- Admins can check GitHub for a newer Flatout release in Settings > About, or through the API and MCP. Flatout never checks by itself.

### Changed
- A new Flatout icon in the admin, the sign-in and setup pages, the browser tab and the "Powered by Flatout" credit.
- Settings > About is a single plain column: the version, the license, the credit, and links to the release notes on GitHub, the source code and the issues, in place of the changelog and the list of technologies.

## [2.27.3] — 2026-12-11

### Changed
- The admin's light mode accent is a softer slate, #555577.

## [2.27.2] — 2026-12-10

### Fixed
- On phones, long links and commands in release notes and docs break onto the next line instead of making the page scroll sideways.
- On phones under 360 pixels wide, the menu button stays on the screen beside a long header button.

## [2.27.1] — 2026-12-10

### Fixed
- The More projects panel no longer runs off the side of a phone when its homepage link and button don't fit side by side. The link gets a row of its own.

## [2.27.0] — 2026-12-10

### Added
- A public app card at `/api/v1/public/app`: the app's name, tagline, images, theme colors, links, source repository, newest versions, recent release notes, formats, feature cards and pages, from the live site, for a Flatout Hub or anything else that lists the app.
- Settings > Flatout Hub: with a Hub's address, publishing the site or a build tells the Hub to read the app again, and the footer's Other projects can list the Hub's apps (From Flatout Hub), kept up to date.

### Fixed
- The More projects panel scrolls inside on a screen too short for the whole list, instead of running off its top.
- Content > Cookie notice can be changed on a site last saved before 2.24.0. Its switch and fields did nothing there.

## [2.26.0] — 2026-12-09

### Added
- Design > Code and command boxes: a border color for code boxes, and colors for the coloring of code blocks by language (comments, strings, numbers, keys and keywords), for light and dark.

## [2.25.0] — 2026-12-09

### Added
- The footer's Made by line can show the maker's icon beside their name, written in the headings' font and colored for light or dark mode, instead of a logo picture.

## [2.24.0] — 2026-12-09

### Added
- A cookie notice: a banner with Accept and Decline and a link to the privacy policy, across the bottom or in a corner, with a Cookie settings link in the footer to change the answer.
- The More projects panel can link to the developer's homepage from its lower left corner, set under Other projects with a label, a link and an icon, such as hyprlab.co with its mark.

## [2.23.0] — 2026-12-08

### Added
- While an app has a beta but no release yet, the install guide's download button offers the beta, whether or not a Beta channel section is on the page, with an optional note under its introduction. Once the first release is out, it offers that instead with nothing to change, and the Beta channel section steps aside until then.
- The Beta channel section can hide itself while the newest release is as new as the newest beta (Hide once the release catches up), and comes back with the next beta.

### Changed
- An installed beta AppImage moves on to the release of the same name once that is newer than the newest beta, as Mac and Windows betas already do.

## [2.22.0] — 2026-12-07

### Added
- What's new and the release notes page show packages' versions and notes as well as Flatpak releases, so an app published only as AppImages, Windows installers or other packages has its release history on the site.

## [2.21.0] — 2026-12-07

### Changed
- The introduction of a Feature cards section has no length limit.

## [2.20.4] — 2026-12-07

### Fixed
- On a phone, a hero with a screenshot and a long fade now blends fully into
  the section below it instead of ending at the window with a hard edge.

## [2.20.3] — 2026-12-07

### Changed
- The About section's tagline names Windows among the formats: "A
  self-hosted Flatpak, AppImage, DEB, RPM, macOS and Windows repo builder".

## [2.20.2] — 2026-12-07

### Changed
- The Coming soon, Maintenance and Off pages no longer show the badge with
  the pulsing dot above the title.

### Fixed
- Links in the legal line at the foot of the Coming soon, Maintenance and
  Off pages, such as the Flatout credit, now take the line's text color with
  an underline, so they stay readable when the accent color matches the
  page.

## [2.20.1] — 2026-12-07

### Changed
- The Coming soon, Maintenance and Off pages no longer draw an outline
  around the app icon.

### Fixed
- Links in the footer's legal line, such as the Flatout credit, now take
  the line's text color with an underline, so they stay readable when the
  accent color matches the footer.

## [2.20.0] — 2026-12-07

### Added
- The Beta channel section can show everything the install guide does: the
  app icon, what you'll need, the distro guide, and the closing text and
  buttons. Each part shows the install guide's own content, the beta's own,
  or nothing. A beta section from before shows none of them until chosen;
  a new one starts with the install guide's.

## [2.19.0] — 2026-12-07

### Added
- An app published as AppImages, Windows installers or other packages, with
  no Flatpak, gets the beta section and its install dialog once it has a
  beta. While there is only a beta, the header's button, Download buttons and
  links to `/#install` open the beta's dialog instead of an empty one

## [2.18.0] — 2026-12-07

### Added
- A text or call-to-action section's badge icon can have its own look,
  apart from the site's Badge icons colors: the box and icon colors for
  light and dark, the box's opacity and shading, a border, the shadow, the
  corner rounding and the size. It starts from the site's colors when it
  is turned on.

## [2.17.0] — 2026-12-07

### Added
- The badge icon above a text or call-to-action section's title has its own
  colors under Design, in light and dark: the box, whether it is shaded,
  and the icon.

## [2.16.1] — 2026-12-07

### Changed
- The admin's light mode accent is a darker slate, #373C5F.
- The header's menu button on tablets and phones is just its three lines,
  with no circle, fill or border.

## [2.16.0] — 2026-12-06

### Changed
- In light mode the admin's accent is slate instead of yellow, for the
  Publish button, switches, focus rings, the chosen sidebar row and the
  outline in the editor's preview, so they read clearly on white.
- The bar marking the current page in the admin's sidebar and settings
  sits halfway between the highlighted row and the window's edge.

### Added
- On the Design page, a click on part of the preview opens the color that
  paints it, such as the hero's background, the announcement pill or a
  secondary button, in the mode the preview shows.
- On tablets and phones the site's header shows a menu button: its links,
  icon links and light/dark switch open in a menu under the header, and
  the download button stays in the bar. Before, the links were hidden.

## [2.15.0] — 2026-12-06

### Added
- Button shadows under Design can be set to Custom, with the offsets, blur,
  spread, color and opacity of the shadow and of the shadow under the
  pointer, for secondary buttons and the hero's secondary buttons.
- The hero's announcement pill has its own text color and a border, with
  its color, opacity and width, under Design.

### Changed
- The button and announcement pill settings under Design name what each one
  sets, such as "Hero secondary button border", in place of "Their border".
- Under Design, the hero's button and announcement settings sit right after
  the hero's colors, and secondary buttons after the other button colors.

## [2.14.0] — 2026-12-06

### Added
- Secondary buttons have settings under Design, in light and dark: their
  background, text and border colors, how opaque the background and the
  border are, and a shadow.
- The hero's buttons can have colors of their own, apart from the rest of
  the site's, with a switch for each mode under Design. The hero's
  announcement pill has its own color and opacity.

## [2.13.6] — 2026-12-06

### Changed
- The chosen guide in the docs sidebar is marked by a short rounded bar set
  just apart from its row, in place of a line along its edge.

## [2.13.5] — 2026-12-05

### Fixed
- After an app is renamed, the end-of-life build that moves installs of the
  old app ID to the new one no longer brings up the warning that the site
  doesn't show those releases. Its details say which app ID it moves
  installs to.

## [2.13.4] — 2026-12-05

### Fixed
- Thumbnails in the media picker show at full size in Safari and Firefox
  again; they had collapsed to a thin strip.

## [2.13.3] — 2026-12-04

### Changed
- A new site starts with shorter wording. The install dialog names its
  formats Install via Flatpakref, Full Flatpak download, Fedora package and
  Debian and Ubuntu package, leaves out the version line and the text above
  each format's buttons, and offers a Using Bazaar? tip in place of adding
  the repository as a format of its own. The beta section, the install
  guide's requirements, the page not found, the privacy and terms pages and
  the footer's credit start with plainer text, and a word on reporting bugs
  closes the install guide in place of a separate section. Existing sites
  keep their own text.

## [2.13.2] — 2026-12-04

### Changed
- Dragging a homepage section in the site editor lifts it under the pointer.
  The other sections slide aside as it passes, and an outlined slot shows
  where it will land. Escape puts it back.

## [2.13.1] — 2026-12-04

### Fixed
- The footer's other projects show each description in full. Beside their
  icons they get wider columns, and phones list them one to a row with the
  words beside the icon. The panel also keeps to the footer's width when its
  button is not at an edge of the page.
- The footer's More projects button is the same size as the footer's other
  buttons.

## [2.13.0] — 2026-12-04

### Added
- The footer can show your other projects: a button that opens into a panel
  of their icons, names and short descriptions, each opening in a new tab. The
  names can sit under the icons or beside them. Set them under Footer, Other
  projects, in the site editor.

### Fixed
- A call to action section without introduction text has its buttons spaced
  from the heading as they are when it has one.

## [2.12.0] — 2026-12-04

### Added
- The beta's install dialog can have settings of its own, under Beta install
  dialog in the site editor: which formats it offers, their names, text and
  tips, its title and its small print. The preview shows it, and while only a
  beta is published the install dialog's preview shows the beta's dialog
  instead of saying there is no release yet.

### Security
- cryptography 51.0.1, which fixes the advisories published against 46.0.5
  (among them GHSA-537c-gmf6-5ccf)

## [2.11.0] — 2026-12-04

### Added
- Screenshot sections choose the frame around their pictures: the panel
  color as before, the card color, the accent, one of the six palette colors,
  or no frame at all.

## [2.10.0] — 2026-12-03

### Added
- Every homepage section but the hero can have a tinted background: feature
  cards, screenshots, the highlight band, the install guide, what's new and
  questions join the sections that had it. People sections, always tinted
  until now, can turn it off.

## [2.9.0] — 2026-12-03

### Added
- A click on any part of the editor's preview opens that part in the editor,
  scrolled to the field that holds it. Ctrl or Cmd and a click acts as it
  would for a visitor.
- Feature cards have a link of their own, set at the foot of the card so the
  links of cards side by side line up.
- Every text box of more than one line takes Markdown and basic HTML tags:
  introductions, subheadings, captions, notes, guide summaries, and the
  messages of the page-not-found and site status pages.

### Changed
- The editor's preview shows text as it is typed, without reloading,
  flashing or losing its place.

## [2.8.0] — 2026-11-29

### Added
- Documentation pages at `/docs`, written under Docs in the admin: guides by
  category with a sidebar, search, a list of each guide's headings, callouts,
  and code blocks with coloring and a copy button.
- A Docker section for the homepage: a card per container image beside a
  code box to copy.
- The hero can have a gradient or a soft glow behind it, put its screenshot
  beside the text, and set words of its headline in italic.
- The image is also tagged with its major version, such as `:2`, which
  follows every release that needs nothing done by hand.
- Windows apps: upload an `.exe` or `.msi` under Releases and it is offered in
  the install dialog, with a WinSparkle appcast the app updates itself from.
  The version and processor are read from the file.

## [2.7.0] — 2026-11-12

### Added
- A color for the border of a card or screenshot under the pointer, under
  Design. A site made before keeps the shade it showed.

## [2.6.0] — 2026-11-12

### Added
- Hover has a color of its own under Design, apart from panels. A site made
  before keeps its hover as it was, in its panels color.

### Changed
- Design shows one set of colors at a time, with a switch between light and
  dark at the top of Colors; the preview follows the mode being edited.

## [2.5.0] — 2026-11-12

### Added
- A color for the chosen option in the install dialog, under Design, for light
  and dark. A site made before keeps the shade it showed.

### Changed
- The install dialog's Mac icon is 96 px wide at every screen size.
- The install dialog leaves more room between a download button and the
  version, machine and size under it.
- The install dialog's list of formats and the chosen one's instructions sit
  further from the line between them.
- The install dialog's small print sits further below the formats.
- The install dialog's download buttons keep their shadow on hover.

### Fixed
- The install dialog's download buttons no longer cut off the bottom of
  letters such as g and y in a file's name.

## [2.4.1] — 2026-11-12

### Changed
- The install dialog's Mac icon shows above the Mac app's instructions, a
  quarter larger than the app icon, and the dialog's own icon stays the app
  icon.

## [2.4.0] — 2026-11-12

### Added
- A Mac icon for the install dialog: upload it under Content > Install dialog >
  macOS, and the dialog shows it in place of the app icon while macOS is
  chosen.

### Changed
- The admin's hovered and chosen controls, chips and cards are filled with
  neutral grey instead of a yellow wash, in both themes. The yellow border or
  bar beside a chosen one still marks it.

## [2.3.2] — 2026-11-11

### Fixed
- The install dialog's macOS entry shows its machines as chips, Apple silicon
  and Intel, like the other formats. A universal build shows both.
- The install dialog's chips no longer depend on the Flatpak releases: every
  format names the machines its own files are built for, even on a site with
  no Flatpak release or with one for a single machine.

## [2.3.1] — 2026-11-11

### Fixed
- A Mac beta published as an app of its own, with its own bundle identifier,
  is no longer offered the stable app's builds in the beta appcast. Sparkle
  can't install another app's file, so the beta downloaded the stable release
  at every check and failed to install it.

## [2.3.0] — 2026-11-11

### Added
- Mac apps: upload a `.dmg`, a `.pkg`, or a `.zip` or tarball with the `.app`
  inside, and Flatout signs it for Sparkle and lists it in an appcast at
  `/sparkle/appcast.xml`, so the app updates itself from the site. A beta
  appcast at `/sparkle/appcast-beta.xml` carries both channels. Flatout reads
  the build number, version, lowest macOS and processors from the app.
- Repository > Signing and addresses has the Sparkle key: the public key and
  the lines for the app's `Info.plist` to copy, a backup of the private key,
  and importing the key an app already trusts from `generate_keys -x`.
- The install dialog offers the Mac app, chosen first for visitors on a Mac,
  and the Installs page counts Macs checking the appcast.
- The API takes a Mac app's `build` and `minimum_system_version` when the file
  doesn't say them, and the MCP server can create the Sparkle key.

### Changed
- The About section's tagline names macOS among the formats: "A self-hosted
  Flatpak, AppImage, DEB, RPM and macOS repo builder".

## [2.2.1] — 2026-11-04

### Changed
- The About section's tagline names every format Flatout publishes: "A
  self-hosted Flatpak, AppImage, DEB and RPM repo builder".

### Fixed
- The release notes page is as wide as the site's header and footer. It was
  held to the narrower column of a text page.

## [2.2.0] — 2026-11-03

### Added
- Release notes pages: under Pages, a page can show every release and its
  notes after its text, sorted by version, newest or oldest first, and
  filtered to stable or beta. Every site gets one at `/releases` (or
  `/release-notes` if that address is taken), and the What's new section
  links to it with a button whose label is set in the editor.

## [2.1.0] — 2026-11-02

### Changed
- In the site editor, a section's or page's header (the back arrow, its
  name, duplicate and delete) stays at the top of the panel while its
  fields scroll.

### Fixed
- The header's light/dark switch shows when the site is set to always light
  or always dark. The chosen mode is where visitors start, and they can
  switch from it; turn the switch off to keep the site in one mode.

## [2.0.1] — 2026-11-01

### Changed
- The setup wizard's welcome names every kind of package Flatout serves:
  Flatpak, dnf, apt and AppImage.

## [2.0.0] — 2026-10-29

### Added
- Every way to install in the install dialog has the same fields: its name,
  text above and below its buttons (or commands), and any number of folded
  tips, each with a title, text and a command to copy. `{command}` in a tip
  is that format's own install command. A site's text moves across on
  upgrade: descriptions and leads above, after-texts below, the install
  file's tip and the terminal wording into tips. The API names the new
  field for an old one; a whole document in the old shape still saves.
- In the site editor, the install dialog's fields fold by format, each fold
  named as the site names the format. Opening one shows that format in the
  preview, and it stays open while the editor is.

### Changed
- The install file's button is named after the file, like every other
  download button. A package's files follow its commands without a heading.

### Removed
- Breaking for API clients: the install dialog's old per-format fields are
  gone from the site document, replaced by the shared ones above. A GET
  returns only the new names, and a PATCH or PUT that sets an old one, such
  as `install.bundle_desc`, is refused with a 422 naming its replacement. A
  whole document in the old shape is still converted when it is saved.

### Fixed
- A list item added in the site editor opens, ready to fill in.
- An address with a trailing slash, such as /admin/, goes to the one without
  it instead of answering that there is nothing there.
- Typing in the install dialog's fields in the site editor no longer loses
  the caret each time the preview reloads and reopens the dialog.

## [1.14.5] — 2026-10-29

### Fixed
- The beta's install dialog shows the beta section's icon, when it has one,
  rather than the app's.

### Changed
- On a desktop, a thin line divides the install dialog's list of formats
  from the chosen one's downloads.

## [1.14.4] — 2026-10-29

### Fixed
- On a phone, a hero that fades into the page with a screenshot started the
  fade behind its buttons and badges, and their white text vanished into it.
  The copy now stays on the hero's color and the fade runs behind the window.

## [1.14.3] — 2026-10-29

### Changed
- The beta section's button has 2rem of room above and below it.

## [1.14.2] — 2026-10-29

### Changed
- In the install dialog, a download button turns the site's button color on
  hover, and the formats' names are larger and lighter.

## [1.14.1] — 2026-10-29

### Changed
- More space between the formats in the install dialog's list.
- The install file no longer carries an "Easiest" badge in the install dialog.

## [1.14.0] — 2026-10-29

### Changed
- The install dialog no longer asks which machine you have. Each format's
  instructions offer a download button for every machine it is built for,
  with the file's name, version and size, and the Fedora and Debian
  packages' files are shown rather than folded away. The machine chips
  under each format stay grey, and the instructions no longer repeat the
  format's name above them.

### Deprecated
- The install dialog's "Ask Intel/AMD or ARM" switch and the full download's
  and package files' button wording are no longer used; documents that set
  them still load.

## [1.13.0] — 2026-10-28

### Changed
- The install dialog lists every format with the machines it is built for,
  and shows the chosen one's instructions beside the list on a desktop, in a
  wider dialog, or below it on a phone. The machine is a small switch in the
  header instead of a step of its own; formats it can't take are greyed out.

## [1.12.0] — 2026-10-28

### Added
- The beta section's button opens an install dialog of the beta's own, like
  the release's: a choice of machine, and the beta's install file, bundles,
  repository and dnf and apt packages. A link to `/#install-beta` opens it.
  A switch in the section returns the button to downloading the install file

## [1.11.0] — 2026-10-23

### Added
- The footer's small print can carry links and bold text, written as
  Markdown (`[label](https://…)`) or as plain `<a>` tags

## [1.10.1] — 2026-10-22

### Fixed
- The install dialog no longer greys out a Debian package on the machine it
  is built for: Debian's amd64 and arm64 now match the picker's Intel/AMD
  and ARM, and a package for every machine is never greyed out

## [1.10.0] — 2026-10-22

### Added
- The install dialog's apt option has its own wording, as the dnf option
  does: its name and description, the text before and after the commands,
  and a single-file download with a title, text and button of its own

## [1.9.0] — 2026-10-22

### Added
- Filter the release history by channel, status (live, earlier, withdrawn,
  failed) and format, or find a version by typing it; beside the History
  title, how many releases show out of how many
- Installs by format, on the Installs page: how many installs use the
  Flatpak, the dnf and apt repositories and the AppImages, as shares of all
  of them, with today's update checks
- The Installs page's release numbers can be shown for every format together
  or for one format

### Changed
- The Installs page's Releases and Packages views are one Releases view, and
  the estimated installs count every format

### Fixed
- Uploading several files in a row no longer fails for some of them with a
  server error while the one before is still being published
- A package's first upload, on either channel, gives the other channel an
  empty, signed dnf or apt index, so a package that carries the repository
  files of both channels no longer breaks `dnf` or `apt update` until
  something is published on the second one

## [1.8.0] — 2026-10-12

### Added
- Withdraw a version in every format with one click: its Flatpak builds,
  packages, AppImages and other files all come off the channel at once
- Flatpak builds can be withdrawn too: installed copies go back to the build
  before it the next time they update

### Changed
- Releases and Packages are one Releases page: upload a version's bundles,
  packages and files together, and see each version once in the history with
  all its files

## [1.7.0] — 2026-10-11

### Added
- AppImages update from the site: each one uploaded under Packages is told to
  check this site for new versions, so Gear Lever, AppImageLauncher and
  AppImageUpdate keep it current, the last two fetching only what changed
- An AppImage is published under its file name without the version, such as
  App-x86_64.AppImage, so each new upload takes over the address installed
  copies check
- The install dialog offers the AppImage as its own way to install, with how
  to keep it updated; its wording is editable under Content > Install dialog
- The Installs page counts AppImages checking for updates

### Changed
- AppImages already published as downloads are listed as AppImages, and the
  next upload under the same name replaces them
- Withdrawing an AppImage sends installed copies back to the version before
  it the next time they check for updates

## [1.6.0] — 2026-10-09

### Changed
- The Installs page shows machines by architecture at the top, and puts
  releases, architectures, packages and builds below the chart as one view
  at a time; long tables show their first 10 rows until you ask for all

## [1.5.2] — 2026-10-09

### Changed
- The sign-in and account pages drop the tagline and show Flatout's version
  at the bottom

## [1.5.1] — 2026-10-08

### Fixed
- The editor's preview shows the site's scroll fade-ins: what you scroll to
  fades in as on the live site, and a saved change doesn't replay them

## [1.5.0] — 2026-10-08

### Added
- The hero's screenshot can lean back and straighten as the page scrolls
- Screenshots can sit in one row, each with a width share, joined to the
  section above
- A text section has a width, its buttons under the introduction or after
  the text, and a choice of how it fades in, including heading by heading;
  its introduction takes links and bold
- The beta section can show an icon, hide its version, put its button after
  the text with a note under it, and offer a command in a copy box
- An install guide tab can give its command right after its text, a heading
  for its steps and a closing note; closing blocks pair text with buttons
- The install dialog's wording is editable, with a folded tip under the
  install file and the full download from another address, such as a GitHub
  release asset; a package built for some machines only is greyed out on the
  others
- The footer can have a wordmark of its own
- The page for an address with nothing at it has editable wording
- Custom CSS under Design, added after the theme
- Markdown can center, left-align or set a paragraph in small print, and give
  a heading an anchor to link to
- Solid icons for feature cards

### Changed
- Pages read in one centered column
- Text sections set their paragraphs closer, with plain links and code, as
  the rest of the homepage does
- Pictures keep their room on the page before they load
- Small details follow the site's original design: the announcement's link
  weight, the install dialog's spacing and its rpm and deb badges, the
  warning box's padding, the not-found page's spacing

## [1.4.0] — 2026-10-08

### Added
- The hero can fade into the page below it instead of ending at a straight
  edge: Content > the hero > Fade into the page, with the fade's length

### Changed
- The current page in the sidebar and in Settings is marked by a short bar
  beside its highlight instead of along its edge

## [1.3.0] — 2026-10-08

### Fixed
- Only an admin can export or replace the repository's signing key; before,
  any signed-in account could take it or swap it
- A token owned by a plain account can no longer replace the signing key, and
  only an admin can mint a token with the site or releases scopes; a plain
  account sees and revokes only its own tokens
- Importing a release or a file from a URL refuses addresses on the internal
  network, so an account or a token cannot read it through Flatout
- An import now connects to the very address the check approved, so a DNS
  answer switched between the check and the download cannot target the
  internal network

### Security
- Markdown 3.8.1: a malformed document could abort a request with an
  unhandled exception (CVE-2025-69534)
- Flask 3.1.3 and requests 2.34.2, which fix the advisories published
  against the versions before them
- Sign-in answers in the same time whether the account exists or not, so the
  response time no longer says which emails have accounts
- The sign-in throttle now also caps attempts per address across accounts
  (past forty failures, each account gets three), the remembered failures are
  swept instead of growing forever, and the change-password form shares the
  throttle
- Two browsers finishing the setup wizard (or registration) at the same
  moment can no longer both become the first admin
- Pages now carry a Content-Security-Policy whose script nonce changes with
  every response, so injected markup cannot run even if a sanitizer miss ever
  let it in; `Strict-Transport-Security` is sent when `SESSION_COOKIE_SECURE=1`
- The development server listens on localhost again; `DEV_BIND=0.0.0.0`
  opens it to the local network as before
- `CF-Connecting-IP` is only believed when a trusted proxy is configured
  (`TRUST_PROXY`), so a direct visitor can no longer invent the address
  install counts are keyed by
- A media upload larger than the limit is refused before its body is read,
  and bundle uploads arriving at the same time now count what each still has
  to receive against the free disk; a failed upload frees its space at once
- Importing from a URL checks the announced size and the free disk before
  downloading, refuses a download that stops short of what was announced,
  and never leaves a partial file behind
- A failed job's log shows the failing line instead of a traceback with the
  server's paths, and a chatty job keeps its last 400 lines instead of
  growing the database without bound
- A restore now checks the backup as it unpacks: an entry that isn't a
  file, a folder or a hard link, an implausible file count, or a total that
  would overfill the disk all refuse the restore before it replaces anything
- The database file and its journal companions are now readable only by
  the app's own user, including right after a restore

### Changed
- A new Flatout icon in the admin, the sign-in and setup pages, and the
  browser tab
- New passwords hash with scrypt at OWASP's current work factor (2^17), and
  "Keep me signed in" lasts 30 days instead of a year and is off unless
  ticked
- Markdown-filled links whose placeholders fill to a `javascript:` address
  are refused, the sanitizer closes tags the input left open, and the
  sitemap escapes its URLs

### Added
- The site can be turned off, for an install that only wants the
  repository: Site status > Off shows a short page about the repository at
  the site's address, or sends visitors to another address, while installs
  and updates go on as usual
- CI checks dependencies against the published vulnerability databases
  (pip-audit)

## [1.2.0] — 2026-10-08

### Added
- Packages: RPMs, Debian packages and other files, on the stable and beta
  channels. An RPM is signed and published in a dnf repository at `/rpm/`,
  and a Debian package in an apt repository at `/deb/`, so installs that
  add the repository update with the rest of the system. Anything else, an
  AppImage or a tarball, is offered as a download. The newest version of
  each package is live, older ones stay for a downgrade, and a version can
  be withdrawn or promoted from beta to stable
- `/rpm/<remote>.repo` and `/deb/<remote>.sources`, which add the
  repository in one command, the `.sources` file with its key inside
- The install dialog offers the dnf repository, the apt repository and
  other downloads once something is published there, each with a switch
  under Content > Install dialog; the placeholders `{package_name}`,
  `{rpm_repo_file_url}` and `{deb_sources_url}`
- The Installs page counts installs checking the dnf and apt repositories,
  and each package's downloads
- The API's `/packages` endpoints and the MCP tools `list_packages`,
  `get_package`, `upload_package_from_url`, `update_package`,
  `withdraw_package` and `promote_packages`

### Changed
- The Docker image carries `rpm` and `createrepo-c`, for the dnf repository
- Changing the signing key signs every RPM and package index again

## [1.1.0] — 2026-10-07

### Added
- A beta app ID under Repository > App, for a beta published as a separate
  app (`org.example.App.Beta`) that installs beside the stable one. Its builds
  show as the site's beta and in the beta install file, instead of being
  flagged as another app's

## [1.0.0] — 2026-10-07

### Added
- A homepage for your app, edited in the admin: the app's name, links and
  images; a header and footer; a hero, feature cards, screenshots, a
  highlight band, text, an install guide with steps per distro, a beta
  section, the newest release notes, questions, credits and a call to action.
  Sections can be shown, hidden, reordered, duplicated and added
- Design: every color for light and dark, an icon palette, built-in or
  uploaded fonts, the text size, heading weight, corner rounding and width
- Extra pages at their own address, written in Markdown
- A media library for images and fonts
- A site status: live, maintenance (a "back soon" page, with an optional
  time) or unpublished (a "coming soon" page). A new install is unpublished
  until its first publish. Updates keep reaching installed copies whatever
  the status
- Changes save to a draft with a live preview at desktop, tablet and phone
  widths; publishing makes them live, and every published version can be
  restored
- Repository > App sets the Flatpak app ID the site installs, the remote
  name, the runtime repository and how many builds are kept for rollback;
  they take effect without publishing the site
- A signed Flatpak repository: upload bundles to the stable or beta channel,
  several at once, or give a bundle's address; promote the beta to stable;
  bring back an earlier build; end a channel with a message to its installs.
  Uploads go in 90 MB pieces, so large bundles get through Cloudflare and
  similar proxies
- Apps built for several architectures, one bundle each: every user's
  Flatpak picks their machine's build, and the site and the admin show each
  architecture's version and say when one is behind
- Install files, the repository file, the public key and the newest bundle
  at fixed addresses, written from the current release, key and address
- Install numbers from ordinary repository traffic, without storing any
  address: installs checking for updates per day, an estimate of the
  installs in use, the installs of the latest stable and beta, those on an
  older release, and installs by release, by architecture and for each build
- Encrypted backups of everything under Settings > Backup, restored by a
  fresh install's setup or with `flask restore-backup` on the server
- An API under /api/v1 with scoped, revocable tokens, described in OpenAPI,
  including uploads in pieces for CI behind a proxy
- An MCP server at /mcp, so AI agents can edit the site and publish releases
- A setup wizard that names the app, and a getting-started list in the
  admin whose steps tick themselves, can be ticked or unticked by hand, and
  can be hidden
- Releases and the Overview warn when live releases are for another app ID
  than the site's, which the site and its install files leave out, and say
  how to fix it

