# Ixia

Slides from Markdown sections, images, Mermaid diagrams and HTML pages. Each slide is **scaled to fill the
screen**: few words come out large, many words come out small. See [docs/ixia-plan.md](docs/ixia-plan.md) for
the ideas behind it.

## The name

The **Ixia** (corn lily) is a flower of the iris family. Iris was the first choice: the part of the eye that
adjusts to the light, as a slide adjusts its scale to the screen, and the messenger of the Greek gods, as a
talk carries a message. "iris" is used by too many projects so a relative of the Iris was chosen.

## Use

```sh
uv run ixia build talk.yaml            # writes talk-slides/ next to the deck
uv run ixia build talk.yaml -o out/    # or a folder of your choice
uv run ixia serve talk.yaml            # build, then show it from a local server (terminal slides need this)
```

Open `index.html` in the presentation folder: straight from disk, or served (`python -m http.server`). It
needs no internet. A deck with **terminal slides** is shown with `ixia serve` instead: it builds the deck, serves
it on http://127.0.0.1:7700/ (`--port`), opens the browser (`--no-open`: not) and connects the terminals.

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
  shell: {terminal: review}    # a herdr-core terminal, live, by name or id (zoom works too); needs ixia serve

slides:                        # one resource per slide, in order
  - pre.## Introduction        # a section: the heading and what's under it
  - pre.# First Chapter
  - pre.### Another Slide
  - pre                        # a whole Markdown file
  - img1                       # an image
  - dia1                       # a diagram
  - ani                        # an embedded page

fonts:                         # optional; by role: text, headings, code, terminal
  text: Inter                  # a font name, used if installed
  headings: fonts/Serif.woff2  # or a font file (.woff2, .woff, .ttf, .otf), bundled

scale:                         # optional; the body text's size, in % of the screen height
  min: 2.5%                    # denser slides scroll
  max: 8%                      # sparser slides stop growing

transition: fade               # optional: none, fade (the default) or canvas

vault: ~/notes                 # optional; for ![[image]], when it isn't found above the note
```

- **A section** runs to the next heading of the same level or higher: `## A` includes its `###` parts.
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
- **Fonts:** by default text and headings are in **Excalifont**, Excalidraw's hand-drawn font (bundled,
  [OFL 1.1](src/ixia/player/fonts/Excalifont.LICENSE)), and code in the system's monospace font. A role left
  empty (`text:`) gets the system font.
- **Settings for every deck** (`fonts`, `scale`, `vault`, `transition`) go in `~/.config/ixia/config.yaml`; the deck file
  overrides them.

## In the browser

| Key | Does |
|---|---|
| → Space PageDown `n`, click | next slide |
| ← Backspace PageUp `p`, click on the left fifth | previous slide |
| ↓ ↑ | scroll a slide that doesn't fit, then next / previous |
| Home End | first / last slide |
| a number, then Enter | jump to that slide |
| `f` | full screen |
| `t` | restart the timer |

The slide number is in the address (`index.html#5`), so a reload stays on the slide.

**The timer** (bottom left) starts when you reach slide 2 and shows the time so far and, in parentheses, an
estimate of the time left (`2:00  (9:00)`): the time so far × the slides after this one ÷ the slides seen since slide 2 (this one included).
A reload doesn't reset it; `t` does.

**Embedded pages:** a click inside a page gives it the keys, arrows included, so an animation can use
them; the corner then says so. **Esc** (or a click beside the page) gives the keys back to the slides.
**PageDown / PageUp** always change slides, even from inside a page, so a presenter clicker keeps working.

**Live pages** (`http://` or `https://`) are shown from where they are served, not copied, so the server
must be running during the talk. A live page loads when its slide is shown and is unloaded when you move on (a
browser opens only six connections to one server, and Vivarium keeps three open); a copied page loads one slide
early and stays.
Ixia can't add its key script to a live page: Esc, PageDown and PageUp come back to the slides only if the page
sends them (`parent.postMessage({ixia: "key", key}, "*")`, as Vivarium does in embed mode); otherwise a click
beside the page gives the keys back. **`zoom`** lays a page out that much smaller and shows it that much larger
(0.25–4), for an app whose text is too small on a shared screen. `examples/vivarium/` shows Vivarium live:
`?study=<name>&panel=<title>&embed=1` shows one panel of a saved study alone, without Vivarium's menus.

**Terminal slides** (`{terminal: review}`) show a terminal of herdr-core (Herdr's terminals), live, and you can
type into it: the same shell, history and running programs as in Herdr. The terminal must exist (`hc ls`); the
deck only attaches to it. While its slide is shown, `ixia serve` runs `hc attach review` and passes the keys
and the screen through a WebSocket; leaving the slide detaches, and the terminal goes on running. The same
terminal can be on several slides.
- **Keys:** a click in the terminal gives it every key, Esc and the arrows included (a shell, an editor, an
  agent need them); the corner then says so. A click beside it gives the keys back to the slides.
  PageDown / PageUp always change slides (a clicker).
- **Size:** while it is shown, the terminal takes the slide's size, as any attached view does, so its pane in
  Herdr follows until you move on. `zoom` gives fewer, larger columns.
- **Font:** the deck's code font, or the `terminal` font role. Icons in prompts come from a Nerd Font if one is
  installed (Symbols Nerd Font, MesloLGS NF, …).
- **Opened from disk** (`ixia build`), a terminal slide only says it needs `ixia serve`.
- The server listens on 127.0.0.1 only: a terminal slide types into a real shell. `examples/terminal/` has a
  deck.

## Development

```sh
uv run pytest
```

The player (`src/ixia/player/`) is plain HTML, CSS and JavaScript; `ixia serve` (`src/ixia/serve.py`) is a small
asyncio server (`websockets`) for files and terminals. xterm.js 6.0.0 and its fit add-on (MIT) are bundled in
`src/ixia/player/vendor/` and copied only into decks with terminal slides. Mermaid 12.4.1 is bundled in
`src/ixia/player/vendor/` (MIT) and copied only into decks that use diagrams; Excalifont (OFL 1.1) in
`src/ixia/player/fonts/`.
