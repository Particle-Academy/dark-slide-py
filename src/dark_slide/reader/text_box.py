"""The box around a text element, as the deck's ``style`` states it.

The inverse of :mod:`dark_slide.text.box_decoration`. Each part is read only
when the writer would paint the same thing again; a see-through outline, for one,
has no way to be stated and is left out. Mirrors PHP ``Reader\\TextBox``.
"""

from __future__ import annotations

import re
from typing import Any

from ..text import box_decoration as BoxDecoration
from .drawing import attr, dash, fill_color, number, opaque
from .drawing import color as color_of
from .nodes import Node, el
from .pixels import EMU, from_emu, simplest

__all__ = ["DEFAULT_INSETS", "box_padding", "box_radius", "box_style", "differing_sides"]

_DEFAULT_ADJ = 16667

#: EMU, per side
DEFAULT_INSETS = {"left": 91440, "right": 91440, "top": 45720, "bottom": 45720}


def box_style(sp_pr: Node | None, body_pr: Node | None, width: int, height: int) -> dict[str, Any]:
    """``width`` and ``height`` are the box in the units the writer will write it in."""
    style: dict[str, Any] = {}
    insets = dict(DEFAULT_INSETS)
    # On any other outline a fill would come back as a filled rectangle.
    if attr(el(sp_pr, "prstGeom"), "prst") in ("", "rect", "roundRect"):
        fill = fill_color(sp_pr)
        if fill is not None:
            style["fill"] = fill
        bar = _accent_bar(el(sp_pr, "gradFill"), width)
        if bar is not None:
            style["accentBar"], style["fill"] = bar
            insets[bar[0].get("side", "left")] = BoxDecoration.accent_inset_emu(bar[0])
        radius = box_radius(sp_pr, width, height)
        if radius is not None and radius > 0:
            style["radius"] = radius
        border = _border(el(sp_pr, "ln"))
        if border is not None:
            style["border"] = border
    padding = box_padding(body_pr, insets)
    if padding is not None:
        style["padding"] = padding
    return style


def box_radius(sp_pr: Node | None, width: int, height: int) -> int | float | None:
    """The corner radius of a rounded rectangle in design pixels, or None for any other shape."""
    geometry = el(sp_pr, "prstGeom")
    if attr(geometry, "prst") != "roundRect":
        return None
    adj = _DEFAULT_ADJ
    guides = el(geometry, "avLst")
    for guide in guides.children if guides is not None else []:
        match = re.fullmatch(r"val ([0-9]{1,9})", attr(guide, "fmla")) if attr(guide, "name") == "adj" else None
        if match is not None:
            adj = min(50000, int(match.group(1)))
    return simplest(
        max(1, min(width, height)) * adj / 100000,
        EMU,
        4,
        lambda px: BoxDecoration.round_rect_adjust(px, width, height),
        adj,
    )


def box_padding(body_pr: Node | None, defaults: dict[str, int] = DEFAULT_INSETS) -> int | float | dict[str, Any] | None:
    """The text insets, where they are not what a box without any has: one
    number when all four agree, else the sides that differ."""
    sides = {}
    for side, name in (("left", "lIns"), ("right", "rIns"), ("top", "tIns"), ("bottom", "bIns")):
        value = number(body_pr, name)
        sides[side] = DEFAULT_INSETS[side] if value is None else value
    return differing_sides(sides, defaults)


def differing_sides(
    sides: dict[str, int], defaults: dict[str, int] = DEFAULT_INSETS
) -> int | float | dict[str, Any] | None:
    if sides == defaults:
        return None
    if len(set(sides.values())) == 1:
        return from_emu(sides["left"], 4)
    return {side: from_emu(emu, 4) for side, emu in sides.items() if emu != defaults[side]}


def _border(line: Node | None) -> dict[str, Any] | None:
    color = opaque(el(line, "solidFill"))
    # A line that states no width is DrawingML's 9525; one of 0 is a hairline,
    # which the deck cannot ask for: a width of 0 there is no line at all.
    width = 9525 if attr(line, "w") == "" else number(line, "w")
    if color is None or not width:
        return None
    pattern = dash(line)
    return {"width": from_emu(width, 4), "color": color, **({"style": pattern} if pattern is not None else {})}


def _accent_bar(gradient: Node | None, width: int) -> tuple[dict[str, Any], str] | None:
    """An accent bar and the colour beside it.

    The writer paints both as one gradient whose four stops leave a hard edge,
    across the box from the left. Which side is the bar is not stated, so it is
    the narrower one.
    """
    across = el(gradient, "lin")
    if across is None or attr(across, "ang") != "0" or attr(gradient, "rotWithShape") != "0":
        return None
    listed = el(gradient, "gsLst")
    stops = [(number(stop, "pos"), color_of(stop)) for stop in (listed.children if listed is not None else [])]
    if len(stops) != 4 or any(None in stop for stop in stops):
        return None
    (start, left), (edge, left_end), (following, right_start), (end, right) = stops
    if start != 0 or end != 100000 or following != edge + 1 or left != left_end or right != right_start or edge < 1:
        return None

    on_right = edge >= 50000
    share = 100000 - following if on_right else edge
    bar: dict[str, Any] = {"color": right if on_right else left}
    # Only what is beside it may be see-through; the writer's bar is solid.
    if not bar["color"].startswith("#"):
        return None
    if share != BoxDecoration.accent_stop({}, width):
        bar["width"] = simplest(
            width * share / 100000,
            EMU,
            4,
            lambda px: BoxDecoration.accent_stop({"width": px}, width),
            share,
        )
    if on_right:
        bar["side"] = "right"
    return bar, left if on_right else right
