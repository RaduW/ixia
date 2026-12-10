# Vivarium, live in the slides

The slides after the title show Vivarium (`~/dev/vivarium`) running, one panel each: the event list, a story,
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
2. Build and open the deck:

   ```sh
   uv run ixia build examples/vivarium/talk.yaml
   open examples/vivarium/talk-slides/index.html
   ```

In a live slide a click gives Vivarium the keys (to send a request, run the story's steps, scroll events);
Esc, PageDown or PageUp give them back to the slides. A live slide loads when it is shown, so it takes a
second to appear.
