"""A text body as the deck writes one: ``content``, ``format`` and the ``style``
the words share. Mirrors PHP ``Reader\\TextBody`` step for step.

What every run or every paragraph has in common is style; what only some have is
markdown, where markdown has a way to say it, and is left out where it has not.
(A future list of what a read left out would be filled here: spacing that differs
between paragraphs or is stated in another unit, list markers that differ or come
from a symbol font, a slant that starts inside a word.)
"""

from __future__ import annotations

import math
import re
from typing import Any, Callable

from ..helpers import design_units as DesignUnits
from ..helpers import emu as Emu
from ..helpers import markdown_inline as MarkdownInline
from .drawing import attr, color, number
from .nodes import Node, deep_text, el
from .pixels import from_hundredths, whole

__all__ = ["ALIGNMENTS", "read_text"]

#: An ``algn`` in the deck's words; left is what nothing means.
ALIGNMENTS = {"ctr": "center", "r": "right", "just": "justify"}

#: The colour the writer gives an inline code span.
_CODE_COLOR = "#8B5CF6"

#: What ``# ``, ``## `` and ``### `` multiply the body size by; deeper ones only embolden.
_HEADINGS = ((1, 1.8), (2, 1.45), (3, 1.2))

_Run = dict[str, Any]
_Paragraph = dict[str, Any]


def read_text(body: Node | None, mono: str) -> dict[str, Any] | None:
    """The body's words and their style, or None when there is no body.

    ``mono`` is the mono face the deck records, or ``""``. ``empty`` in the
    result says that the body holds no words.
    """
    if body is None:
        return None
    paragraphs = [line for p in body.children if p.name == "p" for line in _lines(p, mono)]

    # A box set in a mono face throughout is a box with that typeface, not a box
    # of code spans, which the writer sets in the deck's own mono face and colours.
    # Nor is a run that holds nothing, or the character that ends a code span.
    words = _words(paragraphs)
    face = words[0]["face"] if words else ""
    throughout = bool(words) and words[0]["code"] and all(
        r["face"] == face and (face != mono or r["color"] != _CODE_COLOR) for r in words
    )
    for paragraph in paragraphs:
        for run in paragraph["runs"]:
            if run["code"] and (throughout or run["text"] == "" or "`" in run["text"]):
                run["code"] = False
                run["font"] = run["face"]

    marker = _list_marker(paragraphs)
    headings, base = _find_headings(paragraphs)
    # Bold and italic shared by EVERY run are the element's style, so they carry
    # no markers. Decided over the element rather than per paragraph: a bold
    # paragraph inside an otherwise plain box used to lose its weight. A heading
    # is bold because it is a heading, so it has no say in it.
    plain = _words([p for i, p in enumerate(paragraphs) if i not in headings])
    words = _words(paragraphs)
    bold = bool(plain) and all(r["b"] for r in plain)
    italic = bool(words) and all(r["i"] for r in words)

    raw: list[str] = []
    marked: list[str] = []
    markdown = False
    for i, paragraph in enumerate(paragraphs):
        if i in headings:
            prefix = "#" * headings[i] + " "
        else:
            prefix = "- " if paragraph["list"] is not None else ""
        line, decorated = _line(paragraph["runs"], prefix, bold or i in headings, italic)
        marked.append(line)
        raw.append("".join(r["text"] for r in paragraph["runs"]))
        markdown = markdown or decorated
    lines = marked if markdown else raw

    return {
        "content": "\n".join(lines),
        "format": "markdown" if markdown else "plain",
        "style": _style(body, paragraphs, plain, base, marker),
        "empty": "".join(lines) == "",
    }


def _words(paragraphs: list[_Paragraph]) -> list[_Run]:
    """The runs that hold any text."""
    return [r for p in paragraphs for r in p["runs"] if r["text"] != ""]


def _shared(items: list[dict[str, Any]], key: str) -> Any:
    """The value every item has under ``key``, or None when they differ or there are none."""
    first = items[0][key] if items else None
    return first if all(item[key] == first for item in items) else None


def _lines(p: Node, mono: str) -> list[_Paragraph]:
    """A paragraph's lines, each as a paragraph.

    A deck has no other way to say that a line ends. Only the first carries the
    list marker. A field is the text it shows.
    """
    p_pr = el(p, "pPr")
    lines: list[list[_Run]] = [[]]
    end: Node | None = None
    for child in p.children:
        if child.name in ("r", "fld"):
            t = el(child, "t")
            lines[-1].append(_run(el(child, "rPr"), deep_text(t) if t is not None else "", mono))
        elif child.name == "br":
            # Without words, how they would look is all there is to read.
            if not lines[-1]:
                lines[-1].append(_run(el(child, "rPr"), "", mono))
            lines.append([])
        elif child.name == "endParaRPr":
            end = child
    if not lines[-1] and end is not None:
        lines[-1].append(_run(end, "", mono))

    # A list by its character, by numbers, or (as the writer says it) with no
    # marker. `marker` is None for a character we could not repeat.
    listed: str | None = None
    marker: str | None = None
    char = el(p_pr, "buChar")
    auto = el(p_pr, "buAutoNum")
    if char is not None:
        listed = "char"
        value = attr(char, "char")
        face = attr(el(p_pr, "buFont"), "typeface")
        marker = value if face in ("", "Arial") and value not in ("", "none", "number") else None
    elif auto is not None and attr(auto, "type") == "arabicPeriod" and attr(auto, "startAt") in ("", "1"):
        listed = marker = "number"
    elif el(p_pr, "buNone") is not None and attr(p_pr, "indent") == "-228600" and attr(p_pr, "marL") == "228600":
        listed = marker = "none"

    look = {
        "list": listed,
        "marker": marker,
        "line": number(el(el(p_pr, "lnSpc"), "spcPct"), "val"),
        "before": number(el(el(p_pr, "spcBef"), "spcPts"), "val"),
        "after": number(el(el(p_pr, "spcAft"), "spcPts"), "val"),
        "algn": attr(p_pr, "algn"),
    }
    after = {**look, "list": None, "marker": None}
    return [{**(after if i else look), "runs": runs} for i, runs in enumerate(lines)]


def _run(r_pr: Node | None, text: str, mono: str) -> _Run:
    face = attr(el(r_pr, "latin"), "typeface")
    code = _is_mono(face, mono)
    return {
        "text": text,
        "b": attr(r_pr, "b") == "1",
        "i": attr(r_pr, "i") == "1",
        "u": attr(r_pr, "u") not in ("", "none"),
        "code": code,
        "sz": number(r_pr, "sz"),
        "color": color(el(r_pr, "solidFill")),
        "font": None if code or face == "" else face,
        "face": face,
        "spc": number(r_pr, "spc", True),
        "cap": attr(r_pr, "cap"),
    }


def _is_mono(face: str, mono: str) -> bool:
    """Whether a typeface is a mono one: the face the deck RECORDED, then the name.

    The name alone was enough while the writer always wrote Consolas; "Fira
    Code" has none of these words in it. The name stays because it is the only
    thing to go by in a file from anywhere else.
    """
    name = _lower(face)
    return name != "" and (name == _lower(mono) or "consola" in name or "mono" in name or "courier" in name)


def _lower(text: str) -> str:
    """ASCII lower case, which is what PHP's ``strtolower`` does."""
    return re.sub(r"[A-Z]", lambda m: m.group(0).lower(), text)


def _list_marker(paragraphs: list[_Paragraph]) -> str | None:
    """The one marker the box's lists use, as ``style.bullet`` has it.

    None for the round one, and for markers that differ or cannot be repeated. In
    a box that mixes them only the lines with a character stay a list.
    """
    marker = _shared([p for p in paragraphs if p["list"] is not None], "marker")
    if marker is not None:
        return None if marker == "•" else marker
    for paragraph in paragraphs:
        if paragraph["list"] != "char":
            paragraph["list"] = None
    return None


def _find_headings(paragraphs: list[_Paragraph]) -> tuple[dict[int, int], int | float | None]:
    """Which paragraphs are headings, and the size of the text they stand over:
    ``({paragraph index: level}, size)``.

    Those that are bold throughout and exactly as much larger as the writer makes
    a heading. Only when that accounts for the size of every paragraph.
    """
    sizes: dict[int, int] = {}
    bold: dict[int, bool] = {}
    for i, paragraph in enumerate(paragraphs):
        words = _words([paragraph])
        if not words:
            continue
        size = _shared(words, "sz")
        if size is None:
            return {}, None
        sizes[i] = size
        bold[i] = paragraph["list"] is None and all(r["b"] for r in words)
    smallest = min(sizes.values(), default=0)
    if smallest == 0 or max(sizes.values()) == smallest:
        return {}, None

    # The smallest is the text. Or the box holds nothing but headings, and the
    # text is the whole number of pixels they are multiples of.
    bases = [from_hundredths(smallest), *(math.floor(smallest / m / 37.5 + 0.5) for _, m in _HEADINGS)]
    for n, base in enumerate(bases):
        pt = DesignUnits.font_pt(base, None)
        levels = {Emu.hundredths_of_point(pt * m): level for level, m in _HEADINGS}
        found: dict[int, int] = {}
        for i, size in sizes.items():
            if n == 0 and size == smallest:
                continue
            if not bold[i] or size not in levels:
                break
            found[i] = levels[size]
        else:
            return found, base

    return {}, None


def _line(runs: list[_Run], prefix: str, all_bold: bool, all_italic: bool) -> tuple[str, bool]:
    """One paragraph as a line of markdown, and whether it says anything plain
    text would not. ``prefix`` is the heading or list marker."""
    pieces = [
        {
            "text": run["text"],
            "b": run["b"] and not all_bold,
            "i": run["i"] and not all_italic,
            "code": run["code"],
        }
        for run in runs
    ]
    # A marker cannot stand beside a space, so the spaces at either end of a
    # slanted or bold stretch are left outside it. They look the same there.
    for key in ("i", "b"):
        pieces = _outside(_joined(pieces), key, False)
        pieces = _joined(_outside(pieces, key, True))
    # The space after `# ` belongs to the marker, however much there is.
    if prefix.startswith("#"):
        pieces[0]["text"] = pieces[0]["text"].lstrip(" \t")
        pieces = _joined(pieces)
        if not pieces:
            return "", False

    line = _mark(pieces, False)
    pieces = _joined(pieces)
    # The writer's own reading of the line decides whether it says what the runs
    # do. Where the words themselves look like markers they are escaped.
    if _joined(MarkdownInline.tokenize(line)) != pieces:
        line = _mark(pieces, True)
    if prefix == "" and (MarkdownInline.heading_prefix(line)[0] > 0 or MarkdownInline.bullet_prefix(line)[0]):
        line = "\\" + line

    return prefix + line, prefix != "" or any(r["b"] or r["i"] or r["code"] for r in pieces)


def _outside(runs: list[_Run], key: str, end: bool) -> list[_Run]:
    """The runs with the spaces that start each stretch of ``key``, ``b`` or ``i``
    (or end it), taken out of it."""
    out: list[_Run] = []
    within = False
    for given in reversed(runs) if end else runs:
        run = dict(given)
        if run[key] and not within and not run["code"]:
            text = run["text"]
            core = text.rstrip(" \t") if end else text.lstrip(" \t")
            if core != text:
                spaces = text[len(core):] if end else text[: len(text) - len(core)]
                out.append({**run, "text": spaces, key: False})
                run["text"] = core
            if core == "":
                continue
        within = run[key]
        out.append(run)
    return out[::-1] if end else out


def _joined(runs: list[_Run]) -> list[_Run]:
    """The runs with neighbours that look the same made one.

    DrawingML splits text into runs for reasons that have nothing to do with
    emphasis, and a marker per run would close a span and open it again, which
    reads as the inverse.
    """
    out: list[_Run] = []
    for run in runs:
        if run["text"] == "":
            continue
        if out and all(out[-1][key] == run[key] for key in ("b", "i", "code")):
            out[-1]["text"] += run["text"]
        else:
            out.append({key: run[key] for key in ("text", "b", "i", "code")})
    return out


def _mark(runs: list[_Run], escape: bool) -> str:
    """The runs with their markers. A slant that starts inside a word cannot be
    marked, so it is dropped, from ``runs`` too."""
    line = ""
    b = False
    i = False
    for n, run in enumerate(runs):
        word = re.fullmatch(r"[A-Za-z0-9_]", line[-1:]) is not None
        if word and run["i"] and not i and not b and not run["b"]:
            run["i"] = False
        between = _markers(b, i, run["b"], run["i"], word)
        text = run["text"]
        if run["code"]:
            text = "`" + text + "`"
        elif escape:
            text = _escaped(text, n < len(runs) - 1 or run["b"] or run["i"])
        line += between + text
        b = run["b"]
        i = run["i"]
    return line + _markers(b, i, False, False, False)


def _markers(b: bool, i: bool, next_b: bool, next_i: bool, word: bool) -> str:
    """What stands between two runs: the end of one emphasis and the start of the next.

    A slant cannot start right after a letter, so inside bold text the bold is
    closed and opened again in front of it.
    """
    if i == next_i:
        if b == next_b:
            return ""
        return "**" if i else ("**" if b else "") + ("**" if next_b else "")
    if b == next_b and not (b and next_i and word):
        return "*"
    return ("**" if b else "") + ("*" if i else "") + ("**" if next_b else "") + ("*" if next_i else "")


def _escaped(text: str, marker_follows: bool) -> str:
    """Words with a backslash before every character that would be read as a marker."""
    out = re.sub(r"\\(?=[!-/:-@\[-`{-~])|[*_`]", lambda m: "\\" + m.group(0), text)
    return out + "\\" if marker_follows and out.endswith("\\") else out


def _style(
    body: Node, paragraphs: list[_Paragraph], plain: list[_Run], base: int | float | None, marker: str | None
) -> dict[str, Any]:
    """What the whole body shares. ``plain`` is the runs of the paragraphs that are not headings."""
    words = _words(paragraphs)
    # An empty box says how its words would look.
    every = words or [r for p in paragraphs for r in p["runs"]]
    text = plain if words else every
    first = next((r for r in (text or every) if not r["code"]), None)

    def all_have(items: list[_Run], key: str) -> bool:
        return bool(items) and all(r[key] for r in items)

    style: dict[str, Any] = {}
    size = first["sz"] if first is not None else None
    if size is None and every:
        size = every[0]["sz"]
    if base is not None:
        style["fontSize"] = base
    elif size is not None:
        style["fontSize"] = from_hundredths(size)
    if all_have(text, "b"):
        style["weight"] = 700
    if all_have(every, "i"):
        style["italic"] = True
    if all_have(every, "u"):
        style["underline"] = True
    if first is not None and first["color"] is not None:
        style["color"] = first["color"]
    if first is not None and first["font"] is not None:
        style["fontFamily"] = first["font"]

    align = ALIGNMENTS.get(paragraphs[0]["algn"]) if paragraphs else None
    if align is not None:
        style["align"] = align
    vertical = {"ctr": "middle", "b": "bottom"}.get(attr(el(body, "bodyPr"), "anchor"))
    if vertical is not None:
        style["verticalAlign"] = vertical

    line = _shared(paragraphs, "line")
    if line is not None:
        style["lineHeight"] = whole(line / 100000)
    for key, value in (
        ("spaceBefore", _shared(paragraphs, "before")),
        ("spaceAfter", _shared(paragraphs, "after")),
        ("letterSpacing", _shared(every, "spc")),
    ):
        if value is not None:
            style[key] = from_hundredths(value)
    caps = _shared(every, "cap")
    if caps in ("small", "all"):
        style["caps"] = caps
    if marker is not None:
        style["bullet"] = marker

    return style
