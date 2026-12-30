"""How a picture sits in its box. Mirrors PHP ``Helpers\\ImageFit``.

The arithmetic the writer uses to place a picture and the reader uses to
recognise it again. One copy, because ``cover`` is only recognisable by doing
exactly what the writer did.
"""

from __future__ import annotations

from .emu import php_round

__all__ = ["cover_rect", "image_mime", "image_size", "same_shape"]

#: How far a box may be from the picture's own proportions and still count as
#: having them, in EMU: a tenth of a point. Programs store whole EMU, or whole
#: hundredths of a millimetre, so a picture nobody stretched is rarely exact.
_SAME_SHAPE_EMU = 1270


def cover_rect(box_w: int, box_h: int, img_w: int, img_h: int) -> dict[str, int]:
    """The centre crop that fills a box without stretching, as the insets of an
    ``<a:srcRect>`` in thousandths of a percent."""
    box_aspect = box_w / box_h
    img_aspect = img_w / img_h
    if img_aspect > box_aspect:
        inset = int(php_round((1 - box_aspect / img_aspect) / 2 * 100000))
        return {"l": inset, "t": 0, "r": inset, "b": 0}
    inset = int(php_round((1 - img_aspect / box_aspect) / 2 * 100000)) if img_aspect < box_aspect else 0
    return {"l": 0, "t": inset, "r": 0, "b": inset}


def same_shape(box_w: int, box_h: int, img_w: int, img_h: int) -> bool:
    """Whether a box already has the picture's proportions.

    Then the picture is neither stretched nor letterboxed in it, and
    ``contain`` leaves it alone.
    """
    return (
        abs(img_h * box_w / img_w - box_h) <= _SAME_SHAPE_EMU
        or abs(img_w * box_h / img_h - box_w) <= _SAME_SHAPE_EMU
    )


def image_size(payload: bytes) -> tuple[int, int] | None:
    """Intrinsic pixel dimensions from a PNG / GIF / JPEG / WebP / BMP header.

    Stands in for PHP's ``getimagesizefromstring``, which the writer uses for
    ``fit: cover`` and ``fit: contain``. Hand-rolled on purpose — see the
    package's CONTRIBUTING.md on why an imaging dependency is not an option here.
    """
    n = len(payload)

    # PNG: IHDR width/height at offset 16, big-endian.
    if n >= 24 and payload[0:4] == b"\x89PNG":
        return (
            int.from_bytes(payload[16:20], "big"),
            int.from_bytes(payload[20:24], "big"),
        )

    # GIF: logical screen descriptor at offset 6, little-endian.
    if n >= 10 and payload[0:3] == b"GIF":
        return (
            int.from_bytes(payload[6:8], "little"),
            int.from_bytes(payload[8:10], "little"),
        )

    # JPEG: walk the marker chain to a start-of-frame.
    if n >= 4 and payload[0] == 0xFF and payload[1] == 0xD8:
        i = 2
        while i + 9 < n:
            if payload[i] != 0xFF:
                i += 1
                continue
            marker = payload[i + 1]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height = int.from_bytes(payload[i + 5 : i + 7], "big")
                width = int.from_bytes(payload[i + 7 : i + 9], "big")
                return (width, height)
            length = int.from_bytes(payload[i + 2 : i + 4], "big")
            i += 2 + length
        return None

    # WebP: three container flavours, each stating the size differently.
    if n >= 30 and payload[0:4] == b"RIFF" and payload[8:12] == b"WEBP":
        fourcc = payload[12:16]
        if fourcc == b"VP8 " and n >= 30:
            return (
                int.from_bytes(payload[26:28], "little") & 0x3FFF,
                int.from_bytes(payload[28:30], "little") & 0x3FFF,
            )
        if fourcc == b"VP8L" and n >= 25:
            bits = int.from_bytes(payload[21:25], "little")
            return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
        if fourcc == b"VP8X" and n >= 30:
            return (
                int.from_bytes(payload[24:27], "little") + 1,
                int.from_bytes(payload[27:30], "little") + 1,
            )
        return None

    # BMP: BITMAPINFOHEADER, signed 32-bit little-endian.
    if n >= 26 and payload[0:2] == b"BM":
        return (
            int.from_bytes(payload[18:22], "little", signed=True),
            abs(int.from_bytes(payload[22:26], "little", signed=True)),
        )

    return None


def image_mime(payload: bytes) -> str | None:
    """The MIME type :func:`image_size` would recognise, or None."""
    if payload[0:4] == b"\x89PNG":
        return "image/png"
    if payload[0:3] == b"GIF":
        return "image/gif"
    if payload[0:2] == b"\xff\xd8":
        return "image/jpeg"
    if payload[0:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "image/webp"
    if payload[0:2] == b"BM":
        return "image/bmp"
    return None
