"""What an element's ``href`` may be. Mirrors the PHP package's ``Helpers/Link``."""

from __future__ import annotations

import re

__all__ = ["is_allowed_link"]

_SCHEMES = ("http", "https", "mailto", "tel")


def is_allowed_link(href: str, max_length: int) -> bool:
    """Whether a link is http, https, mailto, tel or an address without a scheme.

    Never one with a control character in it, which a browser drops before it
    looks at the scheme, or a space before it. The reader and the writer ask the
    same question. ``max_length`` is in UTF-8 bytes.
    """
    if href == "" or len(href.encode("utf-8", "surrogatepass")) > max_length or re.search(r"^ |[\x00-\x1F\x7F]", href):
        return False
    # What stands before the first colon is a scheme unless a path began.
    scheme = re.match(r"([^:/?#]*):", href)
    return scheme is None or scheme.group(1).lower() in _SCHEMES
