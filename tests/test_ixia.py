import json
import re
from pathlib import Path

import pytest

from ixia import BuildError
from ixia.assets import svg_size
from ixia.build import build, load_deck
from ixia.cli import main
from ixia.markdown import find_section, make_parser, normalize, render, strip_front_matter

DOC = """\
# Title

Intro.

## Introduction

Hello.

### Detail

Deeper.

## A note: with a colon

Note text.

# Second Chapter

## Introduction

The second one.
"""


def section(text, level, title):
    md = make_parser()
    content, warning = find_section(md, text, level, title, "test")
    return content, warning


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def slides_of(out: Path) -> dict:
    text = (out / "slides.js").read_text(encoding="utf-8")
    return json.loads(text.removeprefix("window.IXIA = ").rstrip().removesuffix(";"))


# ---- Sections ----


def test_section_runs_to_next_heading_of_same_or_higher_level():
    content, _ = section(DOC, 2, "Introduction")
    assert content.startswith("## Introduction")
    assert "### Detail" in content and "Deeper." in content
    assert "A note" not in content


def test_h1_section_runs_to_next_h1():
    content, _ = section(DOC, 1, "Title")
    assert "## A note" in content
    assert "Second Chapter" not in content


def test_deepest_section_stops_at_any_higher_heading():
    content, _ = section(DOC, 3, "Detail")
    assert content.strip() == "### Detail\n\nDeeper."


def test_first_match_wins():
    content, _ = section(DOC, 2, "Introduction")
    assert "Hello." in content and "second one" not in content


def test_forgiving_match():
    content, warning = section(DOC, 2, "  a NOTE:   with a colon ")
    assert "Note text." in content and warning is None


def test_other_level_is_used_with_a_warning():
    content, warning = section(DOC, 2, "Detail")
    assert "Deeper." in content
    assert warning and "level-3" in warning


def test_no_level_matches_any():
    content, warning = section(DOC, None, "Second Chapter")
    assert content.startswith("# Second Chapter") and warning is None


def test_missing_heading_lists_the_headings():
    with pytest.raises(BuildError, match="heading not found.*## Introduction"):
        section(DOC, 2, "Nope")


def test_heading_inside_code_block_is_not_a_heading():
    text = "## Real\n\n```\n## Not a heading\n```\n\nAfter.\n"
    content, _ = section(text, 2, "Real")
    assert "After." in content
    with pytest.raises(BuildError):
        section(text, 2, "Not a heading")


def test_heading_with_emphasis_matches_plain_text():
    content, _ = section("## The **big** `idea`!\n\nX\n", 2, "the big idea")
    assert "X" in content


def test_front_matter_is_dropped():
    assert strip_front_matter("---\ntags: [a]\n---\n# T\n") == "# T\n"
    assert strip_front_matter("---\n\nno end") == "---\n\nno end"


def test_normalize():
    assert normalize("  Hello   World: ") == "hello world"


# ---- Rendering ----


def test_mermaid_block_and_wikilinks():
    rendered = render(make_parser(), "```mermaid\nflowchart LR\n a-->b\n```\n\nSee [[Other note|that]].\n",
                      lambda src, wiki: (src, None))
    html = rendered.html
    assert rendered.mermaid
    assert '<pre class="mermaid">flowchart LR\n a--&gt;b\n</pre>' in html
    assert "See that." in html


def test_obsidian_image_width():
    seen = []

    def resolve(src, wiki):
        seen.append((src, wiki))
        return "assets/images/x.png", None

    html = render(make_parser(), "![[x.png|300]] and ![alt](y.png)\n", resolve).html
    assert seen == [("x.png", True), ("y.png", False)]
    assert 'width="300"' in html


def test_svg_size_from_viewbox(tmp_path):
    only_box = write(tmp_path / "a.svg", '<?xml version="1.0"?><svg viewBox="0 0 550 1883"><svg width="1"/></svg>')
    sized = write(tmp_path / "b.svg", '<svg width="10" height="20" viewBox="0 0 1 2"></svg>')
    assert svg_size(only_box) == (550, 1883)
    assert svg_size(sized) is None


# ---- Building ----


@pytest.fixture
def deck(tmp_path):
    write(tmp_path / "talk.md", DOC + "\n## Pictures\n\n![a](img/a.png) ![[b.png|100]]\n")
    write(tmp_path / "img/a.png", "png")
    write(tmp_path / "deep/er/b.png", "png")
    write(tmp_path / "flow.mermaid", "flowchart LR\n a-->b\n")
    write(tmp_path / "page/anim.html", '<link href="style.css"><img src="../up.png"><script src="https://x/y.js">')
    write(tmp_path / "page/style.css", "body{}")
    write(tmp_path / "pic.svg", '<svg viewBox="0 0 40 30"></svg>')
    return write(
        tmp_path / "talk.yaml",
        """\
title: Test
resources:
  pre: talk.md
  dia: flow.mermaid
  ani: page/anim.html
  pic: pic.svg
slides:
  - pre.## Introduction
  - pre.## A note: with a colon
  - pre.## Pictures
  - dia
  - ani
  - pic
fonts:
  code: JetBrains Mono
scale:
  min: 3%
""",
    )


def test_build(deck, tmp_path):
    out = tmp_path / "out"
    result = build(deck, out, user_config=None)
    assert result.slides == 6
    assert (out / "icon.svg").read_text().startswith("<svg")  # the tab's icon: an ixia flower
    assert '<link rel="icon" href="icon.svg"' in (out / "index.html").read_text()
    data = slides_of(out)
    assert data["title"] == "Test"
    assert data["scale"] == {"min": 3.0, "max": 4.0}
    kinds = [s["kind"] for s in data["slides"]]
    assert kinds == ["text", "text", "text", "diagram", "page", "image"]
    assert "Note text." in data["slides"][1]["html"]
    pictures = data["slides"][2]["html"]
    assert 'src="assets/images/a.png"' in pictures and 'src="assets/images/b.png"' in pictures
    assert (out / "assets/images/a.png").is_file() and (out / "assets/images/b.png").is_file()
    assert data["slides"][4]["src"] == "assets/pages/ani/anim.html"
    assert (out / "assets/pages/ani/style.css").is_file()
    assert any("../up.png" in w for w in result.warnings)
    assert (data["slides"][5]["width"], data["slides"][5]["height"]) == (40, 30)
    index = (out / "index.html").read_text()
    assert "vendor/mermaid.min.js" in index and (out / "vendor/mermaid.min.js").is_file()
    assert '--font-code: "JetBrains Mono",' in index
    assert "<title>Test</title>" in index


def test_no_mermaid_no_vendor(tmp_path):
    write(tmp_path / "t.md", "## A\n\nText.\n")
    deck = write(tmp_path / "d.json", json.dumps({"resources": {"t": "t.md"}, "slides": ["t.A"]}))
    build(deck, tmp_path / "out")
    assert not (tmp_path / "out/vendor").exists()
    assert "mermaid" not in (tmp_path / "out/index.html").read_text()


def test_inter_is_the_default_for_text_and_headings(tmp_path):
    write(tmp_path / "t.md", "## A\n\nText.\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\n")
    build(deck, tmp_path / "out")
    index = (tmp_path / "out/index.html").read_text()
    font = tmp_path / "out/assets/fonts/InterVariable.woff2"
    assert font.is_file() and font.read_bytes()[:4] == b"wOF2"
    assert list((tmp_path / "out/assets/fonts").iterdir()) == [font]  # copied once for both roles
    assert '--font-text: "ixia-text",' in index and '--font-headings: "ixia-headings",' in index
    assert 'format("woff2"); font-weight: 100 900; }' in index  # a variable font: every weight is real
    assert '--font-code: ui-monospace,' in index


def test_a_deck_can_bring_its_own_css(tmp_path):
    write(tmp_path / "t.md", "## A\n\nText.\n")
    css = write(tmp_path / "look.css", ".content h2 { color: red; }\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\ncss: look.css\n")
    result = build(deck, tmp_path / "out")
    index = (tmp_path / "out/index.html").read_text()
    assert (tmp_path / "out/deck.css").read_text() == css.read_text()
    assert index.index("player.css") < index.index("--font-text") < index.index('href="deck.css"')  # it has the last word
    assert css.resolve() in result.inputs  # `ixia serve` rebuilds when it changes

    plain = write(tmp_path / "e.yaml", "resources: {t: t.md}\nslides: [t.A]\n")
    build(plain, tmp_path / "out2")
    assert "deck.css" not in (tmp_path / "out2/index.html").read_text() and not (tmp_path / "out2/deck.css").exists()


def test_excalifont_by_name(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\nfonts: {text: excalifont, headings: Excalifont}\n")
    build(deck, tmp_path / "out")
    assert [f.name for f in (tmp_path / "out/assets/fonts").iterdir()] == ["Excalifont-Regular.woff2"]
    assert "font-weight: 100 900" not in (tmp_path / "out/index.html").read_text()


def test_an_empty_font_gives_the_system_font(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\nfonts: {text: null, headings: Lato}\n")
    build(deck, tmp_path / "out")
    index = (tmp_path / "out/index.html").read_text()
    assert "@font-face" not in index and not (tmp_path / "out/assets/fonts").exists()
    assert "--font-text: system-ui," in index and '--font-headings: "Lato",' in index


def test_live_pages_and_zoom(tmp_path):
    write(tmp_path / "anim.html", "<html><body>hi</body></html>")
    deck = write(
        tmp_path / "d.yaml",
        "resources:\n"
        "  live: http://127.0.0.1:8090/?study=talks/fifo&embed=1\n"
        "  big: {url: 'https://example.org/x', zoom: 1.5}\n"
        "  anim: {file: anim.html, zoom: 2}\n"
        "slides: [live, big, anim]\n",
    )
    out = tmp_path / "out"
    build(deck, out)
    live, big, anim = slides_of(out)["slides"]
    assert live == {"ref": "live", "kind": "page", "src": "http://127.0.0.1:8090/?study=talks/fifo&embed=1", "live": True}
    assert big == {"ref": "big", "kind": "page", "src": "https://example.org/x", "live": True, "zoom": 1.5}
    assert anim["src"] == "assets/pages/anim/anim.html" and anim["zoom"] == 2.0 and "live" not in anim
    assert sorted(p.name for p in (out / "assets/pages").iterdir()) == ["anim"]  # nothing copied for addresses


def test_terminal_slides(tmp_path):
    deck = write(
        tmp_path / "d.yaml",
        "resources:\n  shell: {terminal: review}\n  big: {terminal: t7, zoom: 1.3}\nslides: [shell, big, shell]\n",
    )
    out = tmp_path / "out"
    result = build(deck, out)
    shell, big, again = slides_of(out)["slides"]
    assert shell == {"ref": "shell", "kind": "terminal", "terminal": "review"} == {**again}
    assert big == {"ref": "big", "kind": "terminal", "terminal": "t7", "zoom": 1.3}
    for name in ("xterm.js", "xterm.css", "addon-fit.js", "xterm.LICENSE"):
        assert (out / "vendor" / name).is_file()
    index = (out / "index.html").read_text()
    assert '<script src="vendor/xterm.js"></script>' in index and "vendor/xterm.css" in index
    assert any("ixia serve" in w for w in result.warnings)
    assert not any("ixia serve" in w for w in build(deck, out, served=True).warnings)


def test_terminal_font_follows_code_then_nerd_fonts(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t]\nfonts: {code: JetBrains Mono}\n")
    build(deck, tmp_path / "out")
    index = (tmp_path / "out/index.html").read_text()
    terminal = re.search(r"--font-terminal: (.*);", index).group(1)
    assert terminal.startswith('"JetBrains Mono", ui-monospace,')
    assert '"Symbols Nerd Font Mono"' in terminal and terminal.endswith(", monospace")
    deck = write(tmp_path / "e.yaml", "resources: {t: t.md}\nslides: [t]\nfonts: {terminal: MesloLGLDZ Nerd Font Mono}\n")
    build(deck, tmp_path / "out2")
    terminal = re.search(r"--font-terminal: (.*);", (tmp_path / "out2/index.html").read_text()).group(1)
    assert terminal.startswith('"MesloLGLDZ Nerd Font Mono", ui-monospace,')


def test_no_terminal_no_xterm(deck, tmp_path):
    build(deck, tmp_path / "out")
    assert not (tmp_path / "out/vendor/xterm.js").exists()
    assert "xterm" not in (tmp_path / "out/index.html").read_text()


def test_rebuild_replaces_an_earlier_build_but_not_other_folders(deck, tmp_path):
    out = tmp_path / "out"
    build(deck, out)
    (out / "stale.txt").write_text("x")
    build(deck, out)
    assert not (out / "stale.txt").exists()

    other = tmp_path / "mine"
    write(other / "keep.txt", "important")
    with pytest.raises(BuildError, match="left alone"):
        build(deck, other)
    assert (other / "keep.txt").read_text() == "important"


def test_user_config_and_deck_override(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    write(tmp_path / "cfg/fonts/Serif.woff2", "font")
    config = write(tmp_path / "cfg/config.yaml", "fonts:\n  headings: fonts/Serif.woff2\n  text: Inter\nscale:\n  max: 6%\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\nfonts: {text: Lato}\nscale: {min: 2}\n")
    loaded = load_deck(deck, config)
    assert loaded.settings.fonts["text"].name == "Lato"
    assert loaded.settings.fonts["headings"].file == tmp_path / "cfg/fonts/Serif.woff2"
    assert (loaded.settings.scale_min, loaded.settings.scale_max) == (2.0, 6.0)
    build(deck, tmp_path / "out", config)
    index = (tmp_path / "out/index.html").read_text()
    assert re.search(r'@font-face \{ font-family: "ixia-headings"; src: url\("assets/fonts/Serif.woff2"\) format\("woff2"\)', index)


@pytest.mark.parametrize(
    "yaml_text, message",
    [
        ("resources: {t: t.md}\nslides: [x.A]\n", "no resource `x`"),
        ("resources: {t: t.md}\nslides: [t.Nope]\n", "heading not found"),
        ("resources: {t: missing.md}\nslides: [t]\n", "not found"),
        ("resources: {t: t.txt}\nslides: [t]\n", "unknown kind of file"),
        ("resources: {t: t.md}\nslides: [t]\nscale: {min: 9%}\n", "larger than scale.max"),
        ("resources: {t: t.md}\nslides: [t]\ntheme: dark\n", "unknown keys: theme"),
        ("resources: {t: t.md}\nslides: [t]\ncss: nope.css\n", "css file not found"),
        ("resources: {t: t.md}\nslides: [t]\ncss: t.md\n", "must be a .css file"),
        ("resources: {t: t.md}\nslides: [t]\nfonts: {body: Inter}\n", "unknown font role"),
        ("resources: {t: t.md}\nslides: [t]\ntransition: wipe\n", "unknown transition `wipe`"),
        ("resources: {t: t.md}\nslides: [t]\ntransition: {kind: wipe}\n", "unknown transition `wipe`"),
        ("resources: {t: t.md}\nslides: [t]\ntransition: {speed: 0}\n", "speed must be a number from 0.1 to 10"),
        ("resources: {t: t.md}\nslides: [t]\ntransition: {speed: fast}\n", "speed must be a number"),
        ("resources: {t: t.md}\nslides: [t]\ntransition: {kind: fade, time: 2}\n", "unknown: time"),
        ('resources: {t: t.md, i: i.png}\nslides: [i.## A]\n', "not a Markdown file"),
        ("resources: {v: 'http://localhost:1/'}\nslides: [v.## A]\n", "is a live page, so it has no headings"),
        ("resources: {v: {url: 'http://x/', zoom: 9}}\nslides: [v]\n", "zoom must be a number from 0.25 to 4"),
        ("resources: {v: {url: 'http://x/', zoom: yes}}\nslides: [v]\n", "zoom must be a number"),
        ("resources: {v: {zoom: 2}}\nslides: [v]\n", "one of `file:`, `url:` or `terminal:`"),
        ("resources: {v: {url: 'http://x/', size: 2}}\nslides: [v]\n", "unknown keys: size"),
        ("resources: {i: {file: i.png, zoom: 2}}\nslides: [i]\n", "zoom is only for pages"),
        ("resources: {s: {terminal: review, url: 'http://x/'}}\nslides: [s]\n", "one of `file:`, `url:` or `terminal:`"),
        ("resources: {s: {terminal: ''}}\nslides: [s]\n", "must name a terminal"),
        ("resources: {s: {terminal: review}}\nslides: [s.## A]\n", "is a terminal, so it has no headings"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a b\\nc"}}\nslides: [t]\n', "same number of cells"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a b\\nb a"}}\nslides: [t]\n', "region `a` must be a rectangle"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a 1b"}}\nslides: [t]\n', "can.t name a region"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: ". ."}}\nslides: [t]\n', "has no regions"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a b", columns: 1fr}}\nslides: [t]\n', "needs 2 sizes"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a b", columns: 1fr 2px}}\nslides: [t]\n', "size `2px` must be like"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a b", center: [c]}}\nslides: [t]\n', "`center:` names `c`"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {areas: "a b", gap: 2}}\nslides: [t]\n', "unknown keys: gap"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: {rows: auto}}\nslides: [t]\n', "`areas:` must draw the regions"),
        ('resources: {t: t.md, i: i.png}\nslides: [{layout: nope, a: t}]\n', "no layout `nope`"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: "a b"}\nslides: [{layout: x, c: t}]\n', "`c` isn't a region of the layout"),
        ('resources: {t: t.md, i: i.png}\nlayouts: {x: "a b"}\nslides: [{layout: x, a: 3}]\n', "region `a` must be a reference"),
        ('resources: {t: t.md, i: i.png}\nslides: [{layout: "a b", a: t.Nope}]\n', "region `a` `t.Nope`.*heading not found"),
        ('resources: {t: t.md, i: i.png}\nslides: [{layout: "a b", a: x}]\n', "region `a` `x`.*no resource `x`"),
    ],
)
def test_errors(tmp_path, yaml_text, message):
    write(tmp_path / "t.md", "## A\n\n![[nowhere.png]]\n")
    write(tmp_path / "t.txt", "")
    write(tmp_path / "i.png", "")
    deck = write(tmp_path / "d.yaml", yaml_text)
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")


def test_layouts(tmp_path):
    write(tmp_path / "t.md", "## Title\n\n## Left\n\nleft text\n\n## Right: more\n\nright text\n")
    write(tmp_path / "flow.mermaid", "flowchart LR\n  A --> B\n")
    deck = write(
        tmp_path / "d.yaml",
        """
resources: {t: t.md, flow: flow.mermaid, shell: {terminal: demo}}
layouts:
  title-sides:
    areas: |
      title title
      left  right
    rows: auto 1fr
    center: [title]
slides:
  - t.## Title
  - layout: title-sides
    title: t.## Title
    left: t.## Left
    right: "t.## Right: more"
  - layout: {areas: ". head .\\nflow flow shell", columns: 1fr auto 1fr}
    flow: flow
    shell: shell
""",
    )
    build(deck, tmp_path / "out")
    data = slides_of(tmp_path / "out")
    plain, named, inline = data["slides"]
    assert plain["kind"] == "text"
    assert named["kind"] == "layout" and named["ref"] == "title-sides"
    assert named["areas"] == ["title title", "left right"]
    assert named["rows"] == "auto 1fr" and "columns" not in named
    regions = {r["name"]: r for r in named["regions"]}
    assert regions["title"]["center"] is True and "center" not in regions["left"]
    assert regions["left"]["kind"] == "text" and "left text" in regions["left"]["html"]
    assert "right text" in regions["right"]["html"]
    assert inline["ref"] == "layout" and inline["areas"] == [". head .", "flow flow shell"]
    assert inline["columns"] == "1fr auto 1fr"
    assert [(r["name"], r["kind"]) for r in inline["regions"]] == [("flow", "diagram"), ("shell", "terminal")]
    # a region left out (`head`) stays empty; Mermaid and xterm.js come along for regions too
    assert (tmp_path / "out/vendor/mermaid.min.js").is_file()
    assert (tmp_path / "out/vendor/xterm.js").is_file()


def test_section_ids(tmp_path):
    write(
        tmp_path / "t.md",
        "## Why queues, reworded <!-- @why -->\n\nbecause\n\n### Detail\n\nmore\n\n"
        "## Pros\n<!-- @pros -->\n\n- cheap\n\n## Cons\n\n- slow\n",
    )
    deck = write(
        tmp_path / "d.yaml",
        "resources: {t: t.md}\nslides:\n  - t.@why\n  - t.## Why queues, reworded\n"
        "  - layout: {areas: a b}\n    a: t.@pros\n    b: t.## Cons\n",
    )
    build(deck, tmp_path / "out")
    by_id, by_heading, layout = slides_of(tmp_path / "out")["slides"]
    assert by_id["ref"] == "t.@why" and by_id["kind"] == "text"
    assert "because" in by_id["html"] and "more" in by_id["html"] and "Pros" not in by_id["html"]  # the whole section
    assert by_heading["html"] == by_id["html"]  # the heading still matches by its words, the comment aside
    assert "cheap" in layout["regions"][0]["html"] and "slow" not in layout["regions"][0]["html"]


def test_text_blocks_by_id(tmp_path):
    write(
        tmp_path / "t.md",
        "## Problems <!-- @problems -->\n\nintro\n\n<!-- @conclusion -->\n**Review** is the bottleneck.\n\n"
        "<!-- @aside -->\nAn aside.\n\n<!-- pause -->\n\nLater.\n\n## Next\n<!-- @next -->\nnext text\n\n"
        "<!-- @end -->\nThe end, without a heading.\n",
    )
    deck = write(
        tmp_path / "d.yaml",
        "resources: {t: t.md}\nslides:\n  - t.@conclusion\n  - t.@aside\n  - t.@end\n  - t.@problems\n  - t.@next\n"
        "  - layout: {areas: a b}\n    a: t.@problems\n    b: {section: t.@conclusion, style: 'background: #eee'}\n",
    )
    build(deck, tmp_path / "out")
    conclusion, aside, end, problems, nxt, layout = slides_of(tmp_path / "out")["slides"]
    assert conclusion["html"].strip() == "<p><strong>Review</strong> is the bottleneck.</p>"  # no heading, up to the next id
    assert "An aside." in aside["html"] and "Later." in aside["html"] and aside["steps"] == 1  # markers work in a block
    assert "Next" not in aside["html"]  # a block ends at a heading
    assert end["html"].strip() == "<p>The end, without a heading.</p>"  # up to the end of the file
    assert "intro" in problems["html"] and "bottleneck" in problems["html"]  # a heading's section holds its blocks
    assert "next text" in nxt["html"] and "The end" in nxt["html"]  # an id below a heading is still the heading's
    assert "bottleneck" in layout["regions"][1]["html"] and "Problems" not in layout["regions"][1]["html"]


@pytest.mark.parametrize(
    "markdown, ref, message",
    [
        ("## A <!-- @a -->\n", "t.@b", "no section with the id @b. Ids in the file: @a"),
        ("## A\n", "t.@a", "no section with the id @a. Ids in the file: none"),
        ("## A <!-- @a -->\n## B <!-- @a -->\n", "t.@a", "the id @a is on two headings"),
        ("## A <!-- @a -->\n", "i.@a", "`i` is not a Markdown file"),
        ("## A <!-- @a -->\n", "t#a", "ids are written `t.@a`"),  # the old form
        ("## A <!-- #a -->\n", "t.@a", "no section with the id @a. Ids in the file: none"),
        ("## A <!-- @a -->\n\n<!-- @a -->\ntext\n", "t.@a", "the id @a is used twice"),
        ("<!-- @x -->\n<!-- @y -->\ntext\n", "t.@x", "the block @x holds no text"),
        ("<!-- @x -->\n\n## Next\n", "t.@x", "the block @x holds no text"),
        ("```\n<!-- @x -->\n```\n", "t.@x", "no section with the id @x"),  # in code: no id
        ("## A\n\n<!-- x-->\ntext\n", "t.@x", "has `<!-- x -->`, without the @: write `<!-- @x -->`"),
    ],
)
def test_section_id_errors(tmp_path, markdown, ref, message):
    write(tmp_path / "t.md", markdown)
    write(tmp_path / "i.png", "")
    deck = write(tmp_path / "d.yaml", f"resources: {{t: t.md, i: i.png}}\nslides: ['{ref}']\n")
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")


def test_inline_text(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    write(tmp_path / "img/x.png", "png")
    deck = write(
        tmp_path / "d.yaml",
        """
resources: {t: t.md}
slides:
  - text: |
      # Welcome
      ![x](img/x.png)
  - layout: {areas: "title title\\nleft right"}
    title:
      text: |
        ## One study, many views
        some more text goes here
      zoom: 1.2
    left: {text: "Just *this*"}
    right: t.## A
""",
    )
    build(deck, tmp_path / "out")
    whole, layout = slides_of(tmp_path / "out")["slides"]
    assert whole["kind"] == "text" and "<h1>Welcome</h1>" in whole["html"]
    assert 'src="assets/images/x.png"' in whole["html"]  # images relative to the deck file
    title, left, right = layout["regions"]
    assert title["kind"] == "text" and title["zoom"] == 1.2 and "some more text goes here" in title["html"]
    assert "<em>this</em>" in left["html"] and "zoom" not in left
    assert right["ref"] == "t.## A"


@pytest.mark.parametrize(
    "slides, message",
    [
        ("[{text: '# A', size: 2}]", "unknown keys: size"),
        ("[{text: ''}]", "`text:` must hold Markdown"),
        ("[{layout: 'a b', a: {text: '# A', zoom: 9}}]", "zoom must be a number from 0.25 to 4"),
    ],
)
def test_inline_text_errors(tmp_path, slides, message):
    write(tmp_path / "t.md", "## A\n")
    deck = write(tmp_path / "d.yaml", f"resources: {{t: t.md}}\nslides: {slides}\n")
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")


def test_zoomed_sections(tmp_path):
    write(tmp_path / "t.md", "## Pros <!-- @pros -->\n\n- cheap\n\n## Cons\n\n- slow\n")
    deck = write(
        tmp_path / "d.yaml",
        "resources: {t: t.md}\nslides:\n  - section: t.@pros\n"
        "  - layout: {areas: a b c}\n    a: {section: t.@pros, zoom: 1.5}\n    b: {section: t.## Cons, zoom: 0.8}\n"
        "    c: {section: t}\n",
    )
    build(deck, tmp_path / "out")
    plain, layout = slides_of(tmp_path / "out")["slides"]
    assert plain["ref"] == "t.@pros" and "cheap" in plain["html"]
    a, b, c = layout["regions"]
    assert a["zoom"] == 1.5 and "cheap" in a["html"] and "slow" not in a["html"]
    assert b["zoom"] == 0.8 and "slow" in b["html"]
    assert "zoom" not in c and "cheap" in c["html"] and "slow" in c["html"]  # a whole file


@pytest.mark.parametrize(
    "slides, message",
    [
        ("[{layout: 'a b', a: {section: i, zoom: 2}}]", "`i` is an image"),
        ("[{layout: 'a b', a: {section: t.@pros, size: 2}}]", "unknown keys: size"),
        ("[{layout: 'a b', a: {section: t.@nope, zoom: 2}}]", "region `a` `t.@nope`.*no section with the id @nope"),
        ("[{layout: 'a b', a: {section: '', zoom: 2}}]", "`section:` must be a reference"),
    ],
)
def test_zoomed_section_errors(tmp_path, slides, message):
    write(tmp_path / "t.md", "## Pros <!-- @pros -->\n")
    write(tmp_path / "i.png", "")
    deck = write(tmp_path / "d.yaml", f"resources: {{t: t.md, i: i.png}}\nslides: {slides}\n")
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")


def test_region_styles(tmp_path):
    write(tmp_path / "t.md", "## Pros <!-- @pros -->\n\n- cheap\n\n## Cons <!-- @cons -->\n\n- slow\n")
    write(tmp_path / "i.png", "png")
    deck = write(
        tmp_path / "d.yaml",
        """
resources: {t: t.md, i: i.png, shell: {terminal: demo}}
styles:
  card: "background: #eef3ff;  border-radius: 16px; padding: 1em;"
layouts:
  cards:
    areas: a b c
    style: {a: card, b: "background: #fee"}
slides:
  - layout: cards
    a: t.@pros
    b: t.@cons
    c: i
  - layout: cards
    a: {section: t.@pros, style: "background: #efe"}
    b: {text: "## Note", style: card}
    c: {section: shell, style: card}
""",
    )
    build(deck, tmp_path / "out")
    first, second = slides_of(tmp_path / "out")["slides"]
    a, b, c = first["regions"]
    assert a["style"] == "background: #eef3ff; border-radius: 16px; padding: 1em"  # tidied
    assert b["style"] == "background: #fee"  # CSS written in place
    assert "style" not in c
    a, b, c = second["regions"]
    assert a["style"] == "background: #efe"  # the slide's own replaces the layout's
    assert b["style"].startswith("background: #eef3ff") and b["kind"] == "text"
    assert c["kind"] == "terminal" and c["style"].startswith("background: #eef3ff")  # section: takes any reference


def test_empty_styled_regions(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    deck = write(
        tmp_path / "d.yaml",
        """
resources: {t: t.md}
styles: {card: "background: #eef3ff", warm: "background: #fff1e6"}
layouts:
  three: {areas: a b c d, style: {c: card, d: card}}
slides:
  - layout: three
    a: t.## A
  - layout: three
    a: t.## A
    b: {style: warm}
    c: {style: "background: #000"}
""",
    )
    build(deck, tmp_path / "out")
    first, second = slides_of(tmp_path / "out")["slides"]
    # left out: drawn empty only where the layout styles the region (b has no style: not drawn)
    assert [(r["name"], r["kind"], r.get("style")) for r in first["regions"]] == [
        ("a", "text", None), ("c", "empty", "background: #eef3ff"), ("d", "empty", "background: #eef3ff"),
    ]
    assert [(r["name"], r["kind"], r.get("style")) for r in second["regions"]] == [
        ("a", "text", None), ("b", "empty", "background: #fff1e6"), ("c", "empty", "background: #000"),
        ("d", "empty", "background: #eef3ff"),
    ]


@pytest.mark.parametrize(
    "deck_text, message",
    [
        ("styles: [a]\nslides: [t]", "`styles:` must give each style a name"),
        ("styles: {card: 'a {color: red}'}\nslides: [t]", "CSS declarations only"),
        ("styles: {card: ''}\nslides: [t]", "style `card`: must be CSS"),
        ("layouts: {x: {areas: a b, style: {c: 'color: red'}}}\nslides: [t]", "`style:` names `c`, which isn't a region"),
        ("layouts: {x: {areas: a b, style: {a: cardd}}}\nslides: [t]", "no style `cardd`"),
        ("slides: [{layout: 'a b', a: {section: t, style: nope}}]", "no style `nope`"),
        ("slides: [{text: '# A', style: 'color: red'}]", "`style` is for a layout region"),
        ("slides: [{layout: 'a b', a: {style: nope}}]", "region `a`: `style`: no style `nope`"),
        ("slides: [{layout: 'a b', a: {}}]", "for an empty region, `{style: ...}`"),
        ("slides: [{section: t, style: 'color: red'}]", "`style` is for a layout region"),
        ("slides: [{layout: 'a b', a: {section: i, zoom: 2}}]", "`i` is an image"),
    ],
)
def test_region_style_errors(tmp_path, deck_text, message):
    write(tmp_path / "t.md", "## A\n")
    write(tmp_path / "i.png", "")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md, i: i.png}\n" + deck_text + "\n")
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")


def test_a_heading_with_a_colon_still_reads_as_a_slide(tmp_path):
    write(tmp_path / "t.md", "## Lifecycle: the end\n\nx\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides:\n  - t.## Lifecycle: the end\n")
    build(deck, tmp_path / "out")
    assert slides_of(tmp_path / "out")["slides"][0]["ref"] == "t.## Lifecycle: the end"


def test_missing_image_stops_the_build(tmp_path):
    write(tmp_path / "t.md", "## A\n\n![[nowhere.png]]\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\n")
    with pytest.raises(BuildError, match=r"image not found: !\[\[nowhere.png\]\]"):
        build(deck, tmp_path / "out")


def test_obsidian_image_found_in_vault(tmp_path):
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    write(vault / "attachments/pic.png", "png")
    write(vault / "notes/t.md", "## A\n\n![[pic.png]]\n")
    deck = write(tmp_path / "decks/d.yaml", "resources: {t: ../vault/notes/t.md}\nslides: [t.A]\n")
    build(deck, tmp_path / "out")
    assert (tmp_path / "out/assets/images/pic.png").is_file()


def test_cli(deck, tmp_path, capsys):
    assert main(["build", str(deck), "-o", str(tmp_path / "o")]) == 0
    assert "6 slides" in capsys.readouterr().out
    assert main(["build", str(tmp_path / "nope.yaml")]) == 1
    assert "deck file not found" in capsys.readouterr().err


def test_pages_get_the_key_bridge(deck, tmp_path):
    out = tmp_path / "out"
    build(deck, out)
    page = (out / "assets/pages/ani/anim.html").read_text()
    assert page.startswith('<link href="style.css">')
    assert 'ixia: "key"' in page and "Escape" in page


@pytest.mark.parametrize("language", ["js", "javascript", "ts", "typescript", "python", "py", "kotlin", "kt"])
def test_code_is_highlighted(language):
    html = render(make_parser(), f"```{language}\nval x = 1 // if\n```\n", lambda src, wiki: (src, None)).html
    assert html.startswith(f'<pre class="highlight"><code class="language-{language}">')
    assert "<span class=" in html


def test_unknown_or_no_language_stays_plain():
    md = make_parser()
    for fence in ("```nosuchlanguage\n", "```\n"):
        html = render(md, fence + "a < b\n```\n", lambda src, wiki: (src, None)).html
        assert "<span" not in html and "a &lt; b" in html


def test_code_colours_are_scoped_to_slides():
    from ixia.markdown import code_css

    css = code_css()
    assert css and all(line.startswith(".content pre.highlight .") for line in css.splitlines())


def test_transition_default_user_config_and_deck(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\n")
    build(deck, tmp_path / "out")
    assert slides_of(tmp_path / "out")["transition"] == "fade"
    config = write(tmp_path / "config.yaml", "transition: canvas\n")
    build(deck, tmp_path / "out", config)
    assert slides_of(tmp_path / "out")["transition"] == "canvas"
    write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\ntransition: None\n")
    build(deck, tmp_path / "out", config)
    assert slides_of(tmp_path / "out")["transition"] == "none"
    assert "transitionSpeed" not in slides_of(tmp_path / "out")


def test_transition_speed(tmp_path):
    write(tmp_path / "t.md", "## A\n")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\ntransition: {kind: canvas, speed: 0.5}\n")
    build(deck, tmp_path / "out")
    data = slides_of(tmp_path / "out")
    assert (data["transition"], data["transitionSpeed"]) == ("canvas", 0.5)
    # a speed in the user config stays when the deck names only the kind
    config = write(tmp_path / "config.yaml", "transition: {speed: 2}\n")
    write(tmp_path / "d.yaml", "resources: {t: t.md}\nslides: [t.A]\ntransition: fade\n")
    build(deck, tmp_path / "out", config)
    data = slides_of(tmp_path / "out")
    assert (data["transition"], data["transitionSpeed"]) == ("fade", 2)


def _steps_of(html: str) -> list[tuple[str, int]]:
    """(tag, step) for each part that appears later."""
    return [(tag, int(n)) for tag, n in re.findall(r'<(\w+) data-ixia-step="(\d+)"', html)]


def test_steps_from_markers():
    md = make_parser()
    text = (
        "## A\n\nAt once.\n\n<!-- pause -->\n\nSecond.\n\n<!--reveal-->\n- one\n  - nested\n- two\n\nWith two.\n\n"
        "<!-- pause -->\n\n```python\nx = 1\n```\n\n<!-- pause -->\n\n    indented\n\n<!-- pause -->\n\n"
        "```mermaid\nflowchart LR\n a-->b\n```\n\n<!-- pause -->\n\n<div>raw</div>\n"
    )
    rendered = render(md, text, lambda src, wiki: (src, None))
    assert _steps_of(rendered.html) == [
        ("p", 1), ("li", 2), ("li", 3), ("p", 3), ("pre", 4), ("pre", 5), ("pre", 6), ("div", 7),
    ]
    assert rendered.steps == 7
    assert "<li>nested</li>" in rendered.html  # a nested item comes with its parent
    assert render(md, text, lambda src, wiki: (src, None), "none").steps == 0


def test_steps_pause_before_a_revealed_list_adds_no_empty_step():
    rendered = render(make_parser(), "## A\n\n<!-- pause -->\n\n<!-- reveal -->\n- one\n- two\n", lambda s, w: (s, None))
    assert _steps_of(rendered.html) == [("li", 1), ("li", 2)] and rendered.steps == 2


def test_steps_reveal_items_and_no_markers():
    md = make_parser()
    plain = render(md, "## A\n\n- one\n- two\n\n1. three\n", lambda s, w: (s, None))
    assert plain.steps == 0 and "data-ixia-step" not in plain.html
    items = render(md, "## A\n\n- one\n- two\n\n1. three\n", lambda s, w: (s, None), "items")
    assert _steps_of(items.html) == [("li", 1), ("li", 2), ("li", 3)]
    # a <!-- reveal --> before a paragraph does nothing; a code span holding a marker is no marker
    other = render(md, "## A\n\n<!-- reveal -->\n\nText `<!-- pause -->`.\n", lambda s, w: (s, None))
    assert other.steps == 0


def test_steps_in_a_deck(tmp_path):
    write(tmp_path / "t.md", "## A <!-- @a -->\n\n- one\n- two\n\n## B <!-- @b -->\n\nx\n\n<!-- pause -->\n\ny\n")
    write(tmp_path / "i.png", "png")
    deck = write(
        tmp_path / "d.yaml",
        """
resources: {t: t.md, i: i.png}
slides:
  - t.@a
  - {section: t.@a, reveal: items}
  - {text: "- x\\n- y", reveal: items}
  - {section: t.@b, reveal: none}
  - layout: {areas: title}
    title: t.@b
  - layout: {areas: "t t\\na b\\nc d", style: {d: "background: #eee"}}
    t: t.@b
    a: {section: t.@a, reveal: items}
    b: t.@b
    c: i
    steps: [b, [a, c], d]
""",
    )
    build(deck, tmp_path / "out")
    data = slides_of(tmp_path / "out")
    plain, items, inline, none, one_region, quad = data["slides"]
    assert "steps" not in plain and "data-ixia-step" not in plain["html"]
    assert items["steps"] == 2 and inline["steps"] == 2
    assert "steps" not in none and "data-ixia-step" not in none["html"]
    assert one_region["steps"] == 1  # the region's own pause, numbered for the slide
    regions = {r["name"]: r for r in quad["regions"]}
    # t is not in steps: shown at once, its own step first (1); then b appears (2) with its own step (3);
    # then a and c together (4), a's items following (5, 6); then the empty card d (7)
    assert _steps_of(regions["t"]["html"]) == [("p", 1)] and "step" not in regions["t"]
    assert regions["b"]["step"] == 2 and _steps_of(regions["b"]["html"]) == [("p", 3)]
    assert regions["a"]["step"] == regions["c"]["step"] == 4
    assert _steps_of(regions["a"]["html"]) == [("li", 5), ("li", 6)]
    assert regions["d"]["step"] == 7 and quad["steps"] == 7
    assert all("steps" not in r for r in quad["regions"])  # the regions' own counts are folded in


def test_steps_without_steps_key_follow_areas_order(tmp_path):
    write(tmp_path / "t.md", "## A\n\n- one\n- two\n")
    deck = write(
        tmp_path / "d.yaml",
        "resources: {t: t.md}\nslides:\n  - layout: 'a b'\n    b: {section: t, reveal: items}\n"
        "    a: {section: t, reveal: items}\n",
    )
    build(deck, tmp_path / "out")
    regions = {r["name"]: r for r in slides_of(tmp_path / "out")["slides"][0]["regions"]}
    assert _steps_of(regions["a"]["html"]) == [("li", 1), ("li", 2)]
    assert _steps_of(regions["b"]["html"]) == [("li", 3), ("li", 4)]


@pytest.mark.parametrize(
    "slide, message",
    [
        ("{section: t, reveal: all}", "`reveal` is `items`"),
        ("{layout: 'a b', a: {section: i, reveal: items}}", "`reveal` is for Markdown; `i` is an image"),
        ("{layout: 'a b', a: t, steps: [c]}", "`steps:` names `c`, which isn't a region"),
        ("{layout: 'a b', a: t, b: t, steps: [a, [b, a]]}", "`steps:` names `a` twice"),
        ("{layout: 'a b', a: t, steps: [b]}", "`steps:` names `b`, which shows nothing"),
        ("{layout: 'a b', a: t, steps: a}", "`steps:` must list regions"),
        ("{layout: 'a b', a: t, steps: [[]]}", "`steps:` holds region names"),
        ("{layout: 'a steps', a: t}", "`steps` can't name a region"),
    ],
)
def test_step_errors(tmp_path, slide, message):
    write(tmp_path / "t.md", "## A\n")
    write(tmp_path / "i.png", "")
    deck = write(tmp_path / "d.yaml", f"resources: {{t: t.md, i: i.png}}\nslides: [{slide}]\n")
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")


def test_zoom_on_a_whole_text_slide(tmp_path):
    write(tmp_path / "t.md", "## Pros <!-- @pros -->\n\n- cheap\n")
    write(tmp_path / "i.png", "png")
    deck = write(
        tmp_path / "d.yaml",
        "resources: {t: t.md, i: i.png}\nslides:\n  - {section: t.@pros, zoom: 1.5}\n  - {text: '# Hi', zoom: 0.8}\n"
        "  - {section: t.@pros}\n",
    )
    build(deck, tmp_path / "out")
    section, text, plain = slides_of(tmp_path / "out")["slides"]
    assert (section["kind"], section["zoom"], section["ref"]) == ("text", 1.5, "t.@pros")
    assert text["zoom"] == 0.8 and "zoom" not in plain
    write(tmp_path / "d.yaml", "resources: {t: t.md, i: i.png}\nslides: [{section: i, zoom: 2}]\n")
    with pytest.raises(BuildError, match="`section:` with a zoom is for Markdown"):
        build(deck, tmp_path / "out")


def test_fit_global_and_per_slide_and_region(tmp_path):
    write(tmp_path / "t.md", "## A <!-- @a -->\n\ntext\n")
    write(tmp_path / "i.png", "png")
    deck = write(
        tmp_path / "d.yaml",
        """
resources: {t: t.md, i: i.png}
slides:
  - t.A
  - {section: t.@a, fit: manual, zoom: 1.2}
  - {text: "# Hi", fit: auto}
  - layout: 'a b c'
    fit: manual
    zoom: 1.1
    a: t.@a
    b: {section: t.@a, fit: auto, zoom: 0.9}
    c: i
""",
    )
    build(deck, tmp_path / "out")
    data = slides_of(tmp_path / "out")
    assert "fit" not in data  # auto, the default: built as before
    plain, manual, auto, layout = data["slides"]
    assert "fit" not in plain and (manual["fit"], manual["zoom"]) == ("manual", 1.2) and auto["fit"] == "auto"
    assert (layout["fit"], layout["zoom"]) == ("manual", 1.1)
    a, b, c = layout["regions"]
    assert "fit" not in a and (b["fit"], b["zoom"]) == ("auto", 0.9) and "fit" not in c
    assert "zoom" not in data  # the presentation's zoom, 1 by default
    config = write(tmp_path / "config.yaml", "fit: manual\nzoom: 1.3\n")
    build(deck, tmp_path / "out", config)
    data = slides_of(tmp_path / "out")
    assert (data["fit"], data["zoom"]) == ("manual", 1.3)  # the global defaults, from the user config


@pytest.mark.parametrize(
    "deck_text, message",
    [
        ("fit: snug\nslides: [t.A]", "`fit` is auto"),
        ("slides: [{section: t.A, fit: snug}]", "`fit` is auto"),
        ("slides: [{layout: 'a b', a: t.A, fit: tight}]", "`fit` is auto"),
        ("slides: [{layout: 'a b', a: {section: i, fit: manual}}]", "`fit` is for Markdown; `i` is an image"),
        ("scale: {size: 4%}\nslides: [t.A]", "unknown scale setting `size` \\(use min, max\\)"),
        ("slides: [{layout: 'a b', a: t.A, zoom: 9}]", "zoom must be a number"),
        ("slides: [{layout: 'a zoom', a: t.A}]", "`zoom` can't name a region"),
        ("slides: [{layout: 'a fit', a: t.A}]", "`fit` can't name a region"),
        ("zoom: 5\nslides: [t.A]", "zoom must be a number from 0.25 to 4"),
    ],
)
def test_fit_errors(tmp_path, deck_text, message):
    write(tmp_path / "t.md", "## A\n")
    write(tmp_path / "i.png", "")
    deck = write(tmp_path / "d.yaml", "resources: {t: t.md, i: i.png}\n" + deck_text + "\n")
    with pytest.raises(BuildError, match=message):
        build(deck, tmp_path / "out")
