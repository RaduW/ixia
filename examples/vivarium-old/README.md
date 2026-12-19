# Vivarium, live in the slides

Before and after them, a terminal slide shows a live shell (the herdr-core terminal `demo`, see "Terminal
slides" in Ixia's README): twice before Vivarium (the second with larger text), once after.

After them come slides with **layouts** (see "Layouts" in Ixia's README), with their text in `layouts.md`:
the shell on two thirds with notes beside it, text over two columns, a Vivarium panel with notes, a title
centred over three columns, and the shell beside Vivarium's events. Only one Vivarium panel is on any slide:
each keeps three connections open, and a browser allows six per server.

The slides after the shells show Vivarium (`~/dev/vivarium`) running, one panel each: the event list, a story,
an HTTP request file, a Kafka message file, an SQL query and a bucket's files, then the whole layout. They come from the project
study **presentation study** (`~/dev/mock-smarty/studies/presentation study.study`), which works against a
running mock-smarty.

Each slide's address names the study, the panel (by its title) and embed mode, e.g.
`http://127.0.0.1:8090/?study=project:presentation%20study&panel=Claims&embed=1`. Embed mode hides Vivarium's
menu and status bars, shows the panel alone and saves nothing, so the study can't change during the talk.

1. Start mock-smarty with Mycelium, and Vivarium (see `docs/vivarium-overview.md` in Vivarium):

   ```sh
   cd ~/dev/mycelium && just stack up -d --build --wait   # mock-smarty, with what Mycelium needs
   cd ~/dev/vivarium && just serve                        # http://127.0.0.1:8090
   # then Mycelium with mycelium.mock-smarty.yaml
   ```
2. Start the terminal the shell slides show, and give it a tab in Herdr:

   ```sh
   hc run --bg --no-parent --name demo zsh       # prints its address, e.g. t2h
   herdr-app do terminal.keep --terminal t2h     # the address, not the name
   ```
3. Show the deck (it builds, serves on http://127.0.0.1:7700/ and opens the browser):

   ```sh
   uv run ixia serve examples/vivarium-old/talk.yaml
   ```

   `ixia build` and opening `index.html` from disk still shows Vivarium, but the shell slides then only say
   they need `ixia serve`.

In a live slide a click gives Vivarium the keys (to send a request, run the story's steps, scroll events);
Esc, PageDown or PageUp give them back to the slides. In a shell slide a click gives the shell every key, Esc
included; a click beside it, PageDown or PageUp give them back. A live slide loads when it is shown, so it takes a
second to appear.
