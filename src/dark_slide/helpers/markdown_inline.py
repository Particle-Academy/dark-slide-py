"""Inline-markdown tokenizer. Mirrors PHP ``Helpers\\MarkdownInline``.

Splits ONE paragraph (no newlines) into ``(text, b, i, code)`` runs that map
straight onto drawingML ``<a:r>`` elements. Block structure — headings,
bullets — is the caller's job; :func:`heading_prefix` and
:func:`bullet_prefix` are the two block markers it needs.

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
    runs: list[InlineRun] = []
    i = 0
    length = len(text)
    buf = ""
    bold = False
    italic = False
    # `code` is loop state in PHP but is never assigned: a code span pushes
    # its own run and continues, so the flag is always False when `flush`
    # reads it. Kept for shape-fidelity with the reference.
    code = False

    def flush() -> None:
        nonlocal buf
        if buf != "":
            runs.append({"text": buf, "b": bold, "i": italic, "code": code})
            buf = ""

    while i < length:
        c = text[i]
        next2 = text[i : i + 2]

        # CommonMark backslash escape: before ASCII punctuation the backslash
        # is dropped and the character is literal, so it can never open or
        # close a span. Before anything else the backslash is itself literal
        # and falls through below. Code spans are sliced raw, so nothing is an
        # escape inside one.
        if c == "\\" and i + 1 < length and _is_ascii_punctuation(text[i + 1]):
            buf += text[i + 1]
            i += 2
            continue

        # Code spans win outright — they swallow every marker literally.
        if c == "`" and not code:
            flush()
            end = text.find("`", i + 1)
            if end == -1:
                buf += text[i:]
                i = length
                continue
            runs.append({"text": text[i + 1 : end], "b": bold, "i": italic, "code": True})
            i = end + 1
            continue

        # Bold via ** or __ — a toggle, not a matched pair.
        if next2 in ("**", "__"):
            flush()
            bold = not bold
            i += 2
            continue

        # Italic via * or _. The word-boundary guard is what keeps
        # `snake_case_names` out of the italic path.
        if (c == "*" or c == "_") and not code:
            prev = text[i - 1] if i > 0 else " "
            # Closing: after anything but a space. It used to need a letter or a
            # digit, so `*really!*` and the end of `***both***` left their marker
            # in the text and the slant ran on to the line's end.
            if not italic or prev != " ":
                if not italic:
                    if not _is_word_char(prev) or prev == " ":
                        flush()
                        italic = True
                        i += 1
                        continue
                else:
                    flush()
                    italic = False
                    i += 1
                    continue

        buf += c
        i += 1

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
