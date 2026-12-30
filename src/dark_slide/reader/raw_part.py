"""Looks things up in a part's text without parsing it.

One pattern for a whole tag, ``<name[^>]*attribute="…"``, starts over at every
``<name`` in the text, so a part that repeats the tag without the attribute takes
quadratic time. These walk the text once.
"""

from __future__ import annotations

import re


def raw_tag(xml: str, name: str) -> str | None:
    """The first ``<name …>``, or None when there is none or it is never closed."""
    m = re.search(rf"<{name}\b[^>]*", xml)
    return m.group(0) + ">" if m is not None and xml[m.end():m.end() + 1] == ">" else None


def raw_attribute(xml: str, name: str, attribute: str) -> str | None:
    """An attribute as written, of the first ``<name …>`` that states it."""
    for tag in re.finditer(rf"<{name}\b[^>]*", xml):
        m = re.match(rf'.*\b{attribute}="', tag.group(0), re.S)
        if m is None:
            continue
        start = tag.start() + m.end()
        end = xml.find('"', start)
        return None if end < 0 else xml[start:end]
    return None


def raw_between(xml: str, opening: str, closing: str) -> list[str]:
    """What stands between each pair of these two tags."""
    out: list[str] = []
    at = 0
    while (start := xml.find(opening, at)) >= 0:
        start += len(opening)
        end = xml.find(closing, start)
        if end < 0:
            break
        out.append(xml[start:end])
        at = end + len(closing)
    return out
