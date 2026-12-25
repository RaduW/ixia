# The Vivarium presentation

`presentation-outline.md` says what it should contain; `presentation.yaml` is the deck, `presentation.md` its text.

## Before the talk

1. Have mock-smarty, Mycelium (`mycelium.mock-smarty.yaml`) and Vivarium (`just vivarium`) running. The slides
   use Vivarium's development port, http://localhost:5173.
   Vivarium must be from 22 December 2026 or later, to draw the Mermaid diagrams of slides 29 and 31.
2. Have the terminal `demo` running with Claude Code in it (see "Terminal slides" in Ixia's README).
3. `examples/vivarium/prepare.sh` installs the study `vivarium-tour` into `~/.vivarium/studies` (replacing its
   files) and creates a claim with three documents. Vivarium keeps events in memory, so run it again after
   restarting Vivarium, or the event slides are empty.
4. `uv run ixia serve examples/vivarium/presentation.yaml`

## During the talk

- **Console and prompts (slide 15):** Copy puts a prompt on the clipboard; click the console and paste. PageDown
  moves on, even while the console has the keys.
- **Filters (slide 20):** click an event to open it, `{}` switches between its own view and JSON.
- **HTTP requests (slide 27):** ▶ sends; the answer is in the tab HTTP responses.
- **The story (slide 31):** wait until step 1 shows the claim, then ▶ in step 2.

## Files

| File | |
|---|---|
| `prompts.html` | the prompts to copy; edit the text in the `<pre>`s |
| `architecture.html` | the diagram of smarty, Mycelium and Vivarium |
| `study/vivarium-tour.study/` | the study behind the slides; after a change run `prepare.sh --study` |
| `study/make_layout.py` | writes the study's `layout.json`: its panels, and the filters the three event views share |
