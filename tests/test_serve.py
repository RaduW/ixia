"""`ixia serve`: files over HTTP, terminals over a WebSocket (with stand-in programs instead of `hc`)."""

import asyncio
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from websockets.sync.client import connect

from ixia.build import build
from ixia.cli import _rebuild
from ixia.serve import Terminals, Watch, run

# A stand-in for `hc attach <name>`: says its size and name, then echoes lines until "bye".
ECHO = (
    "import os, sys\n"
    "c, r = os.get_terminal_size(0)\n"
    "print(f'size {c}x{r} for {sys.argv[1]}', flush=True)\n"
    "for line in sys.stdin:\n"
    "    if line.strip() == 'bye': break\n"
    "    print('got ' + line.strip(), flush=True)\n"
)


class Server:
    def __init__(self, root: Path, terminals: Terminals, watch: Watch | None = None):
        self.port = 0
        self.loop = asyncio.new_event_loop()
        started = threading.Event()

        def ready(port: int) -> None:
            self.port = port
            started.set()

        self.task = None

        def main() -> None:
            asyncio.set_event_loop(self.loop)
            self.task = self.loop.create_task(run(root, "127.0.0.1", 0, terminals, ready, watch))
            try:
                self.loop.run_until_complete(self.task)
            except asyncio.CancelledError:
                pass

        self.thread = threading.Thread(target=main, daemon=True)
        self.thread.start()
        assert started.wait(10)

    def url(self, path: str = "/") -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def ws(self, name: str):
        return connect(f"ws://127.0.0.1:{self.port}/terminal/{name}", open_timeout=10)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.task.cancel)
        self.thread.join(10)


@pytest.fixture
def site(tmp_path):
    (tmp_path / "site").mkdir()
    (tmp_path / "site/index.html").write_text("<h1>deck</h1>")
    (tmp_path / "site/slides.js").write_text("window.IXIA = {};")
    (tmp_path / "secret.txt").write_text("not served")
    return tmp_path / "site"


def received(ws, until: str, seconds: float = 10) -> str:
    """Output until `until` appears."""
    text = ""
    deadline = time.monotonic() + seconds
    while until not in text:
        message = ws.recv(timeout=max(0.1, deadline - time.monotonic()))
        text += message.decode(errors="replace") if isinstance(message, bytes) else message
    return text


def exit_message(ws, seconds: float = 10) -> dict:
    """The JSON message after the output: how the program ended."""
    deadline = time.monotonic() + seconds
    while True:
        message = ws.recv(timeout=max(0.1, deadline - time.monotonic()))
        if isinstance(message, str):
            return json.loads(message)


def test_files(site):
    server = Server(site, Terminals(attach=(sys.executable, "-c", ECHO), check=None))
    try:
        with urllib.request.urlopen(server.url()) as answer:
            assert answer.read() == b"<h1>deck</h1>" and answer.headers["Content-Type"].startswith("text/html")
        with urllib.request.urlopen(server.url("/slides.js")) as answer:
            assert "javascript" in answer.headers["Content-Type"]
        for path in ("/missing.js", "/../secret.txt", "/%2e%2e/secret.txt"):
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(server.url(path))
            assert error.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(server.url("/terminal/x"))
        assert error.value.code == 426
    finally:
        server.stop()


def test_terminal_round_trip(site):
    server = Server(site, Terminals(attach=(sys.executable, "-c", ECHO), check=None))
    try:
        with server.ws("review") as ws:
            ws.send(json.dumps({"resize": [91, 27]}))
            assert "size 91x27 for review" in received(ws, "for review")
            ws.send(json.dumps({"input": "hello\r"}))
            assert "got hello" in received(ws, "got hello")
            ws.send(json.dumps({"input": "bye\r"}))
            assert exit_message(ws) == {"exit": 0}
    finally:
        server.stop()


def test_keys_typed_before_the_program_starts_are_kept(site):
    # like `hc attach`: starts late, discards pending input, then reads
    program = (
        "import sys, termios, time\n"
        "time.sleep(0.5)\n"
        "termios.tcflush(0, termios.TCIFLUSH)\n"
        "print('attached', flush=True)\n"
        "print('got ' + sys.stdin.readline().strip(), flush=True)\n"
    )
    server = Server(site, Terminals(attach=(sys.executable, "-c", program), check=None))
    try:
        with server.ws("x") as ws:
            ws.send(json.dumps({"resize": [80, 24]}))
            ws.send(json.dumps({"input": "early\r"}))
            assert "got early" in received(ws, "got ")
    finally:
        server.stop()


def test_missing_terminal_is_reported(site):
    check = (sys.executable, "-c", "import sys; print('{\"error\": {\"message\": \"no terminal \\\\\"' + sys.argv[1] + '\\\\\"\"}}'); sys.exit(3)")
    server = Server(site, Terminals(attach=(sys.executable, "-c", ECHO), check=check))
    try:
        with server.ws("nope") as ws:
            assert json.loads(ws.recv(timeout=10)) == {"error": 'no terminal "nope"'}
    finally:
        server.stop()


def test_closing_the_slide_ends_the_attach(site, tmp_path):
    marker = tmp_path / "ended"
    # stays until killed, and notes when it ends
    program = (
        "import signal, sys, time, pathlib\n"
        f"p = pathlib.Path({str(marker)!r})\n"
        "signal.signal(signal.SIGTERM, lambda *a: (p.write_text('term'), sys.exit(0)))\n"
        "print('ready', flush=True)\n"
        "while True: time.sleep(0.1)\n"
    )
    server = Server(site, Terminals(attach=(sys.executable, "-c", program), check=None))
    try:
        with server.ws("x") as ws:
            ws.send(json.dumps({"resize": [80, 24]}))
            received(ws, "ready")
        deadline = time.monotonic() + 10
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert marker.read_text() == "term"
    finally:
        server.stop()


def test_a_changed_deck_is_rebuilt_and_pages_told(tmp_path):
    (tmp_path / "t.md").write_text("## One\n\nfirst words\n")
    deck = tmp_path / "d.yaml"
    deck.write_text("resources: {t: t.md}\nslides: [t.## One]\n")
    out, config = tmp_path / "d-slides", tmp_path / "no-config.yaml"
    result = build(deck, out, config, served=True)
    assert json.loads((out / "slides.js").read_text()[len("window.IXIA = "):-2])["reload"] is True
    assert (tmp_path / "t.md").resolve() in result.inputs and deck.resolve() in result.inputs
    server = Server(out, Terminals(check=None), Watch(lambda: _rebuild(deck, out, config), result.inputs))

    def slides_js() -> str:
        with urllib.request.urlopen(server.url("/slides.js")) as answer:
            return answer.read().decode()

    try:
        with connect(f"ws://127.0.0.1:{server.port}/reload", open_timeout=10) as page:
            (tmp_path / "t.md").write_text("## One\n\nsecond words\n")
            assert json.loads(page.recv(timeout=10)) == {"reload": True}
            assert "second words" in slides_js()

            deck.write_text("resources: {t: t.md}\nslides: [t.## Missing]\n")  # doesn't build
            message = json.loads(page.recv(timeout=10))
            assert "Missing" in message["error"]
            assert "second words" in slides_js()  # the last version is still served
            with connect(f"ws://127.0.0.1:{server.port}/reload", open_timeout=10) as late:
                assert "Missing" in json.loads(late.recv(timeout=10))["error"]  # a page opened meanwhile hears it

            (tmp_path / "u.md").write_text("## Two\n\nthird words\n")  # a new file, not watched yet
            deck.write_text("resources: {t: t.md, u: u.md}\nslides: [t.## One, u]\n")
            assert json.loads(page.recv(timeout=10)) == {"reload": True}
            assert "third words" in slides_js()
            (tmp_path / "u.md").write_text("## Two\n\nfourth words\n")  # now watched too
            assert json.loads(page.recv(timeout=10)) == {"reload": True}
            assert "fourth words" in slides_js()
        assert sorted(p.name for p in tmp_path.iterdir() if p.is_dir()) == ["d-slides"]  # no staging left
    finally:
        server.stop()
