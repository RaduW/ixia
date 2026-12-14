"""`ixia serve`: serves a built presentation and connects its terminal slides to terminals.

A terminal slide (`{terminal: review}` in the deck) is drawn in the page by xterm.js. While it is shown, the
page opens a WebSocket to `/terminal/<name>`; the server then runs `hc attach <name>` (herdr-core) in a
pseudo-terminal of the page's size and passes bytes both ways. Leaving the slide closes the WebSocket, and
the attach ends; the terminal itself keeps running.

The protocol on the WebSocket:
- page → server, text: JSON, `{"resize": [cols, rows]}` (the first message, before anything runs) or
  `{"input": "…"}` (keys, as the terminal emulator encodes them);
- server → page: binary frames with the program's output, or text JSON `{"error": "…"}` (no such terminal,
  no `hc`) and `{"exit": code}` (the attach ended).

While serving, the server watches the files the deck was built from. When one changes it builds the deck
again and tells the open pages on `/reload`: `{"reload": true}` (they load the new version, on the same
slide) or `{"error": "…"}` (the deck doesn't build; the pages keep showing the last version).
"""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import json
import mimetypes
import os
import pty
import signal
import struct
import subprocess
import termios
from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from urllib.parse import unquote, urlsplit

from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

TERMINAL_PATH = "/terminal/"
DETACH = b"\x1c"  # ctrl+\, which ends `hc attach` without touching the terminal
HISTORY_LINES = 500  # scrollback `hc attach` shows first, so the slide shows what happened before
RELOAD_PATH = "/reload"
POLL_SECONDS = 0.4  # how often the watched files are looked at
SETTLE_SECONDS = 0.15  # after a change, for an editor to finish writing


@dataclass
class Watch:
    """Rebuilding while serving: `rebuild()` builds the deck again and returns the files to watch next
    (raising when the deck doesn't build); `inputs` are the files the first build read."""

    rebuild: Callable[[], set[Path]]
    inputs: set[Path]
    error: str | None = None  # why the last rebuild failed; told to pages that open meanwhile
    pages: set[ServerConnection] = field(default_factory=set)


def _stamps(files: set[Path]) -> dict[Path, tuple[int, int] | None]:
    stamps: dict[Path, tuple[int, int] | None] = {}
    for file in files:
        try:
            stat = file.stat()
            stamps[file] = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamps[file] = None
    return stamps


async def _watch(watch: Watch) -> None:
    seen = _stamps(watch.inputs)
    while True:
        await asyncio.sleep(POLL_SECONDS)
        if _stamps(watch.inputs) == seen:
            continue
        await asyncio.sleep(SETTLE_SECONDS)
        seen = _stamps(watch.inputs)
        try:
            inputs = await asyncio.to_thread(watch.rebuild)
        except Exception as e:  # noqa: BLE001 - any failure is reported; serving goes on
            watch.error = str(e) or type(e).__name__
            broadcast(watch.pages, json.dumps({"error": watch.error}))
            continue
        watch.error = None
        watch.inputs = inputs
        seen = _stamps(inputs)
        broadcast(watch.pages, json.dumps({"reload": True}))


async def _follow(ws: ServerConnection, watch: Watch | None) -> None:
    """A page listening for rebuilds."""
    if watch is None:
        return
    watch.pages.add(ws)
    try:
        if watch.error:
            await ws.send(json.dumps({"error": watch.error}))
        await ws.wait_closed()
    finally:
        watch.pages.discard(ws)


@dataclass
class Terminals:
    """How terminal slides reach terminals: herdr-core's `hc` by default; tests give other commands."""

    attach: tuple[str, ...] = ("hc", "attach", "--history", str(HISTORY_LINES))
    check: tuple[str, ...] | None = ("hc", "get", "--json")

    def problem(self, name: str) -> str | None:
        """Why `name` can't be attached, or None."""
        if not name or name.startswith("-"):
            return f"not a terminal name: {name!r}"
        if self.check is None:
            return None
        try:
            done = subprocess.run([*self.check, name], capture_output=True, text=True, timeout=10)
        except FileNotFoundError:
            return f"`{self.check[0]}` is not installed or not on the PATH: terminal slides need herdr-core"
        except subprocess.TimeoutExpired:
            return f"`{' '.join(self.check)} {name}` didn't answer"
        if done.returncode == 0:
            return None
        for text in (done.stdout, done.stderr):  # hc writes its JSON error to either
            try:
                return json.loads(text)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                continue
        return (done.stderr or done.stdout).strip() or f"no terminal {name!r}"

    def command(self, name: str) -> list[str]:
        return [*self.attach, name]


def _set_size(fd: int, cols: int, rows: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


def _size(message: dict) -> tuple[int, int] | None:
    value = message.get("resize")
    if (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 1000 for n in value)
    ):
        return value[0], value[1]
    return None


async def _attach(ws: ServerConnection, name: str, terminals: Terminals) -> None:
    problem = await asyncio.to_thread(terminals.problem, name)
    if problem:
        await ws.send(json.dumps({"error": problem}))
        return

    # The program starts at the page's size: wait for it.
    size = None
    while size is None:
        try:
            size = _size(json.loads(await ws.recv()))
        except ValueError:
            continue

    master, slave = pty.openpty()
    _set_size(slave, *size)
    env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"}
    try:
        process = subprocess.Popen(
            terminals.command(name), stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True
        )
    except FileNotFoundError:
        os.close(master)
        os.close(slave)
        await ws.send(json.dumps({"error": f"`{terminals.attach[0]}` is not installed or not on the PATH"}))
        return
    os.close(slave)
    os.set_blocking(master, False)

    loop = asyncio.get_running_loop()
    output: asyncio.Queue[bytes | None] = asyncio.Queue()
    # Keys typed before the program has taken over the terminal would be lost (`hc attach` flushes pending
    # input when it starts): they wait until it has written something.
    started = asyncio.Event()
    waiting: list[bytes] = []

    def readable() -> None:
        try:
            data = os.read(master, 65536)
        except BlockingIOError:
            return
        except OSError:  # the program ended: the pty is closed on its side
            data = b""
        if not data:
            loop.remove_reader(master)
            output.put_nowait(None)
        else:
            output.put_nowait(data)

    loop.add_reader(master, readable)

    async def to_page() -> None:
        while (data := await output.get()) is not None:
            await ws.send(data)
            if not started.is_set():
                await asyncio.sleep(0.05)  # its first screen is out: it reads its input now
                started.set()
                for keys in waiting:
                    with contextlib.suppress(OSError):
                        os.write(master, keys)
                waiting.clear()
        code = await asyncio.to_thread(process.wait)
        await ws.send(json.dumps({"exit": code}))

    async def from_page() -> None:
        async for message in ws:
            if isinstance(message, bytes):
                continue
            try:
                parsed = json.loads(message)
            except ValueError:
                continue
            if not isinstance(parsed, dict):
                continue
            if isinstance(parsed.get("input"), str):
                keys = parsed["input"].encode()
                if not started.is_set():
                    waiting.append(keys)
                    continue
                with contextlib.suppress(OSError):
                    os.write(master, keys)
            elif (new_size := _size(parsed)) is not None:
                with contextlib.suppress(OSError):
                    _set_size(master, *new_size)

    tasks = [asyncio.create_task(to_page()), asyncio.create_task(from_page())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        loop.remove_reader(master)
        await asyncio.to_thread(_stop, process, master)
        os.close(master)


def _stop(process: subprocess.Popen, master: int) -> None:
    """Ends the attach: detach first (the terminal stays as it is), then ask, then insist."""
    if process.poll() is not None:
        return
    with contextlib.suppress(OSError):
        os.write(master, DETACH)
    for sig in (None, signal.SIGTERM, signal.SIGKILL):
        if sig is not None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, sig)
        try:
            process.wait(timeout=1)
            return
        except subprocess.TimeoutExpired:
            continue


def _file_response(root: Path, path: str) -> Response:
    relative = unquote(path).lstrip("/") or "index.html"
    target = (root / relative).resolve()
    if root not in target.parents or not target.is_file():
        body = b"Not found\n"
        headers = Headers({"Content-Type": "text/plain", "Content-Length": str(len(body)), "Connection": "close"})
        return Response(404, "Not Found", headers, body)
    body = target.read_bytes()
    kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    if kind.startswith("text/") or kind in ("application/javascript", "image/svg+xml"):
        kind += "; charset=utf-8"
    # Connection: close, so no idle connection holds up stopping the server
    headers = Headers(
        {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "Connection": "close"}
    )
    return Response(200, "OK", headers, body)


async def run(
    out_dir: Path, host: str, port: int, terminals: Terminals, started=None, watch: Watch | None = None
) -> None:
    """Serves `out_dir` until cancelled. `started(port)` is called once it listens. With `watch`, the deck
    is built again when a file it was built from changes."""
    root = out_dir.resolve()

    def process_request(connection: ServerConnection, request: Request) -> Response | None:
        path = urlsplit(request.path).path
        socket = path.startswith(TERMINAL_PATH) or path == RELOAD_PATH
        if socket and request.headers.get("Upgrade", "").lower() == "websocket":
            return None  # the WebSocket handshake goes on
        if socket:
            return connection.respond(HTTPStatus.UPGRADE_REQUIRED, "This is reached by a WebSocket.\n")
        return _file_response(root, path)

    async def handler(ws: ServerConnection) -> None:
        path = urlsplit(ws.request.path).path
        with contextlib.suppress(ConnectionClosed):
            if path == RELOAD_PATH:
                await _follow(ws, watch)
            else:
                await _attach(ws, unquote(path[len(TERMINAL_PATH):]), terminals)

    # close_timeout: stopping doesn't wait long for clients that keep a closed connection open
    async with serve(
        handler, host, port, process_request=process_request, max_size=2**20, close_timeout=1
    ) as server:
        bound = server.sockets[0].getsockname()[1]
        if started is not None:
            started(bound)
        if watch is not None:
            await _watch(watch)
        await asyncio.Future()
