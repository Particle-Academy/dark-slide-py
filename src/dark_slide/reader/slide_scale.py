"""Lengths of a slide that is not 10 inches wide, in proportion to one that is.

A deck states every length on a canvas 1920 wide, whatever the slide it came from,
and the writer's slide is always 10 inches wide. So 18pt on PowerPoint's 13.33 inch
slide is 13.5pt here: the same share of the slide. Places and sizes of elements
need none of this, because they are read as shares. Mirrors PHP
``Reader\\SlideScale``.
"""

from __future__ import annotations

import math
import re

from ..helpers import emu as Emu
from .nodes import Node, el

__all__ = ["scale_lengths"]

#: The attributes that hold a length and are read as one, by element.
_LENGTHS = {
    "rPr": ("sz", "spc"),
    "endParaRPr": ("sz", "spc"),
    "spcPts": ("val",),
    "ln": ("w",),
    "lnL": ("w",),
    "lnR": ("w",),
    "lnT": ("w",),
    "lnB": ("w",),
    "bodyPr": ("lIns", "rIns", "tIns", "bIns"),
    "tcPr": ("marL", "marR", "marT", "marB"),
    "tr": ("h",),
}

#: What DrawingML means by a length that is not there.
_UNSTATED = {
    "w": "9525",
    "lIns": "91440", "rIns": "91440", "tIns": "45720", "bIns": "45720",
    "marL": "91440", "marR": "91440", "marT": "45720", "marB": "45720",
}


def scale_lengths(node: Node, width: int) -> None:
    """Rewrite the lengths under ``node``, of a slide ``width`` EMU wide."""
    if width == Emu.DEFAULT_SLIDE_WIDTH:
        return
    for child in node.children:
        # A cell that says nothing about itself still has insets.
        if child.name == "tc" and el(child, "tcPr") is None:
            child.children.append(Node("tcPr", {}, ""))
            child.tails.append("")
        for name in _LENGTHS.get(child.name, ()):
            value = child.attrs.get(name, _UNSTATED.get(name, ""))
            if re.fullmatch(r"-?[0-9]{1,9}", value):
                child.attrs[name] = str(_scaled(int(value), width))
        scale_lengths(child, width)


def _scaled(value: int, width: int) -> int:
    """At most nine digits, like any number the reader takes."""
    # Doubles throughout, as in PHP and Node.
    exact = float(abs(value)) * float(Emu.DEFAULT_SLIDE_WIDTH) / float(width) + 0.5
    size = 999999999 if exact >= 999999999 else math.floor(exact)
    return -size if value < 0 else size
