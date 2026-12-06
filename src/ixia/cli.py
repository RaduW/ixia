"""The `ixia` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ixia import BuildError, __version__
from ixia.build import build
from ixia.config import user_config_path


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

    args = parser.parse_args(argv)
    deck: Path = args.deck
    out: Path = args.out or deck.parent / f"{deck.stem}-slides"
    if args.config and not args.config.is_file():
        print(f"ixia: config file not found: {args.config}", file=sys.stderr)
        return 1
    try:
        result = build(deck, out, args.config or user_config_path())
    except BuildError as e:
        print(f"ixia: {e}", file=sys.stderr)
        return 1
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    index = (result.out_dir / "index.html").resolve()
    print(f"{result.slides} slides → {index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
