"""Colours a file names rather than states, made plain. Mirrors PHP ``Reader\\ThemeColors``.

``accent1`` through the slide's colour map and its theme, a system colour by the
value the file gives for it, and any of them (or a stated colour) made lighter,
darker or see-through on the spot.

They are put into the parsed part as the plain ``srgbClr`` the rest of the reader
knows. One that cannot be worked out stays as it was: a name the theme has not, a
change other than the ones below, or a placeholder (``phClr``) for the colour of
whatever refers to it.
"""

from __future__ import annotations

import math
import re

from .drawing import attr
from .nodes import Node, el

__all__ = ["ThemeColors", "color_map"]


class ThemeColors:
    """The colours of one theme part, or of none."""

    def __init__(self, theme: Node | None) -> None:
        #: The theme's colours, RRGGBB by slot name.
        self._slots: dict[str, str] = {}
        scheme = el(el(theme, "themeElements"), "clrScheme")
        for slot in scheme.children if scheme is not None else []:
            hex_value = _stated(slot.children[0]) if slot.children else None
            if hex_value is not None:
                self._slots[slot.name] = hex_value

    def resolve(self, node: Node, names: dict[str, str]) -> None:
        """Make every colour under ``node`` plain. ``names``: :func:`color_map`."""
        for child in node.children:
            if child.name in ("schemeClr", "sysClr", "srgbClr"):
                hex_value = self._plain(child, names)
                if hex_value is None:
                    continue
                child.name = "srgbClr"
                child.attrs = {"val": hex_value}
                child.children = [c for c in child.children if c.name == "alpha"]
                child.tails = [""] * len(child.children)
            else:
                self.resolve(child, names)

    def _plain(self, node: Node, names: dict[str, str]) -> str | None:
        name = attr(node, "val")
        if node.name == "schemeClr":
            hex_value = self._slots.get(name if name in ("dk1", "lt1", "dk2", "lt2") else names.get(name, ""))
        else:
            hex_value = _stated(node)
        if hex_value is None:
            return None
        rgb = [int(hex_value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        for change in node.children:
            if change.name == "alpha":
                continue
            value = attr(change, "val")
            if not re.fullmatch(r"-?[0-9]{1,9}", value):
                return None
            by = int(value) / 100000
            if change.name == "lumMod":
                rgb = _lighter(rgb, by, 0.0)
            elif change.name == "lumOff":
                rgb = _lighter(rgb, 1.0, by)
            # Mixed with white or with black, as light is: not by the numbers.
            elif change.name == "tint":
                rgb = [_to_screen(_to_light(c) * by + 1 - by) for c in rgb]
            elif change.name == "shade":
                rgb = [_to_screen(_to_light(c) * by) for c in rgb]
            else:
                return None
        return "".join(f"{math.floor(_clamped(c) * 255 + 0.5):02X}" for c in rgb)


def color_map(node: Node | None) -> dict[str, str]:
    """What each colour name stands for, from a ``clrMap`` or an override of it."""
    return dict(node.attrs) if node is not None else {}


def _stated(node: Node) -> str | None:
    hex_value = {"srgbClr": attr(node, "val"), "sysClr": attr(node, "lastClr")}.get(node.name, "").upper()
    return hex_value if re.fullmatch(r"[0-9A-F]{6}", hex_value) else None


def _clamped(c: float) -> float:
    return max(0.0, min(1.0, c))


def _lighter(rgb: list[float], times: float, plus: float) -> list[float]:
    """The colour with its lightness (the L of HSL) times ``times`` plus ``plus``,
    and its hue and saturation kept."""
    high, low = max(rgb), min(rgb)
    spread = high - low
    light = (high + low) / 2
    target = _clamped(light * times + plus)
    room = 1 - abs(2 * light - 1)
    if spread <= 0 or room <= 0:
        return [target, target, target]
    saturation = spread / room
    wanted = saturation * (1 - abs(2 * target - 1))

    # Each channel keeps its place between the least and the most.
    return [target + ((c - low) / spread - 0.5) * wanted for c in rgb]


def _to_light(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_screen(value: float) -> float:
    c = _clamped(value)
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
