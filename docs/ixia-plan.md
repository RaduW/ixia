# Ixia: plan

Status: **first version built** (2026-12-06): `ixia build` and the player do what sections 3 and 4
describe; see the README for use. Section 6 records what the implementation decided along the way.

## 1. What it is

Ixia turns Markdown and other files into a presentation in the browser. A deck file lists the slides, each
taken from a section of a Markdown file, an image, a diagram or an HTML page, and **each slide is scaled to
fill the screen**: few words come out large, many words come out small, and a slide always fits the screen.

It replaces the way presentations are made today in Obsidian Excalidraw: a frame holds a section (an H2 and
its content), and the slideshow zooms to each frame, so the frame decides the size of everything in it. Ixia
does the same from plain Markdown, without drawing frames by hand.

## 2. The name

The **Ixia** (corn lily) is a flower of the iris family. Iris was the first choice: a flower, the part of the
eye that adjusts to the light (as a slide adjusts its scale to the screen), and the messenger of the Greek
gods (a talk carries a message). But "iris" is used everywhere, so the name went to a short, rarer relative.
It sits with the other nature-inspired projects, Vivarium and Mycelium.

Known uses of the name: Ixia is also a brand of network test equipment (Keysight), and the PyPI package
`ixia` is taken by an unrelated library. As a command, on npm and in Homebrew, the name was free (checked
2026-12-06).

## 3. The core idea

Two stages:

1. **Build** (a Python program): read the deck file, cut out the Markdown sections, collect the resources and
   write a self-contained **presentation directory**.
2. **Show** (the browser): open the directory's `index.html`, straight from disk or through a light web
   server, and present it. Each slide is:
   1. rendered at its natural size: the text as it flows, images, diagrams;
   2. scaled as a whole (a CSS transform) to fill the screen with a margin, keeping its proportions: fewer
      words, larger; more words, smaller. Everything on a slide scales together (text, images, diagrams), like
      an Excalidraw frame; the text isn't reflowed to fit;
   3. scaled again when the window changes size.

### The deck file

The slides aren't cut from the Markdown automatically. A deck file, in **YAML or JSON** (both accepted),
first gives each resource an alias, then lists the slides in order, each referring to **one** resource:

```yaml
resources:
  pre:  my_presentation.md
  img1: img/my-first-image.png
  dia1: my-diagram.mermaid
  ani:  my-animation.html
slides:
  - pre.## Introduction
  - pre.# First Chapter
  - pre.## A note
  - pre.### Another Slide
  - img1
  - ani
```

- **A Markdown section:** `alias.<heading>`, e.g. `pre.## Introduction`. The alias is everything before the
  first `.`, so headings may contain dots.
- **Where a section ends:** at the next heading of the same level or higher. `## A note` runs until the next
  `##` or `#`, so it includes its `###` subsections. In the example, `### Another Slide` is therefore shown
  twice: inside `## A note`, and as a slide of its own.
- **Matching headings is forgiving, within reason:** case, extra spaces, and Markdown emphasis or trailing
  punctuation in the heading don't matter. The first match in the file is used; later ones are ignored. A
  reference that matches nothing stops the build with an error that names the entry.
- **A whole resource:** `alias` alone: an image is shown as an image, a `.mermaid` file as a diagram, an
  `.html` file as an embedded page (an iframe), a Markdown file as its whole text.
- Paths are relative to the deck file.
- The same Markdown file can serve several decks, in any order, and sections not listed stay off the slides
  (notes, drafts).
- One resource per slide for now; combining resources on a slide (a section with an image beside it) may come
  later.

### Images inside Markdown

Both forms are supported, and the build copies every image it finds into `assets/`:

- **`![alt](img/x.png)`**: the path is relative to the Markdown file.
- **`![[x.png]]`** (Obsidian): looked up by file name, first next to the Markdown file, then anywhere in the
  vault. The vault is the nearest folder above the Markdown file that holds `.obsidian/`, or the one the deck
  file names (`vault:`). Without a vault, the note's folder and those below it are searched. Obsidian's width
  suffix, `![[x.png|300]]`, is kept.
- An image that can't be found stops the build with an error naming the file and the image.
- Only images: embedding other notes (`![[Some note]]`) is out of scope.

### Fonts

One plain look, light, and no built-in themes. A deck that wants another look brings its own stylesheet
(`css: my-look.css`, since December 2026), written to `deck.css` and loaded after the player's. The deck file
can choose the fonts, by role:

```yaml
fonts:
  text:     Inter                 # a font name, used if installed
  headings: fonts/Fraunces.woff2  # or a font file, copied into assets/
  code:     JetBrains Mono
```

- A **font name** is used as is, with a sensible fallback, so it works only where the font is installed.
- A **font file** (`.woff2`, `.woff`, `.ttf`, `.otf`), relative to the deck file, is copied into the
  presentation, so the talk looks the same on any machine and without internet.
- Any role left out uses the default: Inter (bundled) for text and headings, the system's monospace font
  for code. The bundled fonts are also chosen by name: `Inter`, `Excalifont`. An empty role (`text:` or `text: null`) gives the system font.

### Limits of scaling

The limits are set on the **size of the body text on screen**, as a share of the screen height, so they mean
the same on any screen. The defaults:

```yaml
scale:
  min: 2.5%   # body text at least 27 px on a 1080 px-high screen: about 35 lines fit
  max: 4%     # body text at most 43 px on a 1080 px-high screen, as with fit: manual at zoom 1 (8% until December 2026: too large)
```

- **Too dense** (filling the screen would need text below `min`): the slide is shown at `min` and scrolls
  vertically, and a small mark in a corner shows it doesn't fit. The fix is in the source: split the section
  or trim it.
- **Too sparse** (filling the screen would need text above `max`): the slide is shown at `max`, centred.
  Headings scale with the text, so a one-heading slide still comes out large, just not absurdly.
- Images, diagrams and embedded pages have no body text. They are scaled to fill the screen with the margin,
  with no limits.

### Configuration

Settings (`fonts`, `css`, `scale`, `vault`) can be written in two places:

- **The deck file**, for that deck.
- **`~/.config/ixia/config.yaml`**, for every deck.

A setting in the deck file overrides the same setting in the user config, which overrides the built-in
default.

### The build and the presentation directory

```
ixia build talk.yaml -o talk/
```

```
talk/
  index.html      the player: navigation, scaling
  slides.js       the slides as data (a JavaScript file, not JSON: see below)
  assets/         copied images and HTML pages, with what they refer to
  vendor/         Markdown and Mermaid libraries, so a talk needs no internet
```

- **Opening it straight from disk must work.** A page opened as a file can't `fetch` other files, but it can
  load scripts, images and iframes. So the slides are written as a script (`slides.js` sets a global), not as
  JSON read at run time.
- **The same directory can be served** by any light web server (`python -m http.server`), if a browser or an
  embedded page needs it.
- Proposal: the build turns the Markdown into HTML (one Markdown dialect, decided in one place), and the
  browser only renders Mermaid and does the scaling.

## 4. What it should do

- **Navigation:** arrow keys, space; the slide number; jumping to a slide.
- **Markdown as written in Obsidian:** headings, lists, emphasis, code blocks, tables, images, links.
- **Diagrams:** Mermaid code blocks and `.mermaid` files render as diagrams.
- **Embedded pages:** a slide can be an interactive HTML page (an iframe), e.g. the FIFO lifecycle animation
  in `examples/fifo/fifo-lifecycle.html`.
- **One screen:** the talk is given by sharing a single screen, so there is no presenter view and no speaker
  notes.
- **Works offline,** from a directory, without a server. The first deck to try it with is Vivarium's FIFO
  material (`examples/fifo/`, copied from Vivarium).

## 5. Open questions

- **Chapter slides:** a `#` section runs to the next `#`, so `pre.# First Chapter` holds the whole chapter,
  `##` sections and all. A title slide therefore comes from its own small file today. Should a slide be able
  to stop at the first subheading (e.g. `pre.# First Chapter` with only the text before its first `##`)?

Later, not now: rebuilding and reloading on file changes; export to PDF or images; an Obsidian plugin.

## 6. Decided while building

- **Scrolling in a layout:** a layout slide fits the screen, so only its panes scroll. ↓ ↑ scroll the pane
  under the mouse if it overflows, or else the first that does (smoothly, unless motion is reduced or the
  transition is `none`); the wheel scrolls the pane under it. A pane over by at most 3 px (an `auto` row's
  rounding) gets `overflow: hidden`, so it never shows a scrollbar.
- **Fit and zoom, an experiment:** `fit: auto | manual` and `zoom` at three levels: the presentation (a
  setting, deck or user config), a slide (`{section/text: …, fit, zoom}`; `fit:` and `zoom:` beside a layout
  slide's regions, so neither can name a region) and a pane. The nearest `fit` wins (pane, then slide, then
  presentation); the zooms multiply. Manual text is `MANUAL_SIZE` (a constant in the player, 4% of the screen
  height for now, to be tuned until zoom 1 suits a normal slide) × the zooms, unfitted; overflow scrolls.
  Auto keeps the fit, the zooms scaling its limits; in a layout, manual panes are sized alone and the auto
  ones share the fitted size. One value, the zoom, sets a manual size: no separate size setting. Built data
  gains `fit` and `zoom` only where they're given (and the presentation's only when not the default).

- **Steps:** both files can say them. The Markdown has `<!-- pause -->` (the next block starts a step) and
  `<!-- reveal -->` (the next list's top-level items, one step each); the deck file has `reveal: items | none`
  on a section or text, and `steps:` on a layout slide for the order of the panels (groups appear together;
  panels left out show at once, their own steps first, in `areas` order). The build numbers everything: a
  part that appears later carries `data-ixia-step="n"` (on the `<pre>` of code and diagrams; a raw HTML block
  is wrapped in a `<div>`), a region that appears later carries its step, and the slide its number of steps;
  a slide without steps gets none of these, so old decks build as before. The player hides what is numbered
  above the current step with `visibility: hidden` (the space is kept, and the fit sees the built slide),
  fades it in (200 ms ÷ the transition speed), and pans a tall slide to what a step brings. → Space
  PageDown `n` step, then move on; ← PageUp Backspace `p` step back, then go back onto a built
  slide; Shift+→ / Shift+← skip steps (PageDown/PageUp step rather than skip, because clickers send them).
  Jumps (a number, End, the address) show a slide built, Home shows it at its start; sessionStorage keeps
  the step across a reload, so a rebuild on save stays where it was.

- **Rebuild on save (`ixia serve`):** the build returns the files it read (the deck, the user config, every
  local resource, and each file copied into `assets/`, page files included). The server looks at their
  modification times and sizes every 0.4 s; on a change it waits 0.15 s for the editor to finish, builds
  into `.next.<out>` beside the shown folder and swaps it in, so a failed build leaves the last version
  served. Pages built for serving listen on the `/reload` WebSocket: `{"reload": true}` reloads (the address
  keeps the slide, sessionStorage the timer); `{"error": …}` shows a banner over the last version, and pages
  opened meanwhile are told too. After the server goes away and comes back, the page reloads. Polling, not
  file-system events: no new dependency, and a deck is a few dozen files.

- **Markdown is rendered at build time** (markdown-it-py: CommonMark with tables and strikethrough, raw HTML
  allowed). Code blocks that name their language are highlighted at build time too, with Pygments
  (its `default` colours), so the page needs no highlighting script. The browser only draws Mermaid diagrams
  and scales. Wiki links `[[Note|label]]` show their label
  as plain text; YAML front matter is dropped.
- **The slide's natural size:** paragraphs, lists and headings wrap at 720 px (about 70 characters) of 20 px
  body text; code blocks, tables and diagrams take their own width. The whole is then scaled.
- **Images, standalone diagrams and SVGs** fill the screen with no limits. An SVG that gives only a `viewBox`
  gets its size from it, else it would have none in an `<img>`.
- **Embedded pages** take the whole slide area (less the margin) and lay themselves out: they aren't scaled.
  They load when their slide is first shown. A click inside gives the page the keys, arrows included (the
  FIFO animation steps with them); the corner says so. Esc or a click beside the page gives them back.
  PageDown and PageUp always change slides (presenter clickers). For this the build adds a small script to
  each copied page that hands those three keys back to the slides. Local files the page refers to (`src`, `href`) are copied with it; references that go
  up (`../`) are not, with a warning.
- **Nothing is scaled before the fonts are loaded and the diagrams drawn;** the deck stays invisible until
  then. Scaling earlier makes Mermaid measure flowchart labels wrong.
- **Slide references in YAML:** `- pre.## Lifecycle: the end` is read by YAML as a mapping; Ixia turns it
  back into the text, so headings with `: ` need no quotes.
- **Keys:** → Space PageDown `n` next; ← Backspace PageUp `p` previous; ↓ ↑ only scroll a slide that doesn't fit
  (they never change slides); Home, End; a number and Enter jumps; `f` full screen. A click never
  changes slides (until December 2026 it moved on, or back on the left fifth: it got in the way of clicking and
  selecting on a slide). The slide number is kept in the address (`#5`).
- **Transitions** (`transition:` in the deck or the user config): `none`, `fade` (250 ms crossfade, the
  default) and `canvas`. `transition: {kind: …, speed: …}` adds a speed (0.1 to 10) that divides every
  timing (fade, flight, scrolling within a slide); each form sets only what it gives, so a speed in the user
  config stays when a deck names only the kind. The player is built on the canvas in every mode: the slides lie side by side at
  their natural size, each to the right of the previous one, and a camera (a point and a scale) picks what
  the screen shows. Each slide sits in the middle of its page (the area the screen covers at the slide's
  own scale), and neighbouring pages are half a page apart, so a transition passes over empty space.
  `canvas` moves the camera (1.1 s, 1.5 s for jumps): the centre moves straight, and the
  scale goes straight from one slide's to the next's: a zoom in towards a sparse slide, a zoom out towards a
  busy one, never a zoom out followed by a zoom in. A slide too tall for the screen is read by
  moving the camera down (↓, mouse wheel). With "reduce motion" set in the system, `canvas` becomes `fade`.
- **A timer** in the bottom left starts when slide 2 is first reached (the title slide doesn't count) and
  shows the time so far and, in parentheses, an estimate of the time left: the time so far × the slides after the current
  one ÷ the slides seen from slide 2 to the current one. It survives a reload of the tab; `t` restarts it.
- **The output folder** is emptied and rebuilt on every build, but only if an earlier build made it (it holds
  `.ixia-build`); any other non-empty folder is left alone, with an error.
- **The default font** is Inter (OFL 1.1), a neutral sans-serif, chosen over the earlier hand-drawn default
  so slides look conventional. The bundled file is the variable font (350 KB, every weight from 100 to 900,
  declared as a range so bold is real; Latin, Greek and Cyrillic); italics are slanted by the browser.
  Mermaid labels take it too. Code keeps a monospace font.
- **Excalifont,** Excalidraw's hand-drawn font (OFL 1.1, the default until December 2026), stays bundled and
  is chosen by name (`text: Excalifont`). Excalidraw ships it in pieces by alphabet; the bundled file (30 KB)
  joins the Latin ones (Romanian and German letters included, no Greek or Cyrillic). It has one weight: bold
  is thickened by the browser.
- **Live pages:** a resource can be an `http(s)://` address, shown in the slide's iframe from where it is
  served (nothing copied; the server must run during the talk). A resource can also be a mapping,
  `{url or file: …, zoom: 1.5}`: the page is laid out on the slide area ÷ zoom and the camera scales it up,
  so a desktop app's text reads on a shared screen. A copied page loads when the slide before it is shown
  and stays. A live page loads only while its slide is shown and is unloaded after: a browser opens at most
  six connections to one server over HTTP/1.1, Vivarium keeps three event streams open, so a second
  Vivarium page loaded ahead left the next one waiting forever. Ixia can't inject its key bridge into a
  live page; Vivarium's embed mode (`?study=…&panel=…&embed=1`, its plan step 23) sends the same messages,
  hides its menu and status bars, shows one panel alone, and saves nothing.
- **Terminal slides and `ixia serve`** (branch `server-with-terminal`; `pure-html` keeps the version without
  a server): `{terminal: name}` shows a herdr-core terminal, live and typeable. A page from disk can't reach
  a terminal, so `ixia serve` builds the deck and serves it (asyncio, `websockets`, 127.0.0.1 only); per shown
  terminal slide the page opens `ws://…/terminal/<name>` and the server runs `hc attach --history 500 <name>`
  in a pseudo-terminal of the slide's size (first message `{"resize": [cols, rows]}`, then `{"input": …}`;
  output as binary frames; `{"error"}` / `{"exit"}`). Leaving the slide closes the WebSocket: the server
  sends ctrl+\ (detach), then SIGTERM, SIGKILL. xterm.js draws it (DOM renderer, so the camera's scaling stays
  sharp), with the `terminal` font role (default: the code font, then common Nerd Fonts for prompt icons).
  Keys: a click in it gives it every key, Esc included; a click beside it takes them back; PageDown/PageUp
  always change slides. Two traps found on the way: keys typed before `hc attach` has drawn are discarded
  by it (the server holds them until its first output), and focus in/out reports made it query the
  terminal again, swallowing the next key (the page doesn't pass them on). Opened from disk, the slide
  says it needs `ixia serve`.
- **Layouts:** a slide may be `{layout: <name or definition>, <region>: <reference>, ...}`. A layout is CSS
  grid: `areas` draws named regions (rows of words, `.` empty, a repeated name spans), with optional `rows`
  and `columns` sizes (`Nfr`, `N%`, `auto`) and `center` (regions whose content is centred). Layouts are
  defined in `layouts:` or written in place. Each region holds what a slide could (built by the same code).
  A layout slide fills the slide area at camera scale 1. Its text regions share one font size, found by
  binary search within `scale` so that all of them fit, real font size rather than a transform, so `auto`
  tracks size themselves. Text that still doesn't fit scrolls in its region. Images and diagrams are
  contained in their region; pages and terminals fill theirs, with `zoom` as a transform. Rejected: nested
  row and column lists (awkward for spans and sizes) and only built-in layouts (too fixed).
- **Section ids and inline text:** references by heading text broke when a heading was reworded and invited
  typos. A section can carry an id, an HTML comment at the end of its heading line or alone on the line
  below (`## Why queues <!-- @why -->`), referenced as `talk.@why`. It's invisible when rendered, including
  in Obsidian, unlike Pandoc's `{#why}`. Missing and duplicate ids are build errors. Heading references stay.
  An id alone on its line that isn't right below a heading (a top-level HTML block, so not in code or a
  list) starts a block of text without a heading, up to the next heading or block id; `talk.@conclusion`
  shows it alone, and it stays part of its heading's section. An empty block is an error.
  `{text: "...", zoom: …}` holds Markdown in the deck file, for a slide or a region. `{section: talk.@pros, zoom: 1.5}` gives a
  section from a file a zoom. In a region, `zoom` is relative to the slide's shared text size. On a whole
  text slide, which is fitted to the screen, it scales that slide's `scale` limits instead: a sparse slide
  grows up to zoom × the ceiling, and a dense one shrinks to no less than zoom × the floor before scrolling.
- **Region styles:** `styles:` names CSS declarations (no `{ } <`). A layout's `style:` gives regions a
  style's name or CSS, and a slide's `{section: …, style: …}` or `{text: …, style: …}` replaces it for that
  region. The CSS goes into the region's `style` attribute. The player measures inside the padding (the
  text fit, and pages and terminals sized to the space inside it). A region's font size is `--base`, so `em`
  padding follows the fitted text. `section:` now takes any reference, so an image, page or terminal can be
  styled too. A region with no content but a style is drawn empty (`kind: empty`): one the slide leaves
  out when the layout styles it, or one given `{style: …}` alone; one with neither is not drawn.
- **Mermaid 12.4.1** is bundled (MIT, 5.7 MB) and copied only into decks that have diagrams.
- **The package name:** `ixia` is taken on PyPI, so publishing would need another distribution name (the
  command can stay `ixia`).
