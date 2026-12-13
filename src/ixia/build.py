"""The build: a deck file and its sources in, a self-contained presentation directory out."""

from __future__ import annotations

import html
import json
import re
import shutil
from dataclasses import dataclass, field
from importlib import resources as package_files
from pathlib import Path
from typing import Any

from ixia import BuildError, __version__, config
from ixia.assets import AssetStore, ImageFinder, svg_size
from ixia.markdown import IMAGE_SUFFIXES, code_css, find_section, make_parser, render, strip_front_matter

MARKER = ".ixia-build"
TERMINAL_VENDOR = ("xterm.js", "xterm.css", "addon-fit.js", "xterm.LICENSE")
DECK_KEYS = ("title", "resources", "slides", *config.SETTING_KEYS)

KINDS = {
    **{suffix: "markdown" for suffix in (".md", ".markdown")},
    **{suffix: "image" for suffix in IMAGE_SUFFIXES},
    **{suffix: "diagram" for suffix in (".mermaid", ".mmd")},
    **{suffix: "page" for suffix in (".html", ".htm")},
}

URL_PREFIXES = ("http://", "https://")
ZOOM_RANGE = (0.25, 4.0)

_HEADING_REF = re.compile(r"^(#{1,6})?\s*(.+?)\s*$", re.DOTALL)

DEFAULT_FONTS = {
    "text": 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
    "code": 'ui-monospace, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace',
}
DEFAULT_FONTS["headings"] = DEFAULT_FONTS["text"]
# Prompts and tools draw icons from Nerd Fonts: if one of these is installed, a terminal slide takes the
# icons its own font lacks from it (the browser falls back glyph by glyph).
NERD_FONTS = (
    '"Symbols Nerd Font Mono", "Symbols Nerd Font", "MesloLGLDZ Nerd Font Mono", "MesloLGS Nerd Font Mono", '
    '"MesloLGS NF", "JetBrainsMono Nerd Font Mono", "Hack Nerd Font Mono", "FiraCode Nerd Font Mono"'
)
DEFAULT_FONTS["terminal"] = DEFAULT_FONTS["code"].removesuffix(", monospace") + ", " + NERD_FONTS + ", monospace"


@dataclass
class Resource:
    alias: str
    path: Path | None  # None for a live page (url) and a terminal
    kind: str  # markdown, image, diagram, page, terminal
    url: str | None = None  # a live page, shown from where it is served
    zoom: float | None = None  # pages and terminals: laid out smaller and shown this much larger
    terminal: str | None = None  # a terminal of herdr-core, by name or id, reached through `ixia serve`


@dataclass
class Deck:
    path: Path
    title: str
    resources: dict[str, Resource]
    slides: list[str]
    settings: config.Settings


@dataclass
class Result:
    out_dir: Path
    slides: int
    warnings: list[str] = field(default_factory=list)


def load_deck(path: Path, user_config: Path | None) -> Deck:
    import yaml

    if not path.is_file():
        raise BuildError(f"deck file not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as e:
        raise BuildError(f"{path}: cannot be read: {e}") from None
    if not isinstance(data, dict):
        raise BuildError(f"{path}: expected `resources:` and `slides:`")
    unknown = set(data) - set(DECK_KEYS)
    if unknown:
        raise BuildError(f"{path}: unknown keys: {', '.join(sorted(unknown))} (allowed: {', '.join(DECK_KEYS)})")

    base = path.parent
    raw_resources = data.get("resources")
    if not isinstance(raw_resources, dict) or not raw_resources:
        raise BuildError(f"{path}: `resources:` must give each file an alias, e.g. `pre: talk.md`")
    resources: dict[str, Resource] = {}
    for alias, value in raw_resources.items():
        resource = _resource(str(alias), value, base, path)
        resources[resource.alias] = resource

    raw_slides = data.get("slides")
    if not isinstance(raw_slides, list) or not raw_slides:
        raise BuildError(f"{path}: `slides:` must list the slides, e.g. `- pre.## Introduction`")
    slides = []
    for n, entry in enumerate(raw_slides, 1):
        if isinstance(entry, dict) and len(entry) == 1:
            # YAML reads `- pre.## Lifecycle: the end` as a mapping; a heading may well hold ": ".
            [(key, value)] = entry.items()
            if isinstance(value, (str, int, float)):
                entry = f"{key}: {value}"
        if not isinstance(entry, str) or not entry.strip():
            raise BuildError(f"{path}: slide {n} must be a reference such as `pre.## Introduction`, got {entry!r}")
        slides.append(entry.strip())

    settings = config.load_user_settings(user_config)
    config.apply_settings(settings, data, base, str(path))
    config.check(settings, str(path))

    title = data.get("title")
    return Deck(path, str(title) if title else path.stem, resources, slides, settings)


def _resource(alias: str, value: Any, base: Path, path: Path) -> Resource:
    """`alias: file`, `alias: http://…`, `alias: {file or url: …, zoom: 1.5}` for a page, or
    `alias: {terminal: name, zoom: …}` for a terminal."""
    where = f"{path}: resource `{alias}`"
    zoom = None
    if isinstance(value, dict):
        options = dict(value)
        unknown = set(options) - {"file", "url", "terminal", "zoom"}
        if unknown:
            raise BuildError(
                f"{where}: unknown keys: {', '.join(sorted(map(str, unknown)))} (allowed: file, url, terminal, zoom)"
            )
        if sum(key in options for key in ("file", "url", "terminal")) != 1:
            raise BuildError(f"{where}: give one of `file:`, `url:` or `terminal:`")
        value = options.get("file", options.get("url"))
        if "zoom" in options:
            zoom = options["zoom"]
            low, high = ZOOM_RANGE
            if isinstance(zoom, bool) or not isinstance(zoom, (int, float)) or not low <= zoom <= high:
                raise BuildError(f"{where}: zoom must be a number from {low} to {high:g}, got {zoom!r}")
            zoom = float(zoom)
        if "terminal" in options:
            name = options["terminal"]
            if isinstance(name, bool) or not isinstance(name, (str, int)) or not str(name).strip():
                raise BuildError(f"{where}: `terminal:` must name a terminal (e.g. `review` or `t7`)")
            return Resource(alias, None, "terminal", zoom=zoom, terminal=str(name).strip())
    if not isinstance(value, str) or not value.strip():
        raise BuildError(f"{where} must be a file path or an http(s) address")
    value = value.strip()
    if value.lower().startswith(URL_PREFIXES):
        return Resource(alias, None, "page", url=value, zoom=zoom)
    file = config.resolve_path(value, base)
    kind = KINDS.get(file.suffix.lower())
    if kind is None:
        known = ", ".join(sorted(KINDS))
        raise BuildError(f"{where}: unknown kind of file {file.name} (known: {known}, or an http(s) address)")
    if not file.is_file():
        raise BuildError(f"{where} not found: {file}")
    if zoom is not None and kind != "page":
        raise BuildError(f"{where}: zoom is only for pages (.html or an address)")
    return Resource(alias, file, kind, zoom=zoom)


def _family(name: str | None) -> str:
    return (name or "").replace("\\", "").replace('"', "")


def _font_css(settings: config.Settings, assets: AssetStore) -> str:
    lines = []
    variables = []
    for role in config.FONT_ROLES:
        font = settings.fonts.get(role)
        stack = DEFAULT_FONTS[role]
        if role == "terminal" and (code := settings.fonts.get("code")) is not None:
            # a terminal follows the code font unless it has its own
            stack = (f'"ixia-code", {stack}' if code.file else f'"{_family(code.name)}", {stack}')
        if font is not None and font.file is not None:
            family = f"ixia-{role}"
            src = assets.add(font.file, "fonts")
            lines.append(f'@font-face {{ font-family: "{family}"; src: url("{src}") format("{font.format}"); }}')
            stack = f'"{family}", {stack}'
        elif font is not None and font.name:
            stack = f'"{_family(font.name)}", {stack}'
        variables.append(f"  --font-{role}: {stack};")
    return "\n".join([*lines, ":root {", *variables, "}"])


def _prepare_out_dir(out_dir: Path) -> None:
    """Refuse to overwrite a folder that isn't an earlier Ixia build."""
    if out_dir.exists():
        if not out_dir.is_dir():
            raise BuildError(f"output exists and is not a folder: {out_dir}")
        if any(out_dir.iterdir()):
            if not (out_dir / MARKER).is_file():
                raise BuildError(f"output folder is not empty and wasn't made by Ixia, so it is left alone: {out_dir}")
            shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MARKER).write_text(f"Made by ixia {__version__}; rebuilt (emptied) on every build.\n", encoding="utf-8")


def build(deck_path: Path, out_dir: Path, user_config: Path | None = None, served: bool = False) -> Result:
    """`served`: the presentation will be shown by `ixia serve` (terminal slides then work)."""
    deck = load_deck(deck_path, user_config)
    if out_dir.resolve() == deck_path.parent.resolve() or out_dir.resolve() in deck_path.resolve().parents:
        raise BuildError(f"the output folder must not hold the deck file: {out_dir}")

    _prepare_out_dir(out_dir)
    result = Result(out_dir, len(deck.slides))
    warnings = result.warnings
    assets = AssetStore(out_dir)
    images = ImageFinder(assets, deck.settings.vault, warnings)
    md = make_parser()
    uses_mermaid = False
    uses_terminals = False
    texts: dict[Path, str] = {}

    def markdown_text(resource: Resource) -> str:
        if resource.path not in texts:
            raw = resource.path.read_text(encoding="utf-8").replace("\r\n", "\n")
            texts[resource.path] = strip_front_matter(raw)
        return texts[resource.path]

    slides: list[dict[str, Any]] = []
    for n, entry in enumerate(deck.slides, 1):
        where = f"{deck.path}: slide {n} `{entry}`"
        if entry in deck.resources:
            alias, heading = entry, None
        else:
            alias, dot, heading = entry.partition(".")
            if not dot or alias not in deck.resources:
                raise BuildError(f"{where}: no resource `{alias}` (defined: {', '.join(deck.resources)})")
        resource = deck.resources[alias]
        slide: dict[str, Any] = {"ref": entry}

        if heading is not None:
            if resource.kind != "markdown":
                what = "a live page" if resource.url else "a terminal" if resource.terminal else "not a Markdown file"
                raise BuildError(f"{where}: `{alias}` is {what}, so it has no headings")
            match = _HEADING_REF.match(heading)
            if not match:
                raise BuildError(f"{where}: no heading after `{alias}.`")
            level = len(match.group(1)) if match.group(1) else None
            section, warning = find_section(md, markdown_text(resource), level, match.group(2), where)
            if warning:
                warnings.append(warning)
            content, mermaid = render(md, section, images.resolver(resource.path))
            slide |= {"kind": "text", "html": content}
        elif resource.kind == "markdown":
            content, mermaid = render(md, markdown_text(resource), images.resolver(resource.path))
            slide |= {"kind": "text", "html": content}
        elif resource.kind == "image":
            mermaid = False
            slide |= {"kind": "image", "src": assets.add(resource.path, "images"), "alt": resource.path.stem}
            size = svg_size(resource.path)
            if size:
                slide["width"], slide["height"] = size
        elif resource.kind == "diagram":
            mermaid = True
            code = resource.path.read_text(encoding="utf-8")
            slide |= {"kind": "diagram", "html": f'<pre class="mermaid">{html.escape(code)}</pre>'}
        elif resource.kind == "terminal":
            mermaid = False
            uses_terminals = True
            slide |= {"kind": "terminal", "terminal": resource.terminal}
            if resource.zoom is not None:
                slide["zoom"] = resource.zoom
        else:  # page
            mermaid = False
            src = resource.url or assets.add_page(resource.path, alias, warnings)
            slide |= {"kind": "page", "src": src}
            if resource.url:
                slide["live"] = True  # loaded only while shown (see the player)
            if resource.zoom is not None:
                slide["zoom"] = resource.zoom
        uses_mermaid = uses_mermaid or mermaid
        slides.append(slide)

    player = package_files.files("ixia") / "player"
    data = {
        "title": deck.title,
        "scale": {"min": deck.settings.scale_min, "max": deck.settings.scale_max},
        "transition": deck.settings.transition,
        "slides": slides,
    }
    (out_dir / "slides.js").write_text(
        "window.IXIA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8"
    )
    for name in ("player.js", "player.css", "icon.svg"):
        (out_dir / name).write_text((player / name).read_text(encoding="utf-8"), encoding="utf-8")
    mermaid_script = ""
    if uses_mermaid:
        (out_dir / "vendor").mkdir(exist_ok=True)
        for name in ("mermaid.min.js", "mermaid.LICENSE"):
            (out_dir / "vendor" / name).write_bytes((player / "vendor" / name).read_bytes())
        mermaid_script = '<script src="vendor/mermaid.min.js"></script>'
    terminal_scripts = ""
    if uses_terminals:
        (out_dir / "vendor").mkdir(exist_ok=True)
        for name in TERMINAL_VENDOR:
            (out_dir / "vendor" / name).write_bytes((player / "vendor" / name).read_bytes())
        terminal_scripts = (
            '<link rel="stylesheet" href="vendor/xterm.css">\n'
            '<script src="vendor/xterm.js"></script>\n<script src="vendor/addon-fit.js"></script>'
        )
        if not served:
            warnings.append("terminal slides connect only when the deck is shown with `ixia serve`")
    page = (player / "index.html").read_text(encoding="utf-8")
    page = (
        page.replace("{{TITLE}}", html.escape(deck.title))
        .replace("{{FONTS}}", _font_css(deck.settings, assets) + "\n" + code_css())
        .replace("{{MERMAID}}", mermaid_script)
        .replace("{{TERMINAL}}", terminal_scripts)
    )
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    return result
