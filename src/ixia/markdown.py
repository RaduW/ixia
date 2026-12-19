"""Markdown as written in Obsidian: finding sections by heading, and rendering them to HTML."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from ixia import BuildError

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".bmp"}

# resolve_image(src, wiki) -> (the URL to use in the presentation, a size to set if the image has none)
ImageResolver = Callable[[str, bool], tuple[str, tuple[float, float] | None]]

_SIZE = re.compile(r"^\s*(\d+)(?:\s*x\s*(\d+))?\s*$")

# Names people write after ``` that Pygments doesn't know as such.
LANGUAGE_ALIASES = {"kt": "kotlin", "kts": "kotlin", "mjs": "javascript", "cjs": "javascript", "mts": "typescript",
                    "cts": "typescript", "py3": "python", "shell": "bash", "zsh": "bash", "yml": "yaml"}
CODE_STYLE = "default"  # Pygments style for code blocks; player.css gives the background


def highlight(code: str, language: str) -> str | None:
    """The code as highlighted HTML (spans with Pygments classes), or None for an unknown language."""
    name = LANGUAGE_ALIASES.get(language.lower(), language.lower())
    try:
        lexer = get_lexer_by_name(name, stripnl=False, ensurenl=False)
    except ClassNotFound:
        return None
    return pygments_highlight(code, lexer, HtmlFormatter(nowrap=True))


def code_css() -> str:
    """The colours for highlighted code, for the page: only the token rules, not Pygments' own background,
    line height or line numbers."""
    rules = HtmlFormatter(style=CODE_STYLE).get_style_defs(".content pre.highlight").splitlines()
    return "\n".join(r for r in rules if r.startswith(".content pre.highlight .") and " .hll " not in r)


def strip_front_matter(text: str) -> str:
    """Drop a YAML front matter block (`---` … `---`) at the very start, as Obsidian notes have."""
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() in ("---", "..."):
                return "\n".join(lines[i + 1 :])
    return text


def _wikilink(state: StateInline, silent: bool) -> bool:
    """`![[image.png|300]]` embeds an image; `[[Note|label]]` becomes its label as plain text."""
    src, pos = state.src, state.pos
    embed = src.startswith("![[", pos)
    if not embed and not src.startswith("[[", pos):
        return False
    start = pos + (3 if embed else 2)
    end = src.find("]]", start)
    if end < 0:
        return False
    inner = src[start:end]
    if "\n" in inner or not inner.strip():
        return False
    if not silent:
        target, _, label = inner.partition("|")
        target, label = target.strip(), label.strip()
        is_image = PurePosixPath(target.split("#")[0]).suffix.lower() in IMAGE_SUFFIXES
        if embed and is_image:
            token = state.push("image", "img", 0)
            token.attrs = {"src": target, "alt": ""}
            token.meta = {"wiki": True}
            alt = ""
            size = _SIZE.match(label)
            if size:
                token.attrs["width"] = size.group(1)
                if size.group(2):
                    token.attrs["height"] = size.group(2)
            else:
                alt = label
            text = Token("text", "", 0)
            text.content = alt
            token.children = [text]
            token.content = alt
        else:
            # A link to a note, or an embedded note (out of scope): show its name.
            token = state.push("text", "", 0)
            token.content = label or target.lstrip("#").replace("#", " > ")
    state.pos = end + 2
    return True


def make_parser() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    md.inline.ruler.before("link", "wikilink", _wikilink)

    default_fence = md.renderer.rules["fence"]
    default_code_block = md.renderer.rules["code_block"]
    default_image = md.renderer.rules["image"]

    def stepped(html: str, token: Token) -> str:
        """Its step on the <pre> these write themselves (the token's attributes would land on <code>)."""
        step = token.meta.get("step")
        return html.replace("<pre", f'<pre {STEP_ATTR}="{step}"', 1) if step else html

    def fence(self, tokens, idx, options, env):  # noqa: ANN001
        token = tokens[idx]
        language = token.info.strip().split(maxsplit=1)[0] if token.info.strip() else ""
        if language == "mermaid":
            env["uses_mermaid"] = True
            return stepped(f'<pre class="mermaid">{escapeHtml(token.content)}</pre>\n', token)
        if language:
            code = highlight(token.content, language)
            if code is not None:
                html = f'<pre class="highlight"><code class="language-{escapeHtml(language)}">{code}</code></pre>\n'
                return stepped(html, token)
        return stepped(default_fence(tokens, idx, options, env), token)

    def code_block(self, tokens, idx, options, env):  # noqa: ANN001
        return stepped(default_code_block(tokens, idx, options, env), tokens[idx])

    def image(self, tokens, idx, options, env):  # noqa: ANN001
        token = tokens[idx]
        resolve: ImageResolver | None = env.get("resolve_image")
        if resolve is not None:
            src, size = resolve(str(token.attrGet("src") or ""), bool(token.meta.get("wiki")))
            token.attrSet("src", src)
            if size and not token.attrGet("width") and not token.attrGet("height"):
                token.attrSet("width", f"{size[0]:g}")
                token.attrSet("height", f"{size[1]:g}")
        return default_image(tokens, idx, options, env)

    md.add_render_rule("fence", fence)
    md.add_render_rule("code_block", code_block)
    md.add_render_rule("image", image)
    return md


@dataclass
class Heading:
    level: int
    text: str  # plain text, as shown
    line: int  # 0-based line where it starts


def _plain(tokens: list[Token] | None) -> str:
    parts: list[str] = []
    for token in tokens or []:
        if token.type in ("text", "code_inline"):
            parts.append(token.content)
        elif token.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif token.type == "image":
            parts.append(_plain(token.children))
    return "".join(parts)


def normalize(text: str) -> str:
    """For forgiving heading matches: case, spacing and trailing punctuation don't count."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = " ".join(text.split())
    return text.rstrip(" .:!?;,…").strip()


def headings(md: MarkdownIt, text: str) -> list[Heading]:
    tokens = md.parse(text, {})
    found = []
    for i, token in enumerate(tokens):
        if token.type == "heading_open" and token.map:
            found.append(Heading(int(token.tag[1]), _plain(tokens[i + 1].children).strip(), token.map[0]))
    return found


# A section's id, for references that survive a change of its heading's wording: an HTML comment at the end of
# the heading's line, or alone on the line below it: `## Why queues <!-- @why -->`, referred to as `talk.@why`.
# Invisible when rendered. Alone on a line anywhere else, it starts a block of text without a heading: the
# lines after it, up to the next heading or the next such id (see text_blocks).
_ID_COMMENT = re.compile(r"<!--\s*@([A-Za-z0-9_][A-Za-z0-9_-]*)\s*-->")


def section_ids(md: MarkdownIt, text: str, where: str) -> dict[str, Heading]:
    """The sections that have an id, by id."""
    return _ids(md, text, where)[0]


def _ids(md: MarkdownIt, text: str, where: str) -> tuple[dict[str, Heading], dict[str, tuple[int, int]]]:
    """Ids on headings (id -> heading), and ids that start a block of text (id -> its first and end line)."""
    lines = text.split("\n")
    found_headings = headings(md, text)
    ids: dict[str, Heading] = {}
    used_lines: set[int] = set()  # lines whose id belongs to the heading above
    for h in found_headings:
        found = _ID_COMMENT.search(lines[h.line])
        below = lines[h.line + 1].strip() if h.line + 1 < len(lines) else ""
        if found is None and (alone := _ID_COMMENT.fullmatch(below)):
            found = alone
            used_lines.add(h.line + 1)
        if found is None:
            continue
        if found.group(1) in ids:
            raise BuildError(f"{where}: the id @{found.group(1)} is on two headings: “{ids[found.group(1)].text}” and “{h.text}”")
        ids[found.group(1)] = h

    # An id alone on its line elsewhere (an HTML block of its own at the top level, so not in code or a list)
    # starts a block, which runs to the next heading or block id.
    starts = []
    for token in md.parse(text, {}):
        if token.type == "html_block" and token.level == 0 and token.map and token.map[0] not in used_lines:
            alone = _ID_COMMENT.fullmatch(token.content.strip())
            if alone:
                starts.append((token.map[0], alone.group(1)))
    stops = sorted([h.line for h in found_headings] + [line for line, _ in starts])
    blocks: dict[str, tuple[int, int]] = {}
    for line, name in starts:
        if name in ids or name in blocks:
            raise BuildError(f"{where}: the id @{name} is used twice")
        end = next((stop for stop in stops if stop > line), len(lines))
        blocks[name] = (line + 1, end)
    return ids, blocks


def find_section_by_id(md: MarkdownIt, text: str, section_id: str, where: str) -> str:
    """The section whose heading carries `<!-- @section_id -->`, as find_section gives it; or the block of text
    that the id starts, alone on its line."""
    ids, blocks = _ids(md, text, where)
    if section_id in blocks:
        start, end = blocks[section_id]
        block = "\n".join(text.split("\n")[start:end]).strip("\n")
        if not block.strip():
            raise BuildError(f"{where}: the block @{section_id} holds no text (it runs to the next heading or id)")
        return block + "\n"
    if section_id not in ids:
        names = [*ids, *blocks]
        known = ", ".join(f"@{i}" for i in names[:12]) or "none (add `<!-- @id -->` after a heading, or alone above some text)"
        hint = ""
        if re.search(rf"<!--\s*{re.escape(section_id)}\s*-->", text):  # the id written without its @
            hint = f" (the file has `<!-- {section_id} -->`, without the @: write `<!-- @{section_id} -->`)"
        raise BuildError(f"{where}: no section with the id @{section_id}. Ids in the file: {known}{hint}")
    return _section(text, headings(md, text), ids[section_id])


def _section(text: str, found: list[Heading], match: Heading) -> str:
    lines = text.split("\n")
    end = len(lines)
    for h in found:
        if h.line > match.line and h.level <= match.level:
            end = h.line
            break
    return "\n".join(lines[match.line : end]).strip("\n") + "\n"


def find_section(md: MarkdownIt, text: str, level: int | None, title: str, where: str) -> tuple[str, str | None]:
    """The heading and what's under it, up to the next heading of the same level or higher.

    Returns the section's Markdown and a warning, if the match needed a different heading level.
    """
    wanted = normalize(title)
    found = headings(md, text)
    match = next((h for h in found if h.text and normalize(h.text) == wanted and level in (None, h.level)), None)
    warning = None
    if match is None and level is not None:
        match = next((h for h in found if normalize(h.text) == wanted), None)
        if match is not None:
            warning = f"{where}: no level-{level} heading “{title}”; using the level-{match.level} one"
    if match is None:
        listed = ", ".join(f"{'#' * h.level} {h.text}" for h in found[:12])
        more = " …" if len(found) > 12 else ""
        hint = f" Headings in the file: {listed}{more}" if found else " The file has no headings."
        raise BuildError(f"{where}: heading not found: “{title}”.{hint}")
    return _section(text, found, match), warning


@dataclass
class Rendered:
    html: str
    mermaid: bool  # it holds Mermaid diagrams
    steps: int = 0  # how many steps it appears in after the first (0: shown at once)


def render(md: MarkdownIt, text: str, resolve_image: ImageResolver, reveal: str | None = None) -> Rendered:
    """HTML for the Markdown. `reveal`: None (its `<!-- pause -->` and `<!-- reveal -->` markers make
    steps), "items" (every top-level list too) or "none" (no steps)."""
    env: dict = {"resolve_image": resolve_image}
    tokens = md.parse(text, env)
    steps = _mark_steps(tokens, reveal)
    html = md.renderer.render(tokens, md.options, env)
    return Rendered(html, bool(env.get("uses_mermaid")), steps)


# Steps: a part that appears later carries its step number (1, 2, …) in this attribute.
STEP_ATTR = "data-ixia-step"
_STEP_MARKER = re.compile(r"^\s*<!--\s*(pause|reveal)\s*-->\s*$")
_LISTS = ("bullet_list_open", "ordered_list_open")


def _mark_steps(tokens: list[Token], reveal: str | None) -> int:
    """Numbers the top-level blocks by the step they appear at; returns the number of steps.

    `<!-- pause -->`: the next block starts a step. A list after `<!-- reveal -->` (every top-level list
    with reveal "items") gives each of its items a step, nested lists coming with their item; a pause just
    before such a list adds no empty step. A block after it with no pause comes with its last item.
    """
    if reveal == "none":
        return 0
    step, pause, reveal_next = 0, False, False
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.level != 0 or token.nesting == -1:
            i += 1
            continue
        marker = _STEP_MARKER.match(token.content) if token.type == "html_block" else None
        if marker:
            pause, reveal_next = (True, reveal_next) if marker.group(1) == "pause" else (pause, True)
            i += 1
            continue
        if token.type in _LISTS and (reveal_next or reveal == "items"):
            j = i + 1
            while not (tokens[j].level == 0 and tokens[j].nesting == -1):  # up to the list's end
                if tokens[j].type == "list_item_open" and tokens[j].level == 1:
                    step += 1
                    tokens[j].attrSet(STEP_ATTR, str(step))
                j += 1
            pause = reveal_next = False
            i = j + 1
            continue
        if pause:
            step += 1
        pause = reveal_next = False
        if step:
            _set_step(token, step)
        i += 1
    return step


def _set_step(token: Token, step: int) -> None:
    if token.type in ("fence", "code_block"):
        token.meta["step"] = step  # their renderers put it on the <pre>
    elif token.type == "html_block":
        token.content = f'<div {STEP_ATTR}="{step}">\n{token.content}</div>\n'
    else:
        token.attrSet(STEP_ATTR, str(step))
