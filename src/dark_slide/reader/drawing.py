"""The few DrawingML questions every part of the reader asks. Mirrors PHP ``Reader\\Drawing``."""

from __future__ import annotations

import re

from .nodes import Node, at, el

__all__ = ["attr", "color", "dash", "fill_color", "number", "opaque"]

#: The dash names DrawingML has, without ``solid``, which is what no dash means.
_DASHES = (
    "dot", "dash", "lgDash", "dashDot", "lgDashDot", "lgDashDotDot", "sysDash", "sysDot", "sysDashDot", "sysDashDotDot",
)


def attr(node: Node | None, name: str) -> str:
    """An attribute, or ``""`` when it is not there."""
    return at(node, name) or ""


def number(node: Node | None, name: str, signed: bool = False) -> int | None:
    """A whole number of at most nine digits, or None for anything else."""
    value = attr(node, name)
    return int(value) if re.fullmatch(r"-?[0-9]{1,9}" if signed else r"[0-9]{1,9}", value) else None


def color(solid_fill: Node | None) -> str | None:
    """A ``<a:solidFill>`` as the deck writes colours: ``#RRGGBB``, or
    ``rgba(r,g,b,a)`` when it carries an alpha below opaque.

    The alpha is formatted from the integer (thousandths of a percent), never
    through a float, so the three engines print the same digits.
    """
    clr = el(solid_fill, "srgbClr")
    if clr is None:
        return None
    hex_value = attr(clr, "val").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", hex_value):
        return None
    # An alpha of more digits than this is above opaque, whatever they are.
    digits = attr(el(clr, "alpha"), "val")
    digits = digits.lstrip("0") or "0" if re.fullmatch(r"[0-9]+", digits) else "100000"
    if len(digits) > 5:
        return "#" + hex_value
    fraction = digits.rjust(5, "0").rstrip("0")
    r, g, b = (int(hex_value[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{'0' if fraction == '' else '0.' + fraction})"


def fill_color(properties: Node | None) -> str | None:
    """What a shape, a text box or a table cell is filled with, as one colour.

    A gradient is its first stop and a pattern its foreground, because the deck
    has no other fill for them. None when there is none, or none that can be
    read: a picture, or a colour that cannot be worked out.
    """
    for holder in (
        el(properties, "solidFill"),
        el(el(el(properties, "gradFill"), "gsLst"), "gs"),
        el(el(properties, "pattFill"), "fgClr"),
    ):
        if holder is not None:
            return color(holder)
    return None


def opaque(solid_fill: Node | None) -> str | None:
    """The colour, only when it is opaque: for the places that cannot hold a see-through one."""
    value = color(solid_fill)
    return value if value is not None and value.startswith("#") else None


def dash(line: Node | None) -> str | None:
    """A line's dash: ``dashed`` and ``dotted`` for the two PowerPoint calls
    ``dash`` and ``sysDot``, else its own name. None for a solid line or a name
    DrawingML does not have."""
    name = attr(el(line, "prstDash"), "val")
    return {"dash": "dashed", "sysDot": "dotted"}.get(name, name) if name in _DASHES else None
