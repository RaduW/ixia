"""Settings: built-in defaults, overridden by the user config, overridden by the deck file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ixia import BuildError

FONT_ROLES = ("text", "headings", "code", "terminal")
FONT_FILE_SUFFIXES = {".woff2": "woff2", ".woff": "woff", ".ttf": "truetype", ".otf": "opentype"}
SETTING_KEYS = ("fonts", "css", "scale", "vault", "transition", "fit", "zoom")
ZOOM_RANGE = (0.25, 4.0)  # the presentation's zoom, a slide's and a region's
FITS = ("auto", "manual")  # auto: text as large as fits, within scale.min/max; manual: zoom × a base size
TRANSITIONS = ("none", "fade", "canvas")
SPEED_RANGE = (0.1, 10.0)  # transition speed: a multiplier on the built-in timings

_FONTS = Path(__file__).parent / "player" / "fonts"

DEFAULT_SCALE_MIN = 2.5  # body text, in % of the screen height
DEFAULT_SCALE_MAX = 4.0  # was 8%: sparse slides stopped growing too late; the same as fit: manual at zoom 1


@dataclass
class Font:
    """A font for one role: either a name (used if installed) or a file (bundled)."""

    name: str | None = None
    file: Path | None = None
    weights: str | None = None  # a variable font's weight range, e.g. "100 900"

    @property
    def format(self) -> str:
        assert self.file is not None
        return FONT_FILE_SUFFIXES[self.file.suffix.lower()]


# Fonts bundled with the player, chosen by name in `fonts:` (any case).
BUILTIN_FONTS = {
    "inter": Font(file=_FONTS / "InterVariable.woff2", weights="100 900"),  # neutral sans-serif, every weight
    "excalifont": Font(file=_FONTS / "Excalifont-Regular.woff2"),  # Excalidraw's hand-drawn font
}


def default_fonts() -> dict[str, Font]:
    """Inter for text and headings; code in the system's monospace font."""
    return {"text": BUILTIN_FONTS["inter"], "headings": BUILTIN_FONTS["inter"]}


@dataclass
class Settings:
    fonts: dict[str, Font] = field(default_factory=default_fonts)
    css: Path | None = None  # a stylesheet of the deck's own, loaded after the player's
    scale_min: float = DEFAULT_SCALE_MIN
    scale_max: float = DEFAULT_SCALE_MAX
    fit: str = "auto"
    zoom: float = 1.0  # every slide's text size: × each slide's and region's own zoom
    vault: Path | None = None
    transition: str = "fade"
    transition_speed: float = 1.0  # 2: twice as fast, 0.5: half as fast


def user_config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(base).expanduser() / "ixia" / "config.yaml"


def resolve_path(value: str, base_dir: Path) -> Path:
    """A path as written in a deck or config file: `~` expanded, relative to the file's folder."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base_dir / path)


def parse_percent(value: Any, where: str) -> float:
    """`2.5%`, `"2.5%"` or `2.5`: a percentage of the screen height."""
    if isinstance(value, bool):
        raise BuildError(f"{where}: expected a percentage such as 2.5%, got {value!r}")
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip().removesuffix("%").strip()
        try:
            number = float(text)
        except ValueError:
            raise BuildError(f"{where}: expected a percentage such as 2.5%, got {value!r}") from None
    else:
        raise BuildError(f"{where}: expected a percentage such as 2.5%, got {value!r}")
    if not 0 < number <= 100:
        raise BuildError(f"{where}: {value!r} is outside 0–100%")
    return number


def apply_settings(settings: Settings, data: dict[str, Any], base_dir: Path, source: str) -> None:
    """Apply the settings found in `data` (a deck or config file) on top of `settings`."""
    if "fonts" in data and data["fonts"] is not None:
        fonts = data["fonts"]
        if not isinstance(fonts, dict):
            raise BuildError(f"{source}: `fonts` must map roles ({', '.join(FONT_ROLES)}) to fonts")
        for role, value in fonts.items():
            if role not in FONT_ROLES:
                raise BuildError(f"{source}: unknown font role `{role}` (use {', '.join(FONT_ROLES)})")
            if value is None:
                settings.fonts.pop(role, None)
                continue
            if not isinstance(value, str) or not value.strip():
                raise BuildError(f"{source}: font for `{role}` must be a font name or a font file")
            value = value.strip()
            if Path(value).suffix.lower() in FONT_FILE_SUFFIXES:
                path = resolve_path(value, base_dir)
                if not path.is_file():
                    raise BuildError(f"{source}: font file for `{role}` not found: {path}")
                settings.fonts[role] = Font(file=path)
            elif value.lower() in BUILTIN_FONTS:
                settings.fonts[role] = BUILTIN_FONTS[value.lower()]
            else:
                settings.fonts[role] = Font(name=value)

    if "css" in data and data["css"] is not None:
        css = resolve_path(str(data["css"]), base_dir)
        if css.suffix.lower() != ".css":
            raise BuildError(f"{source}: `css` must be a .css file, got `{data['css']}`")
        if not css.is_file():
            raise BuildError(f"{source}: css file not found: {css}")
        settings.css = css

    if "scale" in data and data["scale"] is not None:
        scale = data["scale"]
        if not isinstance(scale, dict):
            raise BuildError(f"{source}: `scale` must have `min` and/or `max`")
        for key in scale:
            if key not in ("min", "max"):
                raise BuildError(f"{source}: unknown scale setting `{key}` (use min, max)")
        if "min" in scale:
            settings.scale_min = parse_percent(scale["min"], f"{source}: scale.min")
        if "max" in scale:
            settings.scale_max = parse_percent(scale["max"], f"{source}: scale.max")

    if "zoom" in data and data["zoom"] is not None:
        zoom, (low, high) = data["zoom"], ZOOM_RANGE
        if isinstance(zoom, bool) or not isinstance(zoom, (int, float)) or not low <= zoom <= high:
            raise BuildError(f"{source}: zoom must be a number from {low} to {high:g}, got {zoom!r}")
        settings.zoom = float(zoom)

    if "fit" in data and data["fit"] is not None:
        fit = str(data["fit"]).strip().lower()
        if fit not in FITS:
            raise BuildError(f"{source}: `fit` is auto (text as large as fits) or manual (its zoom sets its size), got `{data['fit']}`")
        settings.fit = fit

    if "transition" in data and data["transition"] is not None:
        # `transition: canvas`, or `transition: {kind: canvas, speed: 0.5}`; each sets only what it gives
        value = data["transition"]
        kind, speed = (value.get("kind"), value.get("speed")) if isinstance(value, dict) else (value, None)
        if isinstance(value, dict):
            unknown = set(map(str, value)) - {"kind", "speed"}
            if unknown or not value:
                raise BuildError(
                    f"{source}: `transition` takes kind and/or speed, e.g. `{{kind: canvas, speed: 0.5}}`"
                    + (f" (unknown: {', '.join(sorted(unknown))})" if unknown else "")
                )
        if kind is not None:
            transition = str(kind).strip().lower()
            if transition not in TRANSITIONS:
                raise BuildError(f"{source}: unknown transition `{kind}` (use {', '.join(TRANSITIONS)})")
            settings.transition = transition
        if speed is not None:
            low, high = SPEED_RANGE
            if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not low <= speed <= high:
                raise BuildError(f"{source}: transition speed must be a number from {low:g} to {high:g}, got {speed!r}")
            settings.transition_speed = float(speed)

    if "vault" in data and data["vault"] is not None:
        vault = resolve_path(str(data["vault"]), base_dir)
        if not vault.is_dir():
            raise BuildError(f"{source}: vault folder not found: {vault}")
        settings.vault = vault


def load_user_settings(path: Path | None) -> Settings:
    """The built-in defaults with the user config applied, if there is one."""
    import yaml

    settings = Settings()
    if path is None or not path.is_file():
        return settings
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise BuildError(f"{path}: not valid YAML: {e}") from None
    if not isinstance(data, dict):
        raise BuildError(f"{path}: expected settings ({', '.join(SETTING_KEYS)})")
    unknown = set(data) - set(SETTING_KEYS)
    if unknown:
        raise BuildError(f"{path}: unknown settings: {', '.join(sorted(unknown))}")
    apply_settings(settings, data, path.parent, str(path))
    return settings


def check(settings: Settings, source: str) -> None:
    if settings.scale_min > settings.scale_max:
        raise BuildError(
            f"{source}: scale.min ({settings.scale_min}%) is larger than scale.max ({settings.scale_max}%)"
        )
