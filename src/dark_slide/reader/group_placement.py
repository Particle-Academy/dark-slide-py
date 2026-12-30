"""Where a member of a group sits on the SLIDE. Mirrors PHP ``Reader\\GroupPlacement``.

A group states its own box (off, ext) and the coordinate space its members are
written in (chOff, chExt), so a member's numbers mean nothing until every group
around it has been applied. The deck has no groups: what comes back is the
member, placed where the slide shows it.

One case is approximate: a member turned by a quarter inside a group that is
stretched unevenly. PowerPoint stretches it along the slide's axes; here its own
width and height take the stretch.
"""

from __future__ import annotations

import math
from typing import Any

from ..helpers import emu as Emu

__all__ = ["place_in_groups"]

#: The furthest a coordinate may be from the origin (DrawingML's own bound).
_MAX_EMU = 27273042316900


def place_in_groups(box: dict[str, Any], groups: list[dict[str, Any]]) -> dict[str, int]:
    """``groups`` outermost first; ``rot`` is in 60000ths of a degree, clockwise."""
    for group in reversed(groups):
        box = _within(box, group)
    return {
        "x": _emu(box["x"]),
        "y": _emu(box["y"]),
        "cx": _emu(box["cx"]),
        "cy": _emu(box["cy"]),
        "rot": box["rot"],
    }


def _within(box: dict[str, Any], group: dict[str, Any]) -> dict[str, Any]:
    scale_x = group["cx"] / group["chCx"] if group["chCx"] > 0 else 1
    scale_y = group["cy"] / group["chCy"] if group["chCy"] > 0 else 1
    cx = box["cx"] * scale_x
    cy = box["cy"] * scale_y
    # The member's middle, measured from the group's middle: mirroring and
    # turning a group both happen around that point.
    dx = (box["x"] - group["chX"]) * scale_x + cx / 2 - group["cx"] / 2
    dy = (box["y"] - group["chY"]) * scale_y + cy / 2 - group["cy"] / 2
    rot = box["rot"]
    if group["flipH"]:
        dx = -dx
        rot = -rot
    if group["flipV"]:
        dy = -dy
        rot = -rot
    cos, sin = _turn(group["rot"])
    return {
        "x": group["x"] + group["cx"] / 2 + dx * cos - dy * sin - cx / 2,
        "y": group["y"] + group["cy"] / 2 + dx * sin + dy * cos - cy / 2,
        "cx": cx,
        "cy": cy,
        # math.fmod, not %: the sign follows the dividend, as in PHP and JS.
        "rot": int(math.fmod(rot + group["rot"], 21600000)),
    }


def _turn(rot: int) -> tuple[float, float]:
    """Cosine and sine of an angle in 60000ths of a degree. Quarter turns are
    stated rather than computed, so no engine's ``cos(90)`` leaves a residue."""
    quarter = {0: (1, 0), 5400000: (0, 1), 10800000: (-1, 0), 16200000: (0, -1)}.get(rot % 21600000)
    if quarter is not None:
        return quarter
    radians = rot / 60000 * math.pi / 180
    return (math.cos(radians), math.sin(radians))


def _emu(value: float) -> int:
    return int(max(-_MAX_EMU, min(_MAX_EMU, Emu.php_round(value))))
