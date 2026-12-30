"""Inline-markdown tokenizer. Mirrors PHP ``Helpers\\MarkdownInline``.

Splits ONE paragraph (no newlines) into ``(text, b, i, code)`` runs that map
straight onto drawingML ``<a:r>`` elements. Block structure — headings,
bullets — is the caller's job; :func:`heading_prefix` and
:func:`bullet_prefix` are the two block markers it needs.

A marker that does not start or end a span is literal text, so ``2 * 3`` keeps its
star. Which ones do is CommonMark's rule: a span starts at a marker with something
other than a space after it, ends at the same marker with something other than a
space before it, and ``_`` does neither inside a word. Two things differ, both to
do with what decks hold: ``*`` does not start a span right after a letter or a
digit (``2*3*4`` is a product), and a bold span may end after a space
(``**Label: **value``).

Backslash escapes follow CommonMark: a backslash before any ASCII punctuation
character makes that character literal and is removed; a backslash before
anything else is a literal backslash. Inside a code span a backslash is always
literal.

**String indexing.** PHP indexes this loop by BYTE and the Node port by UTF-16
code unit; Python indexes by codepoint, which is a third scheme. All three
agree, and the reason is worth writing down rather than trusting: every cut
this loop makes is at an ASCII marker (`` ` ``, ``*``, ``_``), and neither a
UTF-8 continuation byte nor a UTF-16 surrogate half can equal an ASCII byte.
So the three index spaces disagree about the *numbers* and agree about the
*positions*. The ``unicodeText`` parity fixture pins it against the PHP
engine rather than leaving it as an argument.
"""

from __future__ import annotations

import re
from typing import TypedDict

__all__ = ["InlineRun", "tokenize", "bullet_prefix", "heading_prefix"]

_WORD_CHAR = re.compile(r"[a-zA-Z0-9_]")
# No DOTALL: the PHP pattern carries no `s` modifier, and the caller has
# already split on "\n", so `.` must not cross a line either way.
#: PHP's white space, which has no non-breaking space in it: that makes no heading.
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$", re.ASCII)


class InlineRun(TypedDict):
    text: str
    b: bool
    i: bool
    code: bool


def _is_word_char(ch: str) -> bool:
    return _WORD_CHAR.match(ch) is not None


def _is_space(ch: str) -> bool:
    return ch == " " or ch == "\t"


def _is_ascii_punctuation(ch: str) -> bool:
    """CommonMark's ASCII punctuation set: codepoints 33-47, 58-64, 91-96 and
    123-126. A non-ASCII codepoint is never in range, so a backslash before one
    stays literal, as it does over PHP's bytes."""
    o = ord(ch)
    return 33 <= o <= 47 or 58 <= o <= 64 or 91 <= o <= 96 or 123 <= o <= 126


def tokenize(text: str) -> list[InlineRun]:
    """Tokenize a single paragraph into runs.

    Never raises and never drops input: an unmatched marker falls through as
    literal text, and an empty paragraph yields one empty run so the caller
    still emits an ``<a:p>``.
    """
    # Words, code spans and markers, in order, as [text, code, turn]. A marker
    # counts for nothing (turn 0) until its partner is found.
    pieces: list[tuple[str, bool, int]] = []
    waiting: dict[str, list[int]] = {"**": [], "__": [], "*": [], "_": []}
    length = len(text)
    buf: list[str] = []
    i = 0
    while i < length:
        c = text[i]

        # CommonMark backslash escape: before ASCII punctuation the backslash
        # is dropped and the character is literal, so it can never open or
        # close a span. Before anything else the backslash is itself literal
        # and falls through below. Code spans are sliced raw, so nothing is an
        # escape inside one.
        if c == "\\" and i + 1 < length and _is_ascii_punctuation(text[i + 1]):
            buf.append(text[i + 1])
            i += 2
            continue

        # Code spans win outright: they swallow every marker literally.
        if c == "`":
            end = text.find("`", i + 1)
            if end == -1:
                # Unmatched, so the rest is plain: a run of its own.
                pieces.append(("".join(buf), False, 0))
                pieces.append(("", False, 0))
                buf = [text[i:]]
                break
            pieces.append(("".join(buf), False, 0))
            pieces.append((text[i + 1 : end], True, 0))
            buf = []
            i = end + 1
            continue

        if c != "*" and c != "_":
            buf.append(c)
            i += 1
            continue

        marker = c + c if text[i + 1 : i + 2] == c else c
        prev = text[i - 1] if i > 0 else " "
        i += len(marker)
        following = text[i] if i < length else " "
        if buf:
            pieces.append(("".join(buf), False, 0))
            buf = []
        at = len(pieces)
        starts = waiting[marker]
        turn = 0
        if (
            starts and starts[-1] < at - 1
            and (marker != c or not _is_space(prev))
            and (c != "_" or not _is_word_char(following))
        ):
            pieces[starts.pop()] = (marker, False, 1)
            turn = -1
        elif not _is_space(following) and (marker == "**" or not _is_word_char(prev)):
            starts.append(at)
        pieces.append((marker, False, turn))
    pieces.append(("".join(buf), False, 0))

    runs: list[InlineRun] = []
    bold = 0
    italic = 0
    buf = []

    def flush() -> None:
        plain = "".join(buf)
        buf.clear()
        if plain != "":
            runs.append({"text": plain, "b": bold > 0, "i": italic > 0, "code": False})

    for piece, code, turn in pieces:
        # (An empty piece ends the run before it.)
        if not code and turn == 0 and piece != "":
            buf.append(piece)
            continue
        flush()
        if code:
            runs.append({"text": piece, "b": bold > 0, "i": italic > 0, "code": True})
        elif len(piece) == 2:
            bold += turn
        else:
            italic += turn
    flush()

    if not runs:
        runs.append({"text": "", "b": False, "i": False, "code": False})

    return runs


def bullet_prefix(line: str) -> tuple[bool, str]:
    """``(is_bullet, content_without_marker)`` for ``- `` / ``* `` leaders."""
    if line.startswith("- ") or line.startswith("* "):
        return (True, line[2:])
    return (False, line)


def heading_prefix(line: str) -> tuple[int, str]:
    """``(level 1..6, content)`` for an ATX heading, or ``(0, line)``.

    Only a paragraph-leading marker counts; a ``#`` mid-line is plain text.
    """
    m = _HEADING.match(line)
    if m:
        return (len(m.group(1)), m.group(2))
    return (0, line)
