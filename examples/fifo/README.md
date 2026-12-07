# Presentation material: the FIFO between Mycelium and Vivarium

The same story drawn in several tools, to choose from. Two views:
- **Overview:** who creates the FIFO, who opens it, and what flows through it.
- **Lifecycle:** starting, Mycelium restarting, Vivarium restarting, and a restart while Mycelium is idle.

| File | View | Tool | How to use it |
|---|---|---|---|
| `fifo-overview.excalidraw` | overview | Excalidraw | excalidraw.com → Open, edit, export PNG/SVG |
| `fifo-overview.d2` + `.svg` | overview | D2 | `d2 --pad 40 fifo-overview.d2 fifo-overview.svg` |
| `fifo-lifecycle.d2` + `.svg` | lifecycle | D2 (sequence diagram) | `d2 --pad 40 fifo-lifecycle.d2 fifo-lifecycle.svg` |
| `fifo-lifecycle.mermaid.md` | lifecycle | Mermaid | renders on GitHub; mermaid.live → export SVG/PNG |
| `fifo-lifecycle.html` | lifecycle, animated | HTML/SVG | open in a browser; step through each case (arrow keys, Play) |

The colours are the same everywhere: Mycelium green, the FIFO amber, Vivarium indigo. The source of truth is
`src/vivarium/events/fifo.py` (Vivarium) and `src/mycelium/writer.py` (Mycelium); section 4 of
`docs/vivarium-plan.md` describes the protocol.
