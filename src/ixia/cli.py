"""The `ixia` command."""

from __future__ import annotations

import argparse
import asyncio
import sys
import webbrowser
from pathlib import Path

from ixia import BuildError, __version__
from ixia.build import build
from ixia.config import user_config_path


DEFAULT_PORT = 7700


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ixia", description="Slides from Markdown that scale to fill the screen.")
    parser.add_argument("--version", action="version", version=f"ixia {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    b = commands.add_parser("build", help="build a presentation directory from a deck file")
    b.add_argument("deck", type=Path, help="the deck file (.yaml, .yml or .json)")
    b.add_argument(
        "-o", "--out", type=Path, help="the presentation directory (default: <deck name>-slides next to the deck)"
    )
    b.add_argument("--config", type=Path, help=f"the user config (default: {user_config_path()})")

    s = commands.add_parser(
        "serve", help="build a deck and show it from a local server (terminal slides need this)"
    )
    s.add_argument("deck", type=Path, help="the deck file (.yaml, .yml or .json)")
    s.add_argument(
        "-o", "--out", type=Path, help="the presentation directory (default: <deck name>-slides next to the deck)"
    )
    s.add_argument("--config", type=Path, help=f"the user config (default: {user_config_path()})")
    s.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"the port (default {DEFAULT_PORT}; 0: any free one)")
    s.add_argument("--no-open", action="store_true", help="don't open the browser")

    args = parser.parse_args(argv)
    deck: Path = args.deck
    out: Path = args.out or deck.parent / f"{deck.stem}-slides"
    if args.config and not args.config.is_file():
        print(f"ixia: config file not found: {args.config}", file=sys.stderr)
        return 1
    served = args.command == "serve"
    try:
        result = build(deck, out, args.config or user_config_path(), served=served)
    except BuildError as e:
        print(f"ixia: {e}", file=sys.stderr)
        return 1
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    index = (result.out_dir / "index.html").resolve()
    print(f"{result.slides} slides → {index}")
    if served:
        return _serve(result.out_dir, args.port, open_browser=not args.no_open)
    return 0


def _serve(out_dir: Path, port: int, open_browser: bool) -> int:
    from ixia.serve import Terminals, run

    host = "127.0.0.1"  # only this machine: a terminal slide types into a real shell

    def started(bound: int) -> None:
        url = f"http://{host}:{bound}/"
        print(f"showing at {url} (ctrl+c stops)", flush=True)
        if open_browser:
            webbrowser.open(url)

    try:
        asyncio.run(run(out_dir, host, port, Terminals(), started))
    except KeyboardInterrupt:
        return 0
    except OSError as e:
        print(f"ixia: cannot serve on port {port}: {e.strerror or e} (another port: --port)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
