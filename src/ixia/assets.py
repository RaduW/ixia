"""Copying files into the presentation, and finding the images Markdown refers to."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit

from ixia import BuildError

_REMOTE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
_PAGE_REF = re.compile(r"""\b(?:src|href|poster)\s*=\s*["']([^"'#?]+)""", re.IGNORECASE)


def url(path: PurePosixPath | str) -> str:
    return quote(str(path))


# Added to every embedded page. Once a page has the keys (after a click in it), the slides no longer hear them;
# these keys are handed back: Escape (back to the slides), PageDown / PageUp (next / previous: what presenter
# clickers send). Everything else, the arrows included, stays with the page.
KEY_BRIDGE = """<script>/* ixia: hand Escape, PageDown and PageUp back to the slides */
(function () {
  if (window.parent === window) return;
  window.addEventListener("keydown", function (e) {
    if (e.key === "Escape" || e.key === "PageDown" || e.key === "PageUp") {
      e.preventDefault();
      e.stopImmediatePropagation();
      window.parent.postMessage({ ixia: "key", key: e.key }, "*");
    }
  }, true);
})();
</script>
"""

_BODY_END = re.compile(r"</body\s*>", re.IGNORECASE)


def with_key_bridge(html: str) -> str:
    ends = list(_BODY_END.finditer(html))
    if ends:
        at = ends[-1].start()
        return html[:at] + KEY_BRIDGE + html[at:]
    return html + "\n" + KEY_BRIDGE


class AssetStore:
    """Copies files under `assets/` of the presentation, each source once, without name clashes."""

    def __init__(self, out_dir: Path):
        self.out_dir = out_dir
        self._copied: dict[tuple[Path, str], PurePosixPath] = {}
        self._taken: set[str] = set()
        self.sources: set[Path] = set()  # every file copied in, for `ixia serve` to watch

    def _target(self, folder: str, name: str) -> PurePosixPath:
        stem, suffix = os.path.splitext(name)
        candidate, n = name, 2
        while f"{folder}/{candidate}".lower() in self._taken:
            candidate, n = f"{stem}-{n}{suffix}", n + 1
        self._taken.add(f"{folder}/{candidate}".lower())
        return PurePosixPath("assets") / folder / candidate

    def add(self, source: Path, folder: str) -> str:
        """Copy `source` into `assets/<folder>/` and return its URL, relative to index.html."""
        key = (source.resolve(), folder)
        self.sources.add(key[0])
        if key not in self._copied:
            target = self._target(folder, source.name)
            destination = self.out_dir / target
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            self._copied[key] = target
        return url(self._copied[key])

    def add_page(self, source: Path, name: str, warnings: list[str]) -> str:
        """Copy an HTML page into its own folder, with the local files it refers to.

        References that point outside the page's folder (`../x`) are not copied, and reported.
        """
        folder = self._target("pages", name)
        page_dir = self.out_dir / folder
        page_dir.mkdir(parents=True, exist_ok=True)
        html = source.read_text(encoding="utf-8", errors="replace")
        self.sources.add(source.resolve())
        (page_dir / source.name).write_text(with_key_bridge(html), encoding="utf-8")
        for ref in sorted(set(_PAGE_REF.findall(html))):
            if _REMOTE.match(ref) or ref.startswith(("/", "//")):
                continue
            relative = PurePosixPath(unquote(ref))
            if ".." in relative.parts:
                warnings.append(f"{source}: `{ref}` points outside the page's folder; not copied")
                continue
            file = source.parent / relative
            if file.is_file():
                self.sources.add(file.resolve())
                (page_dir / relative).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, page_dir / relative)
            elif file.is_dir():
                warnings.append(f"{source}: `{ref}` is a folder; not copied")
        return url(folder / source.name)


_SVG_ROOT = re.compile(r"<svg\b[^>]*>", re.IGNORECASE | re.DOTALL)
_SVG_ATTR = re.compile(r"""\b(width|height|viewBox)\s*=\s*["']([^"']*)["']""", re.IGNORECASE)
_NUMBER = re.compile(r"^\s*([0-9.]+)\s*(px)?\s*$")


def svg_size(path: Path) -> tuple[float, float] | None:
    """The size of an SVG that gives only a viewBox, which in an <img> would otherwise have none.

    None when the SVG states its own width and height in pixels (or isn't an SVG one can read).
    """
    if path.suffix.lower() != ".svg":
        return None
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:20000]
    except OSError:
        return None
    root = _SVG_ROOT.search(head)
    if not root:
        return None
    attrs = {k.lower(): v for k, v in _SVG_ATTR.findall(root.group(0))}
    width, height = _NUMBER.match(attrs.get("width", "")), _NUMBER.match(attrs.get("height", ""))
    if width and height:
        return None
    box = attrs.get("viewbox", "").replace(",", " ").split()
    try:
        w, h = float(box[2]), float(box[3])
    except (IndexError, ValueError):
        return None
    return (w, h) if w > 0 and h > 0 else None


def find_vault(start: Path) -> Path | None:
    """The nearest folder at or above `start` that holds `.obsidian/`."""
    for folder in [start, *start.parents]:
        if (folder / ".obsidian").is_dir():
            return folder
    return None


class ImageFinder:
    """Finds images for `![](path)` (relative to the note) and `![[name]]` (Obsidian: by name, in the vault)."""

    def __init__(self, assets: AssetStore, vault: Path | None, warnings: list[str]):
        self.assets = assets
        self.vault = vault
        self.warnings = warnings
        self._indexes: dict[Path, dict[str, list[Path]]] = {}

    def _index(self, vault: Path) -> dict[str, list[Path]]:
        if vault not in self._indexes:
            index: dict[str, list[Path]] = {}
            for folder, dirs, files in os.walk(vault):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for name in sorted(files):
                    index.setdefault(name.casefold(), []).append(Path(folder) / name)
            self._indexes[vault] = index
        return self._indexes[vault]

    def resolver(self, note: Path):
        """The resolve_image callback for one Markdown file."""
        vault = self.vault or find_vault(note.parent)

        def resolve(src: str, wiki: bool) -> tuple[str, tuple[float, float] | None]:
            if not src:
                raise BuildError(f"{note}: an image without a path")
            if not wiki and (_REMOTE.match(src) or src.startswith("//")):
                if not src.startswith("data:"):
                    self.warnings.append(f"{note}: {src} is loaded from the internet when shown")
                return src, None
            file = self._find(note, vault, src, wiki)
            return self.assets.add(file, "images"), svg_size(file)

        return resolve

    def _find(self, note: Path, vault: Path | None, src: str, wiki: bool) -> Path:
        if not wiki:
            path = unquote(urlsplit(src).path)
            file = note.parent / path
            if file.is_file():
                return file
            raise BuildError(f"{note}: image not found: {src} (looked for {file})")

        target = src.split("#")[0].strip()
        candidates = [note.parent / target]
        if vault is not None:
            candidates.append(vault / target)
        for file in candidates:
            if file.is_file():
                return file
        # By name, anywhere in the vault; without a vault, in the note's folder and below.
        root = vault or note.parent
        name = PurePosixPath(target).name.casefold()
        matches = self._index(root).get(name, [])
        if "/" in target:  # ![[img/x.png]]: prefer files whose path ends that way
            tail = target.casefold()
            matches = [m for m in matches if m.as_posix().casefold().endswith("/" + tail)] or matches
        if matches:
            return sorted(matches, key=lambda m: (len(m.parts), str(m)))[0]
        if vault is not None:
            raise BuildError(f"{note}: image not found: ![[{src}]] (not next to the note, nor in the vault {vault})")
        raise BuildError(
            f"{note}: image not found: ![[{src}]] (not in the note's folder or below it; no Obsidian vault"
            " found above it, and the deck sets no `vault:`)"
        )
