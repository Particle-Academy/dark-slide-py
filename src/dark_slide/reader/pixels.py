"""Lengths of a file as design pixels, on the 1920 canvas the reader reports.

Mirrors PHP ``Reader\\Pixels``.
"""

from __future__ import annotations

import math
from typing import Callable

from ..helpers import design_units as DesignUnits
from ..helpers import emu as Emu

__all__ = ["EMU", "HUNDREDTHS", "from_emu", "from_hundredths", "simplest", "whole"]

#: One design pixel, in hundredths of a point.
HUNDREDTHS = 37.5

#: One design pixel, in EMU.
EMU = 4762.5


def from_hundredths(value: int) -> int | float:
    """From hundredths of a point, the unit of type sizes and of the space around them."""
    return simplest(value, HUNDREDTHS, 2, lambda px: Emu.hundredths_of_point(DesignUnits.to_pt(px, None)), value)


def from_emu(value: int, decimals: int = 2) -> int | float:
    """From EMU, the unit of everything else."""
    return simplest(value, EMU, decimals, lambda px: Emu.from_pt(DesignUnits.to_pt(px, None)), value)


def simplest(
    value: float, per: float, decimals: int, writes: Callable[[float], int], target: int
) -> int | float:
    """``value`` in units of ``per``, as the shortest decimal the writer turns
    into ``target`` again.

    A size of 29 comes back as 29, not as the 29.01 that the rounded number in
    the file is nearest to. When none of up to ``decimals`` places does, the
    nearest there is. ``writes`` is what the writer makes of a candidate.
    """
    candidate = 0.0
    for places in range(decimals + 1):
        scale = 10**places
        candidate = math.floor(abs(value) * scale / per + 0.5) / scale
        if value < 0:
            candidate = -candidate
        if writes(candidate) == target:
            break
    return whole(candidate)


def whole(value: float) -> int | float:
    """An int when it is whole, so 88 reads as 88, not 88.0."""
    return int(value) if value == math.floor(value) else value
