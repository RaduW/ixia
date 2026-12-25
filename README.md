# Ixia

Slides from Markdown sections, images, Mermaid diagrams and HTML pages, plus live web apps and live
terminals, alone or side by side in **layouts**. Each slide is **scaled to fill the screen**: few words come
out large, many words come out small. See [docs/ixia-plan.md](docs/ixia-plan.md) for the ideas behind it.

## The name

The **Ixia** (corn lily) is a flower of the iris family. Iris was the first choice: the part of the eye that
adjusts to the light, as a slide adjusts its scale to the screen, and the messenger of the Greek gods, as a
talk carries a message. "iris" is used by too many projects so a relative of the Iris was chosen.

## Use

```sh
uv run ixia build talk.yaml            # writes talk-slides/ next to the deck
uv run ixia build talk.yaml -o out/    # or a folder of your choice
uv run ixia serve talk.yaml            # build, show it from a local server, rebuild on every edit
```

Both take `--config <file>` for another user config (default `~/.config/ixia/config.yaml`).

Open `index.html` in the presentation folder: straight from disk, or served (`python -m http.server`). It
needs no internet. A deck with **terminal slides** is shown with `ixia serve` instead: it builds the deck, serves
it on http://127.0.0.1:7700/ (`--port`; `--port 0` takes any free port), opens the browser (`--no-open`: not)
and connects the terminals. The browser tab shows an ixia flower as its icon.

**Editing while it's shown:** `ixia serve` watches the files the deck was built from: the deck file, its
Markdown, images, diagrams, pages, fonts and the user config. Save one and the deck is built again and the
open pages load it on the same slide; the timer keeps running. A deck that doesn't build (a misspelled
heading, a YAML error) shows its error at the top of the page, over the last version, until it builds again;
the terminal prints it too. So `ixia serve` is the way to work on a deck, terminals or not.

## The deck file

YAML (or the same in JSON). Paths are relative to the deck file; `~` works.

```yaml
title: My talk                 # optional; the browser tab

resources:                     # an alias for each file
  pre:  my_presentation.md
  img1: img/my-first-image.png
  dia1: my-diagram.mermaid     # or .mmd
  ani:  my-animation.html
  live: http://127.0.0.1:8090/ # a page shown live from where it is served
  big:  {url: http://127.0.0.1:8090/, zoom: 1.5}  # a page with a zoom (also {file: x.html, zoom: …})
  shell: {terminal: review}    # a herdr-core terminal, live, by name or id (zoom works too); see "Terminal slides"

styles:                        # optional; CSS for layout regions, by name (see "Layouts")
  card: "background: #eef3ff; border-radius: 16px; padding: 1em"

layouts:                       # optional; regions for slides that show several things (see "Layouts")
  sides: {areas: left right, style: {left: card}}

slides:                        # one resource per slide, in order
  - pre.@intro                 # a section by its id: `## Introduction <!-- @intro -->` in the file
  - pre.## Introduction        # a section by its heading: the heading and what's under it
  - pre.# First Chapter
  - pre.### Another Slide
  - pre                        # a whole Markdown file
  - {section: pre.@intro, zoom: 1.5}   # this slide's text may be 1.5× larger (its scale limits × 1.5)
  - img1                       # an image
  - dia1                       # a diagram
  - ani                        # an embedded page
  - text: |                    # Markdown written right here
      # Thank you
      Questions?
  - layout: sides              # several things on one slide, one per region
    left:  pre.## Pros
    right: img1

fonts:                         # optional; by role: text, headings, code, terminal
  text: Inter                  # a font name, used if installed
  headings: fonts/Serif.woff2  # or a font file (.woff2, .woff, .ttf, .otf), bundled

css: my-look.css               # optional; a stylesheet of your own, on top of the player's (see "Your own look")

scale:                         # optional; the body text's size, in % of the screen height
  min: 2.5%                    # denser slides scroll
  max: 4%                      # sparser slides stop growing (the size of fit: manual at zoom 1) (a slide's zoom scales both, for that slide)

fit: auto                      # optional: auto (text as large as fits, within min and max) or manual (no
                               # fitting: the zoom sets the size; what doesn't fit scrolls); slides and panes
                               # can say otherwise
zoom: 1                        # optional: every slide's text size, × each slide's and pane's own zoom

transition: fade               # optional: none, fade (the default) or canvas;
                               # with a speed: {kind: canvas, speed: 0.5} (half as fast; 2 is twice as fast)

vault: ~/notes                 # optional; for ![[image]], when it isn't found above the note
```

- **A section** runs to the next heading of the same level or higher: `## A` includes its `###` parts.
- **Section ids** keep a deck working when you reword a heading. Put `<!-- @intro -->` at the end of the
  heading's line, or alone on the line below it, and refer to `pre.@intro`: the file, a dot, then `@` and the
  id, just as `pre.## Introduction` is the file, a dot and a heading. The comment is invisible when the notes
  are rendered (Obsidian too). Ids are letters, digits, `-` and `_`. A missing id or one used twice in a file
  stops the build, listing the ids there are. `pre.## Introduction` still works, comment or not.
- **Text without a heading:** an id alone on its line anywhere else (not right below a heading) starts a
  block of text: the lines after it, up to the next heading or the next such id. `pre.@conclusion` shows
  just that text, with no heading:

  ```markdown
  ## Problems <!-- @problems -->
  …

  <!-- @conclusion -->
  **Review and checking** are now the bottlenecks.
  ```

  The block stays part of its heading's section, so `pre.@problems` still shows it too. An id inside code or
  a list doesn't count.
- **Inline text:** `text:` holds Markdown written in the deck file, for a slide or a region that doesn't
  deserve a section of its own. Images in it are relative to the deck file.
- **Headings match forgivingly:** case, spacing and trailing punctuation don't count, and the first match
  wins. If no heading of that level matches, one of another level is used, with a warning.
  `pre.Introduction` (no `#`) matches any level.
- **Images in Markdown:** `![alt](path)` relative to the note, and Obsidian's `![[name.png]]` or
  `![[name.png|300]]`, looked up next to the note, then in the vault. Every image is copied into the
  presentation; a missing one stops the build.
- **Code blocks are highlighted** when they name their language (```` ```kotlin ````): JavaScript, TypeScript,
  Python, Kotlin and the several hundred other languages Pygments knows (`js`, `ts`, `py`, `kt` work too).
  Without a language, or with one it doesn't know, a block stays plain.
- **Mermaid** code blocks in Markdown render as diagrams too.
- **Transitions:** `none` shows the next slide at once; `fade` crossfades; `canvas` lays the slides side by
  side, each to the right of the previous one with half a screen of space between, at its own size, and
  moves a camera from one to the next,
  zooming straight in or out to the next slide's size (never out and back in). With the system's "reduce motion"
  setting, `canvas` becomes `fade`.
- **Fonts:** by default text and headings are in **Inter**, a neutral sans-serif (bundled, every weight,
  [OFL 1.1](src/ixia/player/fonts/Inter.LICENSE)), and code in the system's monospace font. **Excalifont**,
  Excalidraw's hand-drawn font, is bundled too ([OFL 1.1](src/ixia/player/fonts/Excalifont.LICENSE)): ask for
  it by name (`text: Excalifont`, `headings: Excalifont`). A role left empty (`text:`) gets the system font.
- **Your own look:** `css:` names a stylesheet that is loaded after the player's, so its rules win. The player's
  colours are variables (`--ink`, `--mute`, `--rule`, `--panel`, `--accent`: set them on `:root`), text is in
  `.content`, a layout's boxes are `.region`, and each slide carries its reference:
  `.slide[data-ref$="@intro"] h2 { … }`. A variable set in a region's style (`card: "--label: #1b6e47; …"`)
  can be used in the CSS. Files it names with `url()` are not copied; fonts go under `fonts:`. An example is
  `examples/vivarium/field-notes.css`.
- **Fit and zoom, at three levels:** `fit` and `zoom` can be set for the presentation (beside `slides:`, or in
  the user config), for a slide (`{section: pre.@intro, fit: manual, zoom: 1.5}`, or `fit:` and `zoom:` beside
  the regions of a layout slide) and for a pane (`left: {section: pre.@pros, fit: auto}`). The nearest `fit`
  wins; the zooms multiply.
  - `fit: auto` (the default): text is as large as fits, within `scale`; the zoom scales those limits, and in
    a layout the fitted panes share one size (a pane's zoom is relative to it).
  - `fit: manual`: no fitting. The text's size is a base (for now 4% of the screen height, to be tuned) ×
    the zooms; what doesn't fit scrolls, on the slide or in its pane. In a layout, manual panes have their own
    size and the auto ones still share theirs.
  - Images, diagrams, pages and terminals fill their space either way (a page's or terminal's zoom is on its
    resource).
- **Settings for every deck** (`fonts`, `css`, `scale`, `vault`, `transition`, `fit`) go in `~/.config/ixia/config.yaml`; the deck file
  overrides them.

## Layouts

A slide can show several things side by side: a layout divides it into named regions, and each region holds
what a slide could hold on its own (a section, a whole Markdown file, an image, a diagram, a page or a
terminal). The regions are drawn with their names, one row per line, as in CSS grid:

```yaml
layouts:                       # defined once, used by name
  title-sides:
    areas: |
      title title
      left  right
    rows: auto 1fr             # optional: the title row as tall as its text, the rest below
    columns: 2fr 1fr           # optional: left two thirds, right one third
    center: [title]            # optional: centre these regions' content

slides:
  - layout: title-sides
    title: pre.## Why queues   # each region by its name
    left:  dia1
    right: pre.### In short
  - layout:                    # or drawn in the slide itself
      areas: |
        code  shell
        notes shell
      rows: 3fr 2fr
    code:  pre.### The fix
    notes: pre.### Why it works
    shell: shell
```

- **`areas`:** each word is a region and `.` is an empty cell. A name repeated across cells spans them, and
  every region must be a rectangle. Every row has the same number of cells. `layouts: {sides: left right}`
  is short for `{areas: left right}`.
- **`rows` and `columns`** are optional and give one size per row or column: `1fr` is a share of the space
  left, `30%` part of the slide, and `auto` as much as the content needs. Left out, rows and columns share
  the space equally.
- **The slide:** `layout:` is a name from `layouts:`, or a layout written in place. Every other key is a
  region of it, so a misspelt name is an error. A region left out stays empty (with its style, if the
  layout gives it one; see Styles). A heading that holds `: `
  needs quotes here (`right: "pre.## Lifecycle: the end"`); an id (`right: pre.@end`) doesn't.
- **Zoom on text:** a section from a file takes a `zoom` as `{section: …, zoom: …}`. It makes that region's
  text that much larger (or smaller) than the slide's other text, and the fitting allows for it.
  `section:` is what the region shows: any reference (`pre.@pros`, `pre.## Pros`, a whole file `pre`, an
  image, a page, a terminal), but `zoom` there is for Markdown only:

  ```yaml
      left:  {section: pre.@pros, zoom: 1.5}
      right: {section: pre.@cons, zoom: 0.8}
  ```
- **Text written in place** takes the same optional `zoom`:

  ```yaml
      title:
        text: |
          ## One study, many views
          Three steps, each shown live in Vivarium.
        zoom: 1.2
  ```
- **Styles:** CSS for a region's box, to make it a card: a background, rounded corners, padding. Define it
  once by name in `styles:` and give it to a layout's regions; a slide can give one of its regions another
  style, which replaces the layout's for that region there. Anywhere a style's name goes, CSS written in
  place works too:

  ```yaml
  styles:
    card: "background: #eef3ff; border-radius: 16px; padding: 0.8em 1em"
  layouts:
    cards:
      areas: left right
      style: {left: card, right: card}      # a style's name, or CSS: {right: "background: #fee"}
  slides:
    - layout: cards
      left:  pre.@pros                      # on a card, from the layout
      right: {section: pre.@cons, style: "background: #fff1e6; border-radius: 16px; padding: 1em"}
  ```

  Use visual properties: `background`, `border`, `border-radius`, `box-shadow`, `padding`, `color`.
  Properties that place or size the box (`display`, `position`, `width`, `height`, `grid-area`) fight the
  grid. Give padding in `em`: it follows the slide's fitted text size. Text, pages and terminals fit inside
  the padding.

  An empty region keeps its style: a region the slide leaves out is drawn as an empty box when the layout
  styles it, and `{style: …}` with nothing else gives one slide an empty region with a style of its own:

  ```yaml
  - layout: cards
    left:  pre.@pros                        # right not given: an empty card, from the layout
  - layout: cards
    left:  pre.@pros
    right: {style: "background: #fff1e6; border-radius: 16px"}   # only a style: empty, in this colour
  ```
- **Centring:** `center: [title]` centres a region's content both ways. Or centre with the grid alone: a
  title in the middle of `columns: 1fr auto 1fr`, with `.` either side (`. title .`). `auto` sizes a column
  to its content, so it suits a short title, not a paragraph.
- **Sizes:** a layout slide fills the slide area. Its text regions share one font size: the largest within
  `scale` at which all of them fit, so two columns of text match. Text that doesn't fit even at
  `scale.min` (or, with `fit: manual`, at its zoom) scrolls in its region: the wheel or trackpad over it, or
  ↓ ↑, which scroll the pane under the mouse, or else the first one that doesn't fit. The slide itself never
  scrolls. A region that is over by only a few pixels (rounding) shows no scrollbar.
- **Images and diagrams** grow or shrink to fill their region, keeping their shape. **Pages and terminals**
  fill their region (`zoom` still makes them larger). A click in a terminal region gives it the keys; a click
  beside a page or terminal that has them takes them back.
- `examples/layouts/` shows several layouts.

## Steps

A slide can be built one click at a time: a list item by item, the rest of a section after a pause, the
panels of a layout one after another. → (or a clicker) shows the next step, and moves on once the slide is
built; the counter shows the step (`14 / 16 · 3/9`). What comes later keeps its space, so nothing moves.

**In the Markdown,** two comments, alone on their line (a Markdown viewer doesn't show them):

```markdown
## Pros <!-- @pros -->

The short version first.

<!-- pause -->                     the rest of the section comes on the next click

<!-- reveal -->                    the next list comes item by item
- Producers and consumers decouple
- Bursts are absorbed
```

A pause right before a revealed list adds no empty click. Text after a revealed list, with no pause before
it, comes with the last item. Nested items come with their parent.

**In the deck file,** `reveal:` on a section or text (a whole slide or a region) says how it is stepped there:
`items` makes its lists come item by item without markers, `none` shows it whole (its markers ignored). On a
layout slide, `steps:` gives the order of the panels:

```yaml
- {section: pre.@pros, reveal: items}            # a slide built bullet by bullet
- layout: title-sides
  title: {text: "## Why queues"}                 # not in steps: shown at once
  left:  {section: pre.@pros, reveal: items}
  right: pre.@cons
  steps: [left, right]                           # left, then its items; then right
```

- A panel in `steps:` appears on its turn with its first step (its heading, say); its own steps follow before
  the next panel's turn. A group, `[notes, flow]`, appears together; their own steps follow one panel after
  the other. An empty styled region can be in `steps:` too.
- Panels not in `steps:` show at once; their own steps come first, in the order of `areas`. Without
  `steps:`, every panel shows at once and the steps come in the order of `areas`.
- Shift+→ and Shift+← skip a slide's steps. Going back onto a slide, or jumping to it, shows it built.

## In the browser

| Key | Does |
|---|---|
| → Space PageDown `n` | next step, or the next slide once this one is built (see "Steps") |
| ← Backspace PageUp `p` | previous step, or the previous slide (built) |
| Shift+→ Shift+← | next / previous slide, skipping steps |
| ↓ ↑, wheel or trackpad | scroll a slide that doesn't fit, or a pane of a layout slide that doesn't (they don't change slides) |
| Home End | first slide / last slide (built) |
| a number, then Enter | jump to that slide (built) |
| `f` | full screen |
| `t` | restart the timer |

A click never changes slides, so you can click and select text anywhere on one.

The slide number is in the address (`index.html#5`), so a reload stays on the slide (and on its step).

**The timer** (bottom left) starts when you reach slide 2 and shows the time so far and, in parentheses, an
estimate of the time left (`2:00  (9:00)`): the time so far × the slides after this one ÷ the slides seen since slide 2 (this one included).
A reload doesn't reset it; `t` does.

**Embedded pages:** a click inside a page gives it the keys, arrows included, so an animation can use
them; the corner then says so. **Esc** (or a click beside the page) gives the keys back to the slides.
**PageDown / PageUp** always step (or change slides), even from inside a page, so a presenter clicker keeps working.

**Live pages** (`http://` or `https://`) are shown from where they are served, not copied, so the server
must be running during the talk. A live page loads when its slide is shown and is unloaded when you move on (a
browser opens only six connections to one server, and Vivarium keeps three open); a copied page loads one slide
early and stays. The same goes for a page in a layout region. Two Vivarium panels on one slide would need six
connections at once, so put one Vivarium panel on a slide (next to text, an image or a terminal).
Ixia can't add its key script to a live page: Esc, PageDown and PageUp come back to the slides only if the page
sends them (`parent.postMessage({ixia: "key", key}, "*")`, as Vivarium does in embed mode); otherwise a click
beside the page gives the keys back. **`zoom`** lays a page out that much smaller and shows it that much larger
(0.25–4), for an app whose text is too small on a shared screen. `examples/vivarium-old/` shows Vivarium live:
`?study=<name>&panel=<title>&embed=1` shows one panel of a saved study alone, without Vivarium's menus.

## Terminal slides

A terminal slide shows a terminal of herdr-core (the terminals behind Herdr) live, and you can type into it:
the same shell, history and running programs as in Herdr. The deck doesn't start a shell; it attaches to one
that already exists, so you can open it and prepare it before the talk.

### 1. Make a named terminal and show it in Herdr

```sh
hc run --bg --no-parent --name demo zsh       # prints its address, e.g. "t2h started"
herdr-app do terminal.keep --terminal t2h     # gives it its own tab in Herdr's window
```

- `--name demo` is the name the deck uses. Names are 1–32 of `a-z 0-9 - _`, unique among live terminals.
- `--no-parent`: otherwise the terminal is a helper of the shell you typed this in and ends when that shell
  ends (`hc get demo` shows `"die_with_parent": true`).
- `herdr-app` needs the **address** (`t2h`), not the name: Herdr's window doesn't know herdr-core's names
  (`herdr-app do terminal.keep --terminal demo` says `no running terminal "demo"`). `hc get demo` shows the
  address.
- Without Herdr's window, `hc attach demo` in any terminal shows it too (ctrl+\ detaches).
- **A tab's name is not the terminal's name.** Renaming the tab in Herdr changes only its label; the deck
  still needs `demo` (or the address). Naming the tab `demo` as well is just easier to spot.
- **Any terminal will do:** a pane you already have can be used by its address: `echo $HC_TERMINAL_ID` in it,
  or `hc ls`. An address lasts only as long as that shell, so for a talk a name is safer. A terminal can't be
  renamed: a name is given when it starts.

### 2. Put it on a slide

The terminal is a resource, like a Markdown file or a page, and is used in `slides:` by its alias:

```yaml
title: My talk

resources:
  talk:  talk.md
  shell: {terminal: demo}             # by name, or an address: {terminal: t2h}
  big:   {terminal: demo, zoom: 1.3}  # the same terminal with larger text

slides:
  - talk.## Intro
  - shell                             # the terminal fills the slide
  - talk.## Meanwhile
  - big                               # again, as it is now; it kept running in between
```

- A terminal fills its slide, or one region of a layout, next to text, a page or anything else (see
  "Layouts"). `shell.## X` is an error: a terminal has no headings.
- The same terminal can be on any number of slides, with or without a different `zoom` (0.25–4; above 1 gives
  fewer, larger columns).
- `examples/terminal/` is a working deck that uses `demo`.

### 3. Start the presentation

```sh
uv run ixia serve talk.yaml            # builds, serves on http://127.0.0.1:7700/ and opens the browser
uv run ixia serve talk.yaml --port 7701 --no-open
```

Ctrl+C stops it. `ixia build` alone works too, but opened from disk a terminal slide only says it needs
`ixia serve`: a page from disk can't reach a terminal.

### During the talk

- **Keys:** a click in the terminal gives it every key, Esc and the arrows included (a shell, an editor, an
  agent need them); the corner then says so. A click beside it gives the keys back to the slides.
  PageDown / PageUp always step (or change slides), even from inside the terminal (a clicker).
- **Attach and detach:** when its slide is shown, `ixia serve` runs `hc attach demo` and passes the keys and
  the screen through a WebSocket, with the last 500 lines of history. Leaving the slide detaches; the terminal
  goes on running.
- **Size:** while it is shown, the terminal takes the slide's size, as any attached view does, so its tab in
  Herdr follows until you move on.
- **Font:** the deck's code font, or the `terminal` font role. Icons in prompts come from a Nerd Font if one is
  installed (Symbols Nerd Font, MesloLGS NF, …).
- **A terminal that doesn't exist** shows `no terminal "demo"` on its slide; start it and show the slide again.
- The server listens on 127.0.0.1 only and has no login: a terminal slide types into a real shell.

## Examples

Each folder in `examples/` holds a deck (`talk.yaml`). Build it with `uv run ixia build examples/<name>/talk.yaml`,
or show it with `uv run ixia serve …` when it has terminals.

| Folder | Shows |
|---|---|
| `demo/` | the basics: sparse and dense slides, highlighted code, a table, diagrams, images, embedded pages, a code font, the `canvas` transition |
| `fit/` | fit: auto and manual side by side, at a few zooms: text slides (sparse, medium, dense) and layouts with mixed panes |
| `fifo/` | Vivarium's FIFO material: a README as a slide, SVG drawings, a Mermaid diagram in Markdown, an animated page |
| `layouts/` | layouts: columns, a centred title, regions with a diagram, an image and a terminal, zoomed text, cards (region styles), empty regions and empty cards, steps (pause, reveal, panels in turn), section ids and text written in the deck |
| `terminal/` | a live terminal of herdr-core on several slides, at several zooms (needs the terminal `demo`) |
| `vivarium/` | the Vivarium presentation (`presentation.yaml`): cards, steps, a live console, Vivarium panel by panel (see its README) |
| `vivarium-old/` | Vivarium panels live, terminals, and layouts mixing them (needs Vivarium, mock-smarty and `demo`; see its README) |

## Development

```sh
uv run pytest
```

The player (`src/ixia/player/`) is plain HTML, CSS and JavaScript; `ixia serve` (`src/ixia/serve.py`) is a small
asyncio server (`websockets`) for files and terminals. xterm.js 6.0.0 and its fit add-on (MIT) are bundled in
`src/ixia/player/vendor/` and copied only into decks with terminal slides. Mermaid 12.4.1 is bundled in
`src/ixia/player/vendor/` (MIT) and copied only into decks that use diagrams; Inter and Excalifont (both OFL 1.1) in
`src/ixia/player/fonts/`. The tab icon, an ixia flower, is `src/ixia/player/icon.svg`.
