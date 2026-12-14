"""The `ixia` command."""

from __future__ import annotations

import argparse
import asyncio
import shutil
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
        rebuild = lambda: _rebuild(deck, result.out_dir, args.config or user_config_path())  # noqa: E731
        return _serve(result.out_dir, args.port, open_browser=not args.no_open, rebuild=rebuild, inputs=result.inputs)
    return 0


def _rebuild(deck: Path, out: Path, config: Path) -> set[Path]:
    """Builds the deck again beside the shown one, then swaps it in: a deck that doesn't build leaves the
    last version showing. Returns the files to watch."""
    from time import strftime

    staging, old = out.with_name(f".next.{out.name}"), out.with_name(f".old.{out.name}")
    for folder in (staging, old):
        if folder.exists():
            shutil.rmtree(folder)
    try:
        result = build(deck, staging, config, served=True)
    except BaseException as e:
        shutil.rmtree(staging, ignore_errors=True)
        print(f"{strftime('%H:%M:%S')} ixia: {e} (still showing the last version)", file=sys.stderr, flush=True)
        raise
    out.rename(old)
    staging.rename(out)
    shutil.rmtree(old, ignore_errors=True)
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(f"{strftime('%H:%M:%S')} rebuilt: {result.slides} slides", flush=True)
    return result.inputs


def _serve(out_dir: Path, port: int, open_browser: bool, rebuild=None, inputs: set[Path] | None = None) -> int:
    from ixia.serve import Terminals, Watch, run

    host = "127.0.0.1"  # only this machine: a terminal slide types into a real shell

    def started(bound: int) -> None:
        url = f"http://{host}:{bound}/"
        print(f"showing at {url} (ctrl+c stops; edits to the deck show at once)", flush=True)
        if open_browser:
            webbrowser.open(url)

    try:
        watch = Watch(rebuild, inputs or set()) if rebuild is not None else None
        asyncio.run(run(out_dir, host, port, Terminals(), started, watch))
    except KeyboardInterrupt:
        return 0
    except OSError as e:
        print(f"ixia: cannot serve on port {port}: {e.strerror or e} (another port: --port)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
