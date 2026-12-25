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
from ixia.markdown import (
    IMAGE_SUFFIXES,
    STEP_ATTR,
    code_css,
    find_section,
    find_section_by_id,
    make_parser,
    render,
    strip_front_matter,
)

MARKER = ".ixia-build"
TERMINAL_VENDOR = ("xterm.js", "xterm.css", "addon-fit.js", "xterm.LICENSE")
DECK_KEYS = ("title", "resources", "styles", "layouts", "slides", *config.SETTING_KEYS)
LAYOUT_KEYS = ("areas", "rows", "columns", "center", "style")

KINDS = {
    **{suffix: "markdown" for suffix in (".md", ".markdown")},
    **{suffix: "image" for suffix in IMAGE_SUFFIXES},
    **{suffix: "diagram" for suffix in (".mermaid", ".mmd")},
    **{suffix: "page" for suffix in (".html", ".htm")},
}

URL_PREFIXES = ("http://", "https://")
ZOOM_RANGE = config.ZOOM_RANGE

_HEADING_REF = re.compile(r"^(#{1,6})?\s*(.+?)\s*$", re.DOTALL)
_REGION_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_TRACK_SIZE = re.compile(r"^(\d+(\.\d+)?(fr|%)|auto)$")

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
class InlineText:
    """Markdown written in the deck file: `{text: "## A title\\n…", zoom: 1.2}`."""

    text: str
    zoom: float | None = None  # in a region: its size against the slide's other text; a whole slide: its size limits
    style: str | None = None  # in a layout region: CSS for the region, instead of the layout's
    reveal: str | None = None  # "items": its lists step item by item; "none": no steps (markers ignored)
    fit: str | None = None  # "auto" or "manual", instead of the slide's or the deck's


@dataclass
class ZoomedSection:
    """What a layout region shows, with options: `{section: talk.@pros, zoom: 1.5, style: card}`.
    `section:` takes any reference; `zoom` only Markdown."""

    ref: str
    zoom: float | None = None
    style: str | None = None  # CSS for the region, instead of the layout's
    reveal: str | None = None  # Markdown only: "items" or "none" (see InlineText)
    fit: str | None = None  # Markdown only: "auto" or "manual" (see InlineText)


@dataclass
class EmptyRegion:
    """A layout region with nothing in it but its own style: `{style: card}`."""

    style: str


Reference = str | InlineText | ZoomedSection  # what a slide or a region shows


@dataclass
class Layout:
    """Regions of a slide, drawn as rows of names (CSS grid-template-areas); `.` is an empty cell."""

    areas: list[list[str]]
    rows: str | None = None  # CSS track sizes, one per row; None: equal shares
    columns: str | None = None
    center: list[str] = field(default_factory=list)  # regions whose content is centred
    style: dict[str, str] = field(default_factory=dict)  # region -> CSS for its box

    @property
    def regions(self) -> list[str]:
        return list(dict.fromkeys(name for row in self.areas for name in row if name != "."))


@dataclass
class LayoutSlide:
    layout: Layout
    regions: dict[str, Reference | EmptyRegion]  # region name -> what it shows, as a plain slide would
    name: str | None  # the layout's name in `layouts:`, or None when drawn in the slide
    steps: list[list[str]] | None = None  # `steps:`: regions (or groups of them) appearing one click after another
    zoom: float | None = None  # its text size: auto, it scales the limits of the fit; manual, it sets the size
    fit: str | None = None  # "auto" or "manual" for this slide's regions, instead of the deck's `fit`


@dataclass
class Deck:
    path: Path
    title: str
    resources: dict[str, Resource]
    slides: list[Reference | LayoutSlide]
    settings: config.Settings
    layouts: dict[str, Layout] = field(default_factory=dict)


@dataclass
class Result:
    out_dir: Path
    slides: int
    warnings: list[str] = field(default_factory=list)
    inputs: set[Path] = field(default_factory=set)  # the files the build read: `ixia serve` rebuilds when one changes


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

    raw_styles = data.get("styles") or {}
    if not isinstance(raw_styles, dict):
        raise BuildError(f"{path}: `styles:` must give each style a name, e.g. `card: \"background: #eef3ff\"`")
    styles = {str(name): _css(value, f"{path}: style `{name}`") for name, value in raw_styles.items()}

    raw_layouts = data.get("layouts") or {}
    if not isinstance(raw_layouts, dict):
        raise BuildError(f"{path}: `layouts:` must give each layout a name, e.g. `sides: {{areas: left right}}`")
    layouts = {str(name): _layout(value, styles, f"{path}: layout `{name}`") for name, value in raw_layouts.items()}

    raw_slides = data.get("slides")
    if not isinstance(raw_slides, list) or not raw_slides:
        raise BuildError(f"{path}: `slides:` must list the slides, e.g. `- pre.## Introduction`")
    slides = []
    for n, entry in enumerate(raw_slides, 1):
        if isinstance(entry, dict) and "layout" in entry:
            slides.append(_layout_slide(entry, layouts, styles, f"{path}: slide {n}"))
            continue
        if isinstance(entry, dict) and ("text" in entry or "section" in entry):
            where = f"{path}: slide {n}"
            shown = _inline_text(entry, styles, where) if "text" in entry else _zoomed_section(entry, styles, where)
            # zoom on a whole slide scales its text's size limits (see `scale`)
            if shown.style is not None:
                raise BuildError(f"{where}: `style` is for a layout region")
            keep = isinstance(shown, InlineText) or shown.reveal or shown.zoom is not None or shown.fit
            slides.append(shown if keep else shown.ref)
            continue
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
    return Deck(path, str(title) if title else path.stem, resources, slides, settings, layouts)


def _css(value: Any, where: str) -> str:
    """CSS declarations for a region's box, e.g. `background: #eef3ff; border-radius: 16px`."""
    if not isinstance(value, str) or not value.strip():
        raise BuildError(f"{where}: must be CSS, e.g. \"background: #eef3ff; border-radius: 16px; padding: 1em\"")
    if any(c in value for c in "{}<"):
        raise BuildError(f"{where}: CSS declarations only (no `{{`, `}}` or `<`), e.g. \"background: #eef3ff\"")
    return " ".join(value.split()).rstrip(";")


def _resolve_style(value: Any, styles: dict[str, str], where: str) -> str:
    """A style's name from `styles:`, or CSS written in place."""
    if isinstance(value, str) and value.strip() in styles:
        return styles[value.strip()]
    if isinstance(value, str) and ":" in value:
        return _css(value, where)
    known = ", ".join(styles) or "none"
    raise BuildError(f"{where}: no style `{value}` (defined in `styles:`: {known}; or write CSS, e.g. \"background: #eef3ff\")")


def _layout(value: Any, styles: dict[str, str], where: str) -> Layout:
    """`{areas: "...", rows: ..., columns: ..., center: [...]}`, or just the areas as text."""
    if isinstance(value, str):
        value = {"areas": value}
    if not isinstance(value, dict):
        raise BuildError(f"{where}: give `areas:` (rows of region names), and optionally `rows:`, `columns:`, `center:`")
    unknown = set(map(str, value)) - set(LAYOUT_KEYS)
    if unknown:
        raise BuildError(f"{where}: unknown keys: {', '.join(sorted(unknown))} (allowed: {', '.join(LAYOUT_KEYS)})")
    areas_text = value.get("areas")
    if not isinstance(areas_text, str) or not areas_text.strip():
        raise BuildError(f"{where}: `areas:` must draw the regions, one row per line, e.g. `left right`")
    areas = [line.split() for line in areas_text.splitlines() if line.strip()]
    if len({len(row) for row in areas}) != 1:
        raise BuildError(f"{where}: every row of `areas:` needs the same number of cells (use `.` for an empty one)")
    cells: dict[str, list[tuple[int, int]]] = {}
    for r, row in enumerate(areas):
        for c, name in enumerate(row):
            if name == ".":
                continue
            if not _REGION_NAME.match(name):
                raise BuildError(f"{where}: `{name}` can't name a region (letters, digits, - and _, not first a digit)")
            if name in ("layout", "steps", "zoom", "fit"):
                raise BuildError(f"{where}: `{name}` can't name a region: a slide uses that key itself")
            cells.setdefault(name, []).append((r, c))
    if not cells:
        raise BuildError(f"{where}: `areas:` has no regions, only `.`")
    for name, spots in cells.items():
        rows = [r for r, _ in spots]
        cols = [c for _, c in spots]
        if len(spots) != (max(rows) - min(rows) + 1) * (max(cols) - min(cols) + 1):
            raise BuildError(f"{where}: region `{name}` must be a rectangle")
    layout = Layout(
        areas,
        _track_sizes(value.get("rows"), len(areas), "rows", where),
        _track_sizes(value.get("columns"), len(areas[0]), "columns", where),
    )
    center = value.get("center") or []
    if isinstance(center, str):
        center = center.replace(",", " ").split()
    if not isinstance(center, list):
        raise BuildError(f"{where}: `center:` must list regions, e.g. `[title]`")
    for name in map(str, center):
        if name not in cells:
            raise BuildError(f"{where}: `center:` names `{name}`, which isn't a region ({', '.join(cells)})")
    layout.center = [str(name) for name in center]
    style = value.get("style") or {}
    if not isinstance(style, dict):
        raise BuildError(f"{where}: `style:` must map regions to a style, e.g. `{{notes: card}}`")
    for name, css in style.items():
        if str(name) not in cells:
            raise BuildError(f"{where}: `style:` names `{name}`, which isn't a region ({', '.join(cells)})")
        layout.style[str(name)] = _resolve_style(css, styles, f"{where}: style of `{name}`")
    return layout


def _track_sizes(value: Any, count: int, what: str, where: str) -> str | None:
    if value is None:
        return None
    sizes = str(value).split()
    if len(sizes) != count:
        raise BuildError(f"{where}: `{what}:` needs {count} size{'s' if count > 1 else ''}, one per {what[:-1]}; got {value!r}")
    for size in sizes:
        if not _TRACK_SIZE.match(size):
            raise BuildError(f"{where}: `{what}:` size `{size}` must be like 1fr, 2.5fr, 30% or auto")
    return " ".join(sizes)


def _layout_slide(entry: dict[str, Any], layouts: dict[str, Layout], styles: dict[str, str], where: str) -> LayoutSlide:
    """`{layout: name or a drawing, region: reference, ...}`."""
    value = entry["layout"]
    name = None
    if isinstance(value, str) and len(value.split()) == 1:
        name = value.strip()
        if name not in layouts:
            known = ", ".join(layouts) or "none"
            raise BuildError(f"{where}: no layout `{name}` (defined in `layouts:`: {known})")
        layout = layouts[name]
    else:
        layout = _layout(value, styles, f"{where}: `layout:`")
    regions: dict[str, Reference | EmptyRegion] = {}
    for key, ref in entry.items():
        key = str(key)
        if key in ("layout", "steps", "zoom", "fit"):
            continue
        if key not in layout.regions:
            raise BuildError(f"{where}: `{key}` isn't a region of the layout ({', '.join(layout.regions)})")
        if isinstance(ref, dict) and "text" in ref:
            regions[key] = _inline_text(ref, styles, f"{where}: region `{key}`")
            continue
        if isinstance(ref, dict) and "section" in ref:
            regions[key] = _zoomed_section(ref, styles, f"{where}: region `{key}`")
            continue
        if isinstance(ref, dict) and set(map(str, ref)) == {"style"}:
            regions[key] = EmptyRegion(_resolve_style(ref["style"], styles, f"{where}: region `{key}`: `style`"))
            continue
        if not isinstance(ref, str) or not ref.strip():
            raise BuildError(
                f"{where}: region `{key}` must be a reference such as `pre.@intro` or `pre.## Introduction`, "
                f"`{{section: ..., zoom: ..., style: ...}}`, `{{text: ...}}` or, for an empty region, `{{style: ...}}`; "
                f"got {ref!r} (quote a heading that holds `: `)"
            )
        regions[key] = ref.strip()
    steps = _steps(entry["steps"], layout, regions, where) if entry.get("steps") is not None else None
    return LayoutSlide(layout, regions, name, steps, _text_zoom(entry.get("zoom"), where), _fit(entry, where))


def _steps(value: Any, layout: Layout, regions: dict[str, Any], where: str) -> list[list[str]]:
    """`steps: [left, right, [notes, flow]]`: the order in which regions appear; a group appears together."""
    if not isinstance(value, list) or not value:
        raise BuildError(f"{where}: `steps:` must list regions in the order they appear, e.g. `[left, right, [a, b]]`")
    steps: list[list[str]] = []
    seen: set[str] = set()
    for item in value:
        group = item if isinstance(item, list) else [item]
        if not group or not all(isinstance(name, str) for name in group):
            raise BuildError(f"{where}: `steps:` holds region names or groups of them (`[a, b]`), got {item!r}")
        for name in group:
            if name not in layout.regions:
                raise BuildError(f"{where}: `steps:` names `{name}`, which isn't a region ({', '.join(layout.regions)})")
            if name in seen:
                raise BuildError(f"{where}: `steps:` names `{name}` twice")
            if name not in regions and name not in layout.style:
                raise BuildError(f"{where}: `steps:` names `{name}`, which shows nothing on this slide (give it content or a style)")
            seen.add(name)
        steps.append(list(group))
    return steps


def _inline_text(value: dict[str, Any], styles: dict[str, str], where: str) -> InlineText:
    unknown = set(map(str, value)) - {"text", "zoom", "style", "reveal", "fit"}
    if unknown:
        raise BuildError(f"{where}: unknown keys: {', '.join(sorted(unknown))} (allowed with `text:`: zoom, style, reveal, fit)")
    text = value["text"]
    if not isinstance(text, (str, int, float)) or isinstance(text, bool) or not str(text).strip():
        raise BuildError(f"{where}: `text:` must hold Markdown, e.g. `text: \"## A title\"`")
    return InlineText(
        str(text), _text_zoom(value.get("zoom"), where), _region_style(value, styles, where), _reveal(value, where),
        _fit(value, where),
    )


def _zoomed_section(value: dict[str, Any], styles: dict[str, str], where: str) -> ZoomedSection:
    unknown = set(map(str, value)) - {"section", "zoom", "style", "reveal", "fit"}
    if unknown:
        raise BuildError(f"{where}: unknown keys: {', '.join(sorted(unknown))} (allowed with `section:`: zoom, style, reveal, fit)")
    ref = value["section"]
    if not isinstance(ref, str) or not ref.strip():
        raise BuildError(f"{where}: `section:` must be a reference, e.g. `talk.@pros`, `talk.## Pros` or `shell`")
    return ZoomedSection(
        ref.strip(), _text_zoom(value.get("zoom"), where), _region_style(value, styles, where), _reveal(value, where),
        _fit(value, where),
    )


def _fit(value: dict[str, Any], where: str) -> str | None:
    fit = value.get("fit")
    if fit is None:
        return None
    if fit not in config.FITS:
        raise BuildError(f"{where}: `fit` is auto (as large as fits) or manual (its zoom sets its size), got {fit!r}")
    return fit


def _reveal(value: dict[str, Any], where: str) -> str | None:
    reveal = value.get("reveal")
    if reveal is None:
        return None
    if reveal not in ("items", "none"):
        raise BuildError(f"{where}: `reveal` is `items` (lists appear item by item) or `none` (no steps), got {reveal!r}")
    return reveal


def _region_style(value: dict[str, Any], styles: dict[str, str], where: str) -> str | None:
    if value.get("style") is None:
        return None
    return _resolve_style(value["style"], styles, f"{where}: `style`")


def _text_zoom(zoom: Any, where: str) -> float | None:
    if zoom is None:
        return None
    low, high = ZOOM_RANGE
    if isinstance(zoom, bool) or not isinstance(zoom, (int, float)) or not low <= zoom <= high:
        raise BuildError(f"{where}: zoom must be a number from {low} to {high:g}, got {zoom!r}")
    return float(zoom)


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


def _style_of(name: str, ref: Reference, layout: Layout) -> dict[str, str]:
    """The region's CSS: the slide's own, or else the layout's."""
    own = ref.style if isinstance(ref, (InlineText, ZoomedSection)) else None
    css = own if own is not None else layout.style.get(name)
    return {"style": css} if css else {}


_STEP_NUMBER = re.compile(rf'{STEP_ATTR}="(\d+)"')


def _number_steps(regions: list[dict[str, Any]], layout: Layout, order: list[list[str]]) -> int:
    """Numbers a layout slide's steps across its regions; returns how many there are.

    Regions not in `order` show at once, their own steps first (in the order of `areas`). Then each entry
    of `order` appears on the next click (a region gets `"step": n`), its regions' own steps following.
    """
    by_name = {r["name"]: r for r in regions}
    named = {name for group in order for name in group}
    total = 0

    def own_steps(region: dict[str, Any], base: int) -> int:
        """Moves the region's own step numbers past `base`; returns the last one."""
        count = region.pop("steps", 0)
        if count and base:
            region["html"] = _STEP_NUMBER.sub(lambda m: f'{STEP_ATTR}="{int(m.group(1)) + base}"', region["html"])
        return base + count

    for name in layout.regions:
        if name in by_name and name not in named:
            total = own_steps(by_name[name], total)
    for group in order:
        total += 1
        for name in group:
            by_name[name]["step"] = total
        for name in group:
            total = own_steps(by_name[name], total)
    return total


def _a(kind: str) -> str:
    return f"{'an' if kind[0] in 'aeiou' else 'a'} {kind}"


def _label(ref: Reference) -> str:
    """A reference as error messages name it."""
    return "text" if isinstance(ref, InlineText) else ref.ref if isinstance(ref, ZoomedSection) else ref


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
            weights = f" font-weight: {font.weights};" if font.weights else ""
            lines.append(f'@font-face {{ font-family: "{family}"; src: url("{src}") format("{font.format}");{weights} }}')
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

    def text(markdown: str, base: Path, reveal: str | None) -> dict[str, Any]:
        """Markdown as a slide or region shows it; images in it are relative to `base`."""
        nonlocal uses_mermaid
        rendered = render(md, markdown, images.resolver(base), reveal)
        uses_mermaid = uses_mermaid or rendered.mermaid
        return {"kind": "text", "html": rendered.html, **({"steps": rendered.steps} if rendered.steps else {})}

    def part(entry: Reference, where: str, reveal: str | None = None) -> dict[str, Any]:
        """What a slide reference shows: a whole slide, or one region of a layout."""
        nonlocal uses_mermaid, uses_terminals
        if isinstance(entry, ZoomedSection):
            zoomed = part(entry.ref, where, entry.reveal)
            for option in ("reveal", "fit"):
                if getattr(entry, option) is not None and zoomed["kind"] != "text":
                    raise BuildError(f"{where}: `{option}` is for Markdown; `{entry.ref}` is {_a(zoomed['kind'])}")
            if entry.fit is not None:
                zoomed["fit"] = entry.fit
            if entry.zoom is not None and zoomed["kind"] != "text":
                raise BuildError(
                    f"{where}: `section:` with a zoom is for Markdown; `{entry.ref}` is {_a(zoomed['kind'])} "
                    "(a page or terminal takes its zoom on its resource)"
                )
            if entry.zoom is not None:
                zoomed["zoom"] = entry.zoom
            return zoomed
        if isinstance(entry, InlineText):
            inline: dict[str, Any] = {"ref": "text", **text(entry.text, deck.path, entry.reveal)}
            if entry.fit is not None:
                inline["fit"] = entry.fit
            if entry.zoom is not None:
                inline["zoom"] = entry.zoom
            return inline
        if entry in deck.resources:
            alias, heading = entry, None
        else:
            alias, dot, heading = entry.partition(".")
            if not dot or alias not in deck.resources:
                old_alias, hash_mark, old_id = entry.partition("#")
                if hash_mark and old_alias in deck.resources:
                    raise BuildError(f"{where}: ids are written `{old_alias}.@{old_id.strip()}`")
                raise BuildError(f"{where}: no resource `{alias}` (defined: {', '.join(deck.resources)})")
        resource = deck.resources[alias]
        if heading is not None and heading.strip().startswith("@"):  # `talk.@why`: the section with that id
            if resource.kind != "markdown":
                raise BuildError(f"{where}: `{alias}` is not a Markdown file, so it has no sections")
            section = find_section_by_id(md, markdown_text(resource), heading.strip()[1:].strip(), where)
            return {"ref": entry, **text(section, resource.path, reveal)}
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
            mermaid = False
            slide |= text(section, resource.path, reveal)
        elif resource.kind == "markdown":
            mermaid = False
            slide |= text(markdown_text(resource), resource.path, reveal)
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
        return slide

    slides: list[dict[str, Any]] = []
    for n, entry in enumerate(deck.slides, 1):
        if isinstance(entry, LayoutSlide):
            where = f"{deck.path}: slide {n} (layout{' ' + entry.name if entry.name else ''})"
            layout = entry.layout
            slide: dict[str, Any] = {
                "kind": "layout",
                "ref": entry.name or "layout",
                "areas": [" ".join(row) for row in layout.areas],
            }
            if entry.zoom is not None:
                slide["zoom"] = entry.zoom
            if entry.fit is not None:
                slide["fit"] = entry.fit
            if layout.rows:
                slide["rows"] = layout.rows
            if layout.columns:
                slide["columns"] = layout.columns
            slide["regions"] = [
                {
                    "name": name,
                    **({"center": True} if name in layout.center else {}),
                    **part(ref, f"{where}, region `{name}` `{_label(ref)}`"),
                    **_style_of(name, ref, layout),
                }
                if not isinstance(ref, EmptyRegion)
                else {"name": name, "kind": "empty", "style": ref.style}
                for name, ref in entry.regions.items()
            ]
            # a region the slide leaves out is drawn empty when the layout styles it, so its box shows
            slide["regions"] += [
                {"name": name, "kind": "empty", "style": layout.style[name]}
                for name in layout.regions
                if name not in entry.regions and name in layout.style
            ]
            steps = _number_steps(slide["regions"], layout, entry.steps or [])
            if steps:
                slide["steps"] = steps
            slides.append(slide)
        else:
            slides.append(part(entry, f"{deck.path}: slide {n} `{_label(entry)}`"))

    player = package_files.files("ixia") / "player"
    data = {
        "title": deck.title,
        "scale": {"min": deck.settings.scale_min, "max": deck.settings.scale_max},
        **({"fit": "manual"} if deck.settings.fit == "manual" else {}),
        **({"zoom": deck.settings.zoom} if deck.settings.zoom != 1 else {}),
        "transition": deck.settings.transition,
        "slides": slides,
    }
    if served:
        data["reload"] = True  # `ixia serve` tells the page when the deck has been rebuilt
    if deck.settings.transition_speed != 1:
        data["transitionSpeed"] = deck.settings.transition_speed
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
    deck_css = ""
    if deck.settings.css is not None:
        (out_dir / "deck.css").write_text(deck.settings.css.read_text(encoding="utf-8"), encoding="utf-8")
        deck_css = '<link rel="stylesheet" href="deck.css">'
    page = (player / "index.html").read_text(encoding="utf-8")
    page = (
        page.replace("{{TITLE}}", html.escape(deck.title))
        .replace("{{FONTS}}", _font_css(deck.settings, assets) + "\n" + code_css())
        .replace("{{CSS}}", deck_css)
        .replace("{{MERMAID}}", mermaid_script)
        .replace("{{TERMINAL}}", terminal_scripts)
    )
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    result.inputs = {deck_path.resolve(), *assets.sources}
    result.inputs |= {r.path.resolve() for r in deck.resources.values() if r.path is not None}
    if deck.settings.css is not None:
        result.inputs.add(deck.settings.css.resolve())
    if user_config is not None and user_config.is_file():
        result.inputs.add(user_config.resolve())
    return result
