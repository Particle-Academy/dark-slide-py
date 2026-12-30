"""Every limit a read keeps to, with its default.

The ``limits`` option of :func:`dark_slide.read`, :func:`dark_slide.to_bytes` and
:func:`dark_slide.convert_template`. They bound what an untrusted file can make a
read do. Raise one for files you trust, lower one to be stricter. Lengths of text
are UTF-8 bytes. Mirrors the PHP package's ``Limits``.
"""

from __future__ import annotations

from typing import Any

from .archive.source_archive import DEFAULTS as ARCHIVE
from .exceptions import ArchiveRefused

__all__ = ["ARCHIVE", "CONTENT", "archive_limits", "limits_from"]

#: Past any of these the thing it bounds is left out or read as something simpler;
#: the rest is read. 0 allows none. (Past one of ``ARCHIVE``, which are at least 1,
#: the whole file is refused with ``ArchiveRefused("archive_limit")``.)
CONTENT: dict[str, int] = {
    # Groups inside groups; members of a deeper one are left out.
    "maxGroupDepth": 32,
    # A longer link is left out, by the writer too.
    "maxLinkLength": 8192,
    # Code is highlighted again to check that it is code, which takes longer than
    # it is long. Past these a code block reads as text.
    "maxCodeCharacters": 500000,  # in the whole file
    "maxCodeLineLength": 5000,
    "maxCodeLanguageLength": 64,
    # Chart points a file claims to have but does not hold, in the whole file.
    "maxBlankChartPoints": 100000,
    # Levels of a slide's animation list searched below a click.
    "maxAnimationDepth": 4,
}


def limits_from(options: dict[str, Any] | None) -> dict[str, int]:
    """The limits to use: the defaults with the ``limits`` of ``options`` over them.

    A name that is not one of them, or a value that is not a whole number, is
    refused with ``ArchiveRefused("archive_limits")``, so a typing mistake cannot
    leave a file unbounded.
    """
    limits = (options or {}).get("limits")
    limits = {} if limits is None else limits
    if not isinstance(limits, dict):
        raise ArchiveRefused("archive_limits")
    for name, value in limits.items():
        least = 1 if name in ARCHIVE else 0
        if (name not in ARCHIVE and name not in CONTENT) or type(value) is not int or value < least:
            raise ArchiveRefused("archive_limits")
    return {**ARCHIVE, **CONTENT, **limits}


def archive_limits(limits: dict[str, int]) -> dict[str, int]:
    """Those of them that bound the archive."""
    return {name: limits[name] for name in ARCHIVE}
