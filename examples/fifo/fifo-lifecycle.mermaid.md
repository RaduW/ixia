# The FIFO between Mycelium and Vivarium: its lifecycle

GitHub renders this diagram. For slides: paste the code into https://mermaid.live and export SVG or PNG.

```mermaid
sequenceDiagram
    autonumber
    participant V as Vivarium<br/>FifoReader
    participant F as ~/.vivarium/fifos/mycelium<br/>(FIFO)
    participant M as Mycelium<br/>FifoWriter

    rect rgb(238, 242, 255)
    Note over V,M: Start, in either order
    V->>F: mkfifo (if missing)
    V->>F: open(O_RDONLY): blocks until a writer comes
    Note right of M: watchers run,<br/>events queue up (≤ 10 000)
    loop every 1 s while nobody reads
        M->>F: open(O_WRONLY | O_NONBLOCK)
        F-->>M: ENXIO (no reader)
    end
    M->>F: open succeeds
    F-->>V: open() returns
    end

    rect rgb(254, 243, 199)
    Note over V,M: Streaming: one JSON object per line
    M->>F: hello {name, id, watchers…}
    F->>V: hello → log, global.service
    M->>F: queued events, then live events
    F->>V: readline → merge by timestamp → UI
    end

    alt Mycelium stops and starts again
        M->>F: close (the process ends)
        F-->>V: end-of-file
        V->>F: open(O_RDONLY): blocks again
        M->>F: open succeeds, hello, events
        F->>V: lines
    else Vivarium stops and starts again
        V->>F: close (the process ends)
        M->>F: write
        F-->>M: EPIPE: the event goes back to the front of the queue
        M->>F: open: ENXIO, retry every 1 s
        V->>F: open(O_RDONLY): blocks
        M->>F: open succeeds, hello, queued events (the failed one first)
        F->>V: lines
    else Vivarium restarts while Mycelium is idle
        loop every 250 ms
            M->>F: still a reader? still the same file (inode)?
        end
        F-->>M: no reader (ENXIO), or another file
        M->>F: reconnect, hello
    end
```
