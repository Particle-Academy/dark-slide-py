"""A code block, recognised by its note AND by its looks.

The writer leaves a note on the shape (:data:`CODE_EXT_URI`). The note alone
would turn a box someone has since rewritten in PowerPoint back into code, so the
words are highlighted again in the recorded language. Only when that gives the
very runs the file holds, in the same colours, one size and the mono face, on the
writer's own background, is it still our block. Anything else is an ordinary text
box, and reads as one. Mirrors PHP ``Reader\\CodeBlock``.
"""

from __future__ import annotations

from typing import Any

from ..helpers import syntax_highlighter as SyntaxHighlighter
from .drawing import attr, color, number
from .nodes import Node, deep_text, el
from .pixels import from_hundredths

__all__ = ["CODE_EXT_URI", "read_code"]

#: Extension uri under which a code block says that it is one, on its shape's
#: ``<p:nvPr>``, with the language it was highlighted in. Without it a code block
#: is a text box in a mono face, and reads back as that.
CODE_EXT_URI = "urn:particle-academy:dark-slide:code"

_BACKGROUND = "#0F172A"

#: Highlighting takes longer than its input is long, so both are bounded, in UTF-8 bytes.
_MAX_LINE = 5000
_MAX_LANGUAGE = 64


def read_code(
    sp: Node, sp_pr: Node | None, body: Node | None, mono: str, budget: dict[str, int]
) -> dict[str, Any] | None:
    """``budget["code"]`` is how many more bytes this read may highlight; reduced by what was used."""
    note = _note(sp)
    if note is None or body is None or color(el(sp_pr, "solidFill")) != _BACKGROUND:
        return None
    language = attr(note, "language")
    if len(language.encode("utf-8")) > _MAX_LANGUAGE:
        return None

    lines: list[str] = []
    size: int | None = None
    for p in body.children:
        if p.name != "p":
            continue
        line = ""
        runs: list[tuple[str, str | None]] = []
        for child in p.children:
            if child.name == "pPr":
                continue
            if child.name not in ("r", "endParaRPr"):
                return None
            r_pr = el(child, "rPr") if child.name == "r" else child
            sz = number(r_pr, "sz")
            size = sz if size is None else size
            if sz is None or sz != size:
                return None
            if child.name == "endParaRPr":
                continue
            if attr(r_pr, "b") + attr(r_pr, "i") + attr(r_pr, "u") != "" or attr(el(r_pr, "latin"), "typeface") != mono:
                return None
            t = el(child, "t")
            text = deep_text(t) if t is not None else ""
            line += text
            runs.append((text, color(el(r_pr, "solidFill"))))
        length = len(line.encode("utf-8"))
        budget["code"] -= length
        if length > _MAX_LINE or budget["code"] < 0 or runs != _highlighted(line, language):
            return None
        lines.append(line)
    if size is None:
        return None

    return {
        "code": "\n".join(lines),
        **({"language": language} if language != "" else {}),
        "style": {"fontSize": from_hundredths(size)},
    }


def _highlighted(line: str, language: str) -> list[tuple[str, str | None]]:
    """The runs the writer makes of a line: text and colour."""
    return [
        (token["text"], "#" + SyntaxHighlighter.color_for(token["kind"]))
        for token in SyntaxHighlighter.tokenize(line, language or None)
        if token["text"] != ""
    ]


def _note(sp: Node) -> Node | None:
    extensions = el(el(el(sp, "nvSpPr"), "nvPr"), "extLst")
    for ext in extensions.children if extensions is not None else []:
        if ext.name == "ext" and attr(ext, "uri") == CODE_EXT_URI:
            note = el(ext, "code")
            if note is not None:
                return note
    return None
