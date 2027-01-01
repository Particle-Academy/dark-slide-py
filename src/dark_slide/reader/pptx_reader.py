"""Best-effort PPTX → Deck reader. A port of PHP ``DarkSlide\\Reader\\PptxReader``.

Every field the writer expresses and the file holds comes back. In a file from
another program, masters and effects the deck has no word for do not, and that
is deliberately quiet: anything it cannot model is **skipped, never thrown** — a deck that
came from PowerPoint will always contain constructs no reader models, and
failing the whole import over one of them is the wrong trade for a tool an
agent drives.

Reading is the one half of this package where an off-the-shelf parser is the
right call: nothing is serialised, so no byte contract exists to protect. It
uses ``xml.etree.ElementTree`` and matches on LOCAL names, ignoring namespace
binding entirely — which is what the PHP XPath and the Node tree-walker both
do in effect.

**A DOCTYPE is refused, in every part.** A ``.pptx`` never legitimately carries
one, and a document type declaration is the entry point for entity expansion.
The input here is a file someone uploaded. ``archive/part_xml.py`` is the one
place a part gets parsed.

**read() is a pure function of its bytes.** The same package read twice — in
the same second or a year apart, here or on another machine — comes back as an
identical structure, down to every generated id. That is a contract rather than
a property of the current code: consumers store reads and diff them, and one
clock- or RNG-derived field turns a diff of unchanged content into a whole-deck
replace. Nothing here may put the clock, a random number or the environment
into a value it returns.

**That diff is YOURS, not this package's.** ``Differ``, ``Reducer`` and the
``DeckOp`` vocabulary exist only in the PHP package — there is no diff surface
here, and nothing in this repo guards the property described above on your
behalf. This docstring used to describe the failure without saying where the
differ lived, which reads as a promise that something upstream handles it. It
does not. What this package owes you is a pure ``read()``; comparing two reads
is your code, and the guard worth copying is "does the diff mention the part
that did not change?" — threshold-free, because a whole-deck replace satisfies
every bound (it is one operation, and smaller than the ``.pptx``).

**The id is a function of the CONTENT, never of the package bytes.** That
distinction took three attempts to state correctly, so it is worth being blunt
about: a digest of the bytes identifies a SERIALISATION, and two serialisations
of one deck are not byte-equal. 0.3.1 hashed the whole package, which followed
the writer's clock. 0.3.2 excluded the clock-bearing part, which removed ONE
source of byte variance and left the rest — a deck carrying a shape or a code
block still re-serialises to different ``ppt/slides/slideN.xml`` bytes, so the id
still moved while the structure sat perfectly still. ``_content_digest`` hashes
what ``read()`` RETURNS.

The consequence to hold on to: **any two byte layouts that read to the same
structure get the same id.** It does NOT follow that a file from another producer
and a DarkSlide-authored file of "the same deck" agree — that holds only as far
as ``read()`` normalises them to the same structure, which is not promised here
and is not what this guarantees.
"""

from __future__ import annotations

import base64
import os
import math
import re
import struct
import zlib
from html import unescape
from typing import Any

from ..archive import office_template
from ..archive.part_xml import is_refused
from ..archive.source_archive import SourceArchive
from ..exceptions import ArchiveRefused
from ..helpers import design_units as DesignUnits
from ..helpers import emu as Emu
from ..helpers.image_fit import cover_rect, image_size, same_shape
from ..helpers.link import is_allowed_link
from ..limits import archive_limits, limits_from
from ..util import php_float
from .code_block import read_code
from .drawing import attr as _attr
from .drawing import color as _color
from .drawing import fill_color as _fill_color
from .drawing import number as _number
from .group_placement import place_in_groups
from .nodes import Node as _Node
from .nodes import at as _at
from .nodes import body_text
from .nodes import deep_text as _deep_text
from .nodes import descendant as _descendant
from .nodes import descendants as _descendants
from .nodes import el as _el
from .nodes import parse_xml as _parse_xml
from .pixels import from_emu, simplest
from .raw_part import raw_attribute, raw_between, raw_tag
from .slide_motion import read_animations, read_transition
from .slide_scale import scale_lengths
from .table_reader import read_table
from .text_body import read_text
from .text_box import box_padding, box_radius, box_style
from .theme_colors import ThemeColors, color_map

__all__ = ["PptxReader"]


def _canonicalize(value: Any, feed: Any) -> None:
    """Feed one value to the digest in a form all three engines agree on.

    This is a CANONICAL ENCODING and its rules are the contract, not an
    implementation detail — the PHP and Node engines implement the same one and
    the reader-parity suite compares the resulting id, so a divergence here is a
    divergence in the id. Spelled out::

        None            ~
        True / False    T / F
        number          # then the eight bytes of the IEEE-754 binary64, big endian
        str             s, the UTF-8 BYTE length in decimal, :, then the bytes
        empty [] / {}   e
        list            [ then each item, then ]
        dict            { then each key then its value, keys ascending, then }

    Three of those choices are load-bearing:

    **Numbers go in as raw IEEE bits, never as text.** The three languages
    disagree about the TYPE of a number — PHP's ``int / int`` is an int when it
    divides exactly, Python's ``/`` is always a float, JS has only doubles — and
    about how a float RENDERS: PHP's depends on the ``serialize_precision`` ini
    setting, which a consumer can change underneath us. Bit patterns have no such
    freedom. Two finite doubles that compare equal have identical bits, and both
    parity suites already assert the engines read numerically equal values, so
    agreement here follows from a property that is already tested. ``-0.0`` is
    the one exception to that and is normalised; non-finite values cannot occur
    in a deck and are mapped to a marker rather than trusted.

    **Strings are length-prefixed**, so there is no escaping convention for three
    languages to agree on.

    **An empty list and an empty dict collapse to ONE marker.** PHP cannot tell
    them apart — ``[]`` is both — so a table row with no cells is ``[]`` there
    and ``{}`` here. Both parity suites already normalise the two together, which
    is the estate deciding that distinction is not meaningful; a digest depending
    on it would depend on something already ruled meaningless.

    Keys are sorted rather than taken in insertion order. Python's ``sorted``
    is code-point order, which for UTF-8 is PHP's byte order, and matches JS's
    UTF-16 order for everything below U+10000. Every key a read deck contains is
    machine-generated ASCII, which the purity suite checks rather than assumes.

    ``bool`` is tested BEFORE ``int``: in Python ``isinstance(True, int)`` is
    true, so a bool would otherwise be digested as the number 1.
    """
    if value is None:
        feed(b"~")
        return
    if value is True:
        feed(b"T")
        return
    if value is False:
        feed(b"F")
        return
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            feed(b"?")
            return
        if number == 0.0:
            # -0.0 and 0.0 are equal but not bit-equal, and either can be
            # reached. Collapse to +0.0 so the engines cannot disagree.
            number = 0.0
        feed(b"#")
        feed(struct.pack(">d", number))
        return
    if isinstance(value, str):
        raw = value.encode("utf-8")
        feed(b"s" + str(len(raw)).encode("ascii") + b":")
        feed(raw)
        return
    if isinstance(value, (list, tuple)):
        if not value:
            feed(b"e")
            return
        feed(b"[")
        for item in value:
            _canonicalize(item, feed)
        feed(b"]")
        return
    if isinstance(value, dict):
        if not value:
            feed(b"e")
            return
        feed(b"{")
        for key in sorted(value.keys(), key=str):
            _canonicalize(str(key), feed)
            _canonicalize(value[key], feed)
        feed(b"}")
        return

    # Unreachable for a deck, which is lists, dicts and scalars all the way down.
    feed(b"?")


def _to_int(value: str | None) -> int:
    """PHP's ``(int)`` cast of an attribute string: junk becomes 0."""
    if value is None:
        return 0
    m = re.match(r"\s*[+-]?[0-9]+", value)
    return int(m.group(0)) if m else 0


def _basename(path: str) -> str:
    return path.split("/")[-1]


def _dirname(path: str) -> str:
    idx = path.rfind("/")
    return "." if idx < 0 else path[:idx]


def _extension(path: str) -> str:
    base = _basename(path)
    idx = base.rfind(".")
    return "" if idx < 0 else base[idx + 1 :].lower()


def read_bounded(path: str, limit: int) -> bytes:
    """A package file, read with the archive guard's size bound before any
    allocation past it (PHP's `SourceArchive::fromPath`). A missing file is
    still `FileNotFoundError`, as it always was here."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")
    with open(path, "rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ArchiveRefused("archive_limit")
    return data


#: Holds an element's id in the file until its slide has been read; never returned.
_SHAPE_ID = "#shape"
#: The same for how many paragraphs it has, which is not how many lines.
_PARAGRAPHS = "#paragraphs"

#: The names the writer gives its layouts: (layout, the type it gives each).
_LAYOUTS = {
    "Title": ("title", "title"),
    "Title Content": ("title-content", "obj"),
    "Two Column": ("two-column", "twoObj"),
    "Section Divider": ("section-divider", "secHead"),
    "Image Text": ("image-text", "picTx"),
    "Text Image": ("text-image", "picTx"),
    "Quote": ("quote", "obj"),
}

_SHAPES = {
    "rect": "rect",
    "roundRect": "rounded-rect",
    "ellipse": "ellipse",
    "triangle": "triangle",
    "line": "line",
    "rightArrow": "arrow",
}


def _map_override(part: _Node | None) -> _Node | None:
    """The colour map a slide or a layout has in place of its master's."""
    return _el(_el(part, "clrMapOvr"), "overrideClrMapping")


def _related(rels: dict[str, dict[str, Any]], kind: str) -> str | None:
    """The first part of this type among ``rels``."""
    return next((r["target"] for r in rels.values() if r["type"].endswith(kind)), None)


def _with_animations(elements: list[dict[str, Any]], slide: _Node, max_depth: int) -> list[dict[str, Any]]:
    """The elements with their entrance animations, and without the shape ids
    the timing tree names them by."""
    shapes = []
    for element in elements:
        paragraphs = element.pop(_PARAGRAPHS)
        shapes.append({"spid": element.pop(_SHAPE_ID), "paragraphs": paragraphs if element["type"] == "text" else None})
    for i, animation in read_animations(slide, shapes, max_depth).items():
        elements[i]["animation"] = animation
    return elements


def _angle(xfrm: _Node | None, name: str = "rot") -> int:
    """An ``<a:xfrm>``'s rotation in 60000ths of a degree; 0 when absent or not an angle."""
    return _number(xfrm, name, True) or 0


def _thousandths(value: int) -> str:
    """12500 as "12.5": printed from the integer, so the three engines print the same digits."""
    value = max(0, value)
    fraction = str(value % 1000).rjust(3, "0").rstrip("0")
    return str(value // 1000) + ("" if fraction == "" else "." + fraction)


def _picture_fit(src_rect: _Node | None, box: dict[str, int], size: tuple[int, int] | None) -> dict[str, Any]:
    """How a picture sits in its box, read from the crop and the proportions,
    because the file states neither word. Mirrors PHP ``PptxReader::pictureFit``.

    * a crop the writer would make for ``cover`` is ``cover``
    * any other crop is stated as ``crop``, on a ``fill``
    * no crop, in a box with the picture's own proportions: ``contain``
    * no crop, in any other box: stretched, so ``fill``

    A picture whose size cannot be read reads as ``fill``, which is what the
    file does with it. A crop that reaches outside the picture (PowerPoint's way
    of leaving a margin) or leaves nothing of it has no equivalent here and
    reads as ``contain``, without a crop.
    """
    inset: dict[str, int] = {}
    for side in ("l", "t", "r", "b"):
        value = _at(src_rect, side)
        value = "0" if value is None else value
        if not re.fullmatch(r"[0-9]{1,6}", value):
            return {"fit": "contain"}
        inset[side] = int(value)
    box_w = max(1, box["cx"])
    box_h = max(1, box["cy"])
    if _at(src_rect, "l") is not None and size is not None and inset == cover_rect(box_w, box_h, *size):
        return {"fit": "cover"}
    if sum(inset.values()) == 0:
        return {"fit": "contain" if size is not None and same_shape(box_w, box_h, *size) else "fill"}
    w = 100000 - inset["l"] - inset["r"]
    h = 100000 - inset["t"] - inset["b"]
    if w <= 0 or h <= 0:
        return {"fit": "contain"}
    return {
        "fit": "fill",
        "crop": {"x": inset["l"] / 100000, "y": inset["t"] / 100000, "w": w / 100000, "h": h / 100000},
    }


def _group_space(group: _Node) -> dict[str, Any]:
    """A group's box and the space its members are written in. One that states neither changes nothing."""
    xfrm = _el(_el(group, "grpSpPr"), "xfrm")
    space: dict[str, Any] = {
        key: _to_int(_at(_el(xfrm, child), name))
        for key, child, name in (
            ("x", "off", "x"), ("y", "off", "y"), ("cx", "ext", "cx"), ("cy", "ext", "cy"),
            ("chX", "chOff", "x"), ("chY", "chOff", "y"), ("chCx", "chExt", "cx"), ("chCy", "chExt", "cy"),
        )
    }
    space["rot"] = _angle(xfrm)
    space["flipH"] = _at(xfrm, "flipH") in ("1", "true")
    space["flipV"] = _at(xfrm, "flipV") in ("1", "true")
    return space


def _copy_tree(source: _Node) -> _Node:
    """Resolve a chart on a fresh tree for each slide, without recursive copying."""
    def copy(node: _Node) -> _Node:
        result = _Node(node.name, dict(node.attrs), node.text)
        result.tails = list(node.tails)
        return result
    root = copy(source)
    pending = [(source, root)]
    while pending:
        original, result = pending.pop()
        for child in original.children:
            next_child = copy(child)
            result.children.append(next_child)
            pending.append((child, next_child))
    return root


class PptxReader:
    """Read a ``.pptx`` back into the deck schema."""

    def __init__(self) -> None:
        #: By rId: type, target (the part in the package), raw (as written), external.
        self._current_slide_rels: dict[str, dict[str, Any]] = {}
        #: What the current slide's colour names mean: its theme's colours, and its
        #: colour map. A chart on it uses them too.
        self._theme_colors = ThemeColors(None)
        self._color_map: dict[str, str] = {}
        #: The same by layout part, so each master and theme is read once.
        self._layout_colors: dict[str | None, tuple[ThemeColors, dict[str, str]]] = {}
        #: What else is read once however many slides or layouts name the part: the
        #: relationships of layouts and masters, the themes' colours, the masters'
        #: colour maps, and the names of the layouts.
        self._shared_rels: dict[str, dict[str, dict[str, Any]]] = {}
        self._shared_themes: dict[str | None, ThemeColors] = {}
        self._shared_maps: dict[str | None, dict[str, str]] = {}
        self._layout_names: dict[str | None, str] = {}
        #: Parsed once per read; charts stay unresolved until copied for a slide.
        self._notes_parts: dict[str, str] = {}
        self._chart_parts: dict[str, _Node | None] = {}
        #: One data URI per stored media part, shared by its uses.
        self._media_parts: dict[str, str | None] = {}
        #: What this read keeps to: :mod:`dark_slide.limits`.
        self._limits = limits_from(None)
        #: What is left of ``maxCodeCharacters`` and ``maxBlankChartPoints``.
        self._budget = {"code": 0, "points": 0}
        #: The groups around the element being read, outermost first.
        self._groups: list[dict[str, Any]] = []
        #: The mono typeface this deck was written with, read back from the
        #: theme's ``<a:extLst>``. Empty when the package does not record one —
        #: anything not written by a current DarkSlide — in which case the name
        #: sniff below is the only signal available.
        self._mono_typeface = ""
        self._parts: dict[str, bytes] = {}
        #: The same parts; one that is parsed comes from here, which checks it.
        self._archive: SourceArchive | None = None
        #: The slide size from ``<p:sldSz>``, so geometry comes back as fractions
        #: of THIS slide. Every conversion used to assume 16:9 at 10in, which read
        #: a 4:3 deck's positions back wrong.
        self._slide_width_emu = Emu.DEFAULT_SLIDE_WIDTH
        self._slide_height_emu = Emu.DEFAULT_SLIDE_HEIGHT
        #: The 1-based number of the slide being parsed, and how many fallback
        #: ids have been minted for it. Together they replace a
        #: ``random.randint()`` fallback for elements whose ``<p:cNvPr>``
        #: carries no ``name``. Numbering PER SLIDE is deliberate: inserting one
        #: shape into slide 1 then shifts only slide 1's ids instead of
        #: renumbering every element after it, which would turn a one-element
        #: edit into a whole-deck diff — the same failure the clock id caused,
        #: reached by an edit rather than by time.
        self._slide_number = 0
        self._slide_fallback_ids = 0

    def read(
        self, data: bytes | bytearray | str | os.PathLike[str], options: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Read from bytes OR a filesystem path.

        PHP's ``read`` takes a path and the Node port's takes bytes — the two
        engines genuinely diverge here. Rather than pick a side and make the
        other's caller wrong, this accepts both.
        """
        if isinstance(data, (bytes, bytearray)):
            return self.from_bytes(bytes(data), options)
        return self.from_bytes(read_bounded(os.fspath(data), limits_from(options)["maxArchiveBytes"]), options)

    def from_bytes(self, data: bytes, options: dict[str, Any] | None = None) -> dict[str, Any]:
        self._limits = limits_from(options)
        # Everything this read returns is derived from these bytes, here or
        # below. The counters start over on every call because one reader
        # instance may be handed a second file.
        self._slide_number = 0
        self._slide_fallback_ids = 0
        self._budget = {"code": self._limits["maxCodeCharacters"], "points": self._limits["maxBlankChartPoints"]}
        for known in (self._layout_colors, self._shared_rels, self._shared_themes, self._shared_maps, self._layout_names, self._notes_parts, self._chart_parts, self._media_parts):
            known.clear()  # type: ignore[attr-defined]

        # The bounded archive guard (PHP / Node SourceArchive): bombs, unsafe
        # names, forged sizes and corrupt records are refused with
        # ArchiveRefused (a ValueError, as a damaged zip always was here) before
        # any part is parsed. `zipfile` had none of these limits.
        archive = SourceArchive.open(bytes(data), archive_limits(self._limits))
        # Classified next: a .potm or a cross-family declaration is refused
        # before any part is parsed.
        source_kind = office_template.kind(archive)
        self._parts = {name: archive.raw(name) or b"" for name in archive.names()}
        self._archive = archive
        try:
            deck = self._extract()
            # Stamped HERE rather than inside _extract() because _extract() has early
            # returns for a malformed package, and an id that some return paths skip
            # is worse than one that is wrong.
            deck["id"] = "imported-" + self._content_digest(deck)
            # After the digest, deliberately: a .potx and its .pptx twin hold the
            # same content and so read to the same id. sourceKind says what the
            # PACKAGE was declared as, which is not content.
            if source_kind == office_template.TEMPLATE:
                deck["sourceKind"] = office_template.TEMPLATE
            return deck
        finally:
            self._notes_parts.clear()
            self._chart_parts.clear()
            self._media_parts.clear()

    def _content_digest(self, deck: dict[str, Any]) -> str:
        """The deck id: CRC-32 over a canonical encoding of the DECK.

        Eight lowercase hex digits. Not of the package — see the module note.

        ``id`` is removed first, because it is the value being computed. Nothing
        else is removed: every other field is either read out of the file or
        derived deterministically from it (``imported-slide-N``, and an
        element's positional fallback id), so all of it is content.
        """
        content = {key: value for key, value in deck.items() if key != "id"}

        crc = 0

        def feed(chunk: bytes) -> None:
            nonlocal crc
            crc = zlib.crc32(chunk, crc)

        _canonicalize(content, feed)

        return format(crc & 0xFFFFFFFF, "08x")

    # ── Extraction ────────────────────────────────────────────────────────

    def _read_mono_typeface(self) -> str:
        """The mono typeface recorded in ``theme1.xml``'s ``<a:extLst>``, or ``""``.

        Deliberately a regex rather than a parse: this runs before the deck is
        built, the element is one attribute deep, and a theme part that does not
        carry the extension is the common case rather than an error.
        """
        xml = self._readable_text("ppt/theme/theme1.xml")
        if xml is None:
            return ""

        return unescape(raw_attribute(xml, "ds:monoFont", "typeface") or "")

    def _get_part(self, name: str, again: bool = False) -> bytes | None:
        return None if self._archive is None else self._archive.read(name, again)

    def _readable_text(self, name: str) -> str | None:
        """A part read with patterns rather than parsed, which the gate still has to pass."""
        payload = self._get_part(name)
        if payload is None or is_refused(payload):
            return None
        return payload.decode("utf-8", "replace")

    def _extract(self) -> dict[str, Any]:
        title = self._read_core_text("title")
        deck: dict[str, Any] = {
            # Filled in by from_bytes() once the deck is complete — the digest
            # is over the content, so it cannot exist before the content does.
            # Declared first so the returned key order is unchanged.
            "id": "",
            "title": "Imported" if title is None else title,
            "theme": {"name": "imported"},
            "slides": [],
        }

        self._mono_typeface = self._read_mono_typeface()
        deck["theme"].update(self._read_theme())
        self._read_slide_size()
        # 16:9 is the default and says nothing, whatever its size: the writer's
        # slide is 10in wide. Any other shape is part of the deck and comes back
        # as its aspect ratio.
        if self._written_height() != Emu.DEFAULT_SLIDE_HEIGHT:
            # Always a float, as PHP returns it: a 2:1 slide reads back as 2.0.
            deck["theme"]["aspectRatio"] = self._slide_width_emu / self._slide_height_emu

        presentation_rels = self._get_part("ppt/_rels/presentation.xml.rels")
        if presentation_rels is None:
            return deck

        for i, slide_part in enumerate(self._slide_parts(presentation_rels)):
            slide_xml = self._get_part(slide_part)
            if slide_xml is None:
                continue
            folder = _dirname(slide_part)
            slide_rels = self._get_part(folder + "/_rels/" + _basename(slide_part) + ".rels") or b""
            notes = self._read_notes_for(slide_rels, folder)
            self._current_slide_rels = self._parse_rels(slide_rels, folder)
            self._slide_number = i + 1
            self._slide_fallback_ids = 0

            self._theme_colors, self._color_map = self._colors_of_layout()

            slide = self._parse_slide(slide_xml, f"imported-slide-{i + 1}", notes)
            slide["layout"] = self._layout_name()
            deck["slides"].append(slide)

        # Each only when the file has it. "Dark Slide" is what the writer says
        # when a deck names no author.
        metadata: dict[str, Any] = {}
        author = self._read_core_text("creator") or ""
        if author not in ("", "Dark Slide"):
            metadata["author"] = author
        embedded_fonts = self._read_embedded_fonts()
        if embedded_fonts:
            metadata["embeddedFonts"] = embedded_fonts
        if metadata:
            deck["metadata"] = metadata

        return deck

    def _read_slide_size(self) -> None:
        self._slide_width_emu = Emu.DEFAULT_SLIDE_WIDTH
        self._slide_height_emu = Emu.DEFAULT_SLIDE_HEIGHT

        xml = self._readable_text("ppt/presentation.xml")
        tag = raw_tag(xml, "p:sldSz") if xml is not None else None
        if tag is None:
            return
        cx = re.search(r'\bcx="(\d+)"', tag)
        if cx is not None and int(cx.group(1)) > 0:
            self._slide_width_emu = int(cx.group(1))
        cy = re.search(r'\bcy="(\d+)"', tag)
        if cy is not None and int(cy.group(1)) > 0:
            self._slide_height_emu = int(cy.group(1))

    def _frac_x(self, emu: int) -> float:
        return Emu.to_frac_x(emu, self._slide_width_emu)

    def _frac_y(self, emu: int) -> float:
        return Emu.to_frac_y(emu, self._slide_height_emu)

    def _read_embedded_fonts(self) -> list[dict[str, Any]]:
        """The typefaces the file embeds and which of the four variants each
        carries. Names and variants only, never the font bytes: a reader's output
        is a deck, and a deck is agent-facing JSON."""
        xml = self._readable_text("ppt/presentation.xml")
        listing = raw_between(xml or "", "<p:embeddedFontLst>", "</p:embeddedFontLst>")

        fonts: list[dict[str, Any]] = []
        for entry in raw_between(listing[0] if listing else "", "<p:embeddedFont>", "</p:embeddedFont>"):
            face = raw_attribute(entry, "p:font", "typeface")
            if face is None:
                continue
            fonts.append({
                "typeface": unescape(face),
                "variants": re.findall(r"<p:(regular|bold|italic|boldItalic)\b", entry),
            })

        return fonts

    def _parse_rels(self, rels_xml: bytes, folder: str) -> dict[str, dict[str, Any]]:
        """A part's rels by rId; ``target`` is resolved from its folder, ``raw`` is as written."""
        if rels_xml == b"":
            return {}
        root = _parse_xml(rels_xml)
        if root is None:
            return {}

        rels: dict[str, dict[str, Any]] = {}
        for r in _descendants(root, "Relationship"):
            rels[_at(r, "Id") or ""] = {
                "type": _at(r, "Type") or "",
                "target": self._resolve_rel_target(folder, _at(r, "Target") or ""),
                "raw": _at(r, "Target") or "",
                "external": _at(r, "TargetMode") == "External",
            }
        return rels

    def _resolve_rel_target(self, base_dir: str, target: str) -> str:
        if target.startswith("/"):
            return target.lstrip("/")
        stack = base_dir.split("/")
        for segment in target.split("/"):
            if segment == "..":
                if stack:
                    stack.pop()
            elif segment not in (".", ""):
                stack.append(segment)
        return "/".join(stack)

    def _slide_parts(self, rels_xml: bytes) -> list[str]:
        """The parts of the slides, in the order the deck shows them.

        One it does not list is not shown, and one listed twice is one slide. A
        file that lists none has them in the order its relationships name them.
        """
        rels = {key: rel for key, rel in self._parse_rels(rels_xml, "ppt").items() if rel["type"].endswith("/slide")}
        listing = _el(self._tree("ppt/presentation.xml"), "sldIdLst")
        listed = [
            rels.get(_attr(slide, ":id"), {}).get("target")
            for slide in (listing.children if listing is not None else [])
            if slide.name == "sldId"
        ]
        parts = listed or [rel["target"] for rel in rels.values()]
        return list(dict.fromkeys(part for part in parts if part is not None))

    def _read_core_text(self, name: str) -> str | None:
        """A Dublin Core property of the package, or None when it is not stated."""
        xml = self._get_part("docProps/core.xml")
        if xml is None:
            return None
        root = _parse_xml(xml)
        if root is None:
            return None
        prop = _descendant(root, name)
        return _deep_text(prop) if prop is not None else None

    def _layout_name(self) -> str:
        """The layout a slide was written with: one of ours, by the name and the
        type the writer gave it.

        Any other is ``blank``, because a layout of another program places things,
        and ours do not. Mirrors PHP ``PptxReader::layoutName``.
        """
        layout = _related(self._current_slide_rels, "/slideLayout")
        if layout not in self._layout_names:
            root = self._tree(layout)
            name, kind = _LAYOUTS.get(_attr(_el(root, "cSld"), "name"), ("blank", ""))
            self._layout_names[layout] = name if kind == _attr(root, "type") else "blank"
        return self._layout_names[layout]

    def _colors_of_layout(self) -> tuple[ThemeColors, dict[str, str]]:
        """What colour names mean on a slide with the current one's layout.

        The colours of its master's theme, and the master's colour map unless the
        layout has its own.
        """
        layout = _related(self._current_slide_rels, "/slideLayout")
        if layout not in self._layout_colors:
            master = _related(self._rels_of(layout), "/slideMaster")
            theme = _related(self._rels_of(master), "/theme")
            own = _map_override(self._tree(layout))
            if theme not in self._shared_themes:
                self._shared_themes[theme] = ThemeColors(self._tree(theme))
            if own is None and master not in self._shared_maps:
                self._shared_maps[master] = color_map(_el(self._tree(master), "clrMap"))
            self._layout_colors[layout] = (self._shared_themes[theme], color_map(own) if own is not None else self._shared_maps[master])
        return self._layout_colors[layout]

    def _rels_of(self, part: str | None) -> dict[str, dict[str, Any]]:
        if part is None:
            return {}
        if part not in self._shared_rels:
            folder = _dirname(part)
            self._shared_rels[part] = self._parse_rels(self._get_part(folder + "/_rels/" + _basename(part) + ".rels") or b"", folder)
        return self._shared_rels[part]

    def _tree(self, part: str | None) -> _Node | None:
        xml = self._get_part(part) if part is not None else None
        return _parse_xml(xml) if xml is not None else None

    def _link(self, node: _Node) -> str | None:
        """Where a whole element links to, or None.

        Only a target outside the file, and only what ``is_allowed_link`` allows:
        the file is untrusted, and a deck's ``href`` ends up in a page. A jump
        inside the deck has no field to go in. Mirrors PHP ``PptxReader::link``.

        (A refused link would go on a future list of what a read left out.)
        """
        click = _el(_descendant(node, "cNvPr"), "hlinkClick")
        rel = self._current_slide_rels.get(_attr(click, "id")) if click is not None else None
        if rel is None or not rel["external"] or not rel["type"].endswith("/hyperlink"):
            return None
        href: str = rel["raw"]
        return href if is_allowed_link(href, self._limits["maxLinkLength"]) else None

    def _read_notes_for(self, slide_rels_xml: bytes, folder: str) -> str | None:
        if slide_rels_xml == b"":
            return None
        root = _parse_xml(slide_rels_xml)
        if root is None:
            return None
        for r in _descendants(root, "Relationship"):
            if (_at(r, "Type") or "").endswith("/notesSlide"):
                target = self._resolve_rel_target(folder, _at(r, "Target") or "")
                # Charge each reference even when the parsed content is already known.
                notes_xml = self._get_part(target, again=True)
                if notes_xml is None:
                    return None
                if target not in self._notes_parts:
                    self._notes_parts[target] = self._parse_notes_text(notes_xml)
                return self._notes_parts[target]
        return None

    def _parse_notes_text(self, xml: bytes) -> str:
        """The words of a notes page, a line for each of its paragraphs and breaks.

        Its number, header, footer and date belong to the page, not to the notes.
        """
        root = _parse_xml(xml)
        boxes = [
            body_text(_el(sp, "txBody"))
            for sp in (_descendants(root, "sp") if root is not None else [])
            if _attr(_el(_el(_el(sp, "nvSpPr"), "nvPr"), "ph"), "type") not in ("sldNum", "hdr", "ftr", "dt")
        ]
        return "\n".join(words for words in boxes if words != "")

    def _parse_slide(self, xml: bytes, slide_id: str, notes: str | None) -> dict[str, Any]:
        slide: dict[str, Any] = {"id": slide_id, "layout": "blank", "elements": []}
        if notes is not None and notes != "":
            slide["notes"] = notes

        root = _parse_xml(xml)
        if root is None:
            return slide

        # Colours and lengths are made plain first, in the parsed slide itself, so
        # nothing below has to know what a theme or a slide's width is.
        own = _map_override(root)
        if own is not None:
            self._color_map = color_map(own)
        self._theme_colors.resolve(root, self._color_map)
        scale_lengths(root, self._slide_width_emu)

        background = self._parse_background(root)
        if background is not None:
            slide["background"] = background

        self._groups = []
        tree = _el(_el(root, "cSld"), "spTree")
        if tree is not None:
            slide["elements"] = _with_animations(self._read_tree(tree), root, self._limits["maxAnimationDepth"])
        transition = read_transition(root)
        if transition is not None:
            slide["transition"] = transition

        return slide

    def _read_tree(self, tree: _Node) -> list[dict[str, Any]]:
        """The elements of a shape tree, in the order the file lists them.

        That is the order they are painted in: the first is at the back. All the
        kinds are walked together; reading one kind after another put every
        picture on top of every shape. Mirrors PHP ``PptxReader::readTree``.

        A group's members are read in its place. Where the file offers
        alternatives, the first one that gives an element is used and the rest
        are not, because they are the same thing drawn again.

        Passed over: connectors, ink, and groups nested deeper than
        ``maxGroupDepth``.
        """
        elements: list[dict[str, Any]] = []
        for node in tree.children:
            if node.name == "grpSp":
                if len(self._groups) < self._limits["maxGroupDepth"]:
                    self._groups.append(_group_space(node))
                    elements.extend(self._read_tree(node))
                    self._groups.pop()
            elif node.name == "AlternateContent":
                for branch in node.children:
                    if branch.name not in ("Choice", "Fallback"):
                        continue
                    read = self._read_tree(branch)
                    if read:
                        elements.extend(read)
                        break
            else:
                element = None
                if node.name == "sp":
                    element = self._parse_shape(node)
                elif node.name == "pic":
                    element = self._parse_pic(node)
                elif node.name == "graphicFrame":
                    element = self._parse_graphic_frame(node)
                if element is not None:
                    href = self._link(node)
                    if href is not None:
                        element["href"] = href
                    element[_SHAPE_ID] = _at(_descendant(node, "cNvPr"), "id") or ""
                    tx_body = _el(node, "txBody")
                    element[_PARAGRAPHS] = sum(c.name == "p" for c in tx_body.children) if tx_body is not None else 0
                    elements.append(element)
        return elements

    def _box_of(self, xfrm: _Node | None) -> dict[str, int] | None:
        """An element's box on the slide, with every group around it applied, or
        ``None`` when the element does not state one (it inherits it from a layout)."""
        offset = _el(xfrm, "off")
        extent = _el(xfrm, "ext")
        if offset is None or extent is None:
            return None
        return place_in_groups(
            {
                "x": _to_int(_at(offset, "x")),
                "y": _to_int(_at(offset, "y")),
                "cx": _to_int(_at(extent, "cx")),
                "cy": _to_int(_at(extent, "cy")),
                "rot": _angle(xfrm),
            },
            self._groups,
        )

    def _geometry(self, box: dict[str, int]) -> dict[str, float]:
        out = {
            "x": self._frac_x(box["x"]),
            "y": self._frac_y(box["y"]),
            "w": self._frac_x(box["cx"]),
            "h": self._frac_y(box["cy"]),
        }
        if box["rot"] != 0:
            out["rotation"] = simplest(box["rot"], 60000, 5, lambda deg: int(Emu.php_round(deg * 60000)), box["rot"])
        return out

    def _parse_background(self, root: _Node) -> dict[str, Any] | None:
        bg_pr: _Node | None = None
        for bg in _descendants(root, "bg"):
            inner = _el(bg, "bgPr")
            if inner is not None:
                bg_pr = inner
                break
        if bg_pr is None:
            return None

        solid = _color(_el(bg_pr, "solidFill"))
        if solid is not None:
            return {"color": solid}

        grad = _descendant(bg_pr, "gradFill")
        if grad is not None:
            css = self._grad_fill_to_css(grad)
            if css is not None:
                return {"gradient": css}

        blip_fill = _descendant(bg_pr, "blipFill")
        blip = _descendant(blip_fill, "blip") if blip_fill is not None else None
        if blip is not None:
            rid = _at(blip, "embed") or ""
            if rid != "" and rid in self._current_slide_rels:
                data_uri = self._read_media_as_data_uri(self._current_slide_rels[rid]["target"])
                if data_uri is not None:
                    return {"image": data_uri}

        return None

    def _grad_fill_to_css(self, grad: _Node) -> str | None:
        stops = _descendants(grad, "gs")
        if not stops:
            return None

        stop_strings: list[str] = []
        for stop in stops:
            color = _descendant(stop, "srgbClr")
            if color is None:
                continue
            hex_value = _at(color, "val") or ""
            if hex_value == "":
                continue
            stop_strings.append("#" + hex_value.lower() + " " + _thousandths(_to_int(_at(stop, "pos"))) + "%")
        if not stop_strings:
            return None

        lin = _descendant(grad, "lin")
        angle = "180"  # CSS default: top to bottom
        if lin is not None:
            # 60000ths from east; a quarter turn makes it from north.
            angle = _thousandths(((_angle(lin, "ang") + 5400000) % 21600000 + 30) // 60)

        return "linear-gradient(" + angle + "deg, " + ", ".join(stop_strings) + ")"

    def _read_media_as_data_uri(self, archive_path: str) -> str | None:
        if archive_path in self._media_parts:
            return self._media_parts[archive_path]
        part = None if self._archive is None else self._archive.raw(archive_path)
        if part is None:
            self._media_parts[archive_path] = None
            return None
        mime = self._guess_mime_from_archive_path(archive_path)
        value = "data:" + mime + ";base64," + base64.b64encode(part).decode("ascii")
        self._media_parts[archive_path] = value
        return value

    def _guess_mime_from_archive_path(self, path: str) -> str:
        return {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "gif": "image/gif",
            "svg": "image/svg+xml",
            "webp": "image/webp",
        }.get(_extension(path), "application/octet-stream")

    # ── Elements ──────────────────────────────────────────────────────────

    def _element_id(self, c_nv_pr: _Node | None, prefix: str = "imported-") -> str:
        """The name the file gives an element, or one from its place in the file.

        An empty name is no name: a deck's ids must say something.
        """
        return _attr(c_nv_pr, "name") or self._next_fallback_id(prefix)

    def _next_fallback_id(self, prefix: str = "imported-") -> str:
        """An id for an element whose ``<p:cNvPr>`` carries no ``name``.

        Its position in the file, as ``imported-<slide>-<nth>``. Asked for only
        when the name is genuinely absent, so the numbering stays tied to the
        file rather than to how many elements were parsed.
        """
        self._slide_fallback_ids += 1

        return f"{prefix}{self._slide_number}-{self._slide_fallback_ids}"

    def _parse_shape(self, sp: _Node) -> dict[str, Any] | None:
        box = self._box_of(_descendant(sp, "xfrm"))
        if box is None:
            return None

        c_nv_pr = _descendant(sp, "cNvPr")
        base: dict[str, Any] = {
            "id": self._element_id(c_nv_pr),
            **self._geometry(box),
        }

        sp_pr = _el(sp, "spPr")
        body = _el(sp, "txBody")
        nv_sp_pr = _el(sp, "nvSpPr")
        is_text_box = _attr(_el(nv_sp_pr, "cNvSpPr"), "txBox") in ("1", "true")
        # The box as the writer will write it, on its 10 inch slide: a corner
        # radius and an accent bar are shares of these.
        width = Emu.from_frac_x(base["w"])
        height = Emu.from_frac_y(base["h"], self._written_height())

        code = read_code(sp, sp_pr, body, self._mono_typeface, self._budget, self._limits) if is_text_box else None
        if code is not None:
            return {**base, "type": "code", **code}

        kind = _SHAPES.get(_attr(_el(sp_pr, "prstGeom"), "prst"))
        paint = self._shape_paint(sp_pr)
        radius = box_radius(sp_pr, width, height)
        shape: dict[str, Any] | None = None
        if kind is not None:
            # A fill that cannot be read is none: without one the writer would add its own tint.
            shape = {"type": "shape", "shape": kind, "fill": "transparent", **paint}
            if radius is not None:
                shape["radius"] = radius

        text = read_text(body, self._mono_typeface)
        if text is None or (text["empty"] and not is_text_box):
            return None if shape is None else {**base, **shape}
        words = {"content": text["content"], "format": text["format"]}

        # A shape with a label, when the file states all of the shape: that it is
        # not a text box, its outline and its paint. One that takes its paint from
        # the theme, or has none, or fills a placeholder, reads as its words.
        if (
            shape is not None
            and not is_text_box
            and "fill" in paint
            and "stroke" in paint
            and (paint["fill"], paint["stroke"]) != ("transparent", "transparent")
            and (kind not in ("rect", "rounded-rect") or _el(sp, "style") is None)
            and _el(_el(nv_sp_pr, "nvPr"), "ph") is None
        ):
            # A label is centred unless it says otherwise, so it always says.
            label = {"align": "left", "verticalAlign": "top", **text["style"]}
            padding = box_padding(_el(body, "bodyPr"))
            if padding is not None:
                label["padding"] = padding
            return {**base, **shape, **words, "style": label}

        style = {**text["style"], **box_style(sp_pr, _el(body, "bodyPr"), width, height)}
        return {**base, "type": "text", **words, **({"style": style} if style else {})}

    def _written_height(self) -> int:
        """The height the writer gives a slide of this one's proportions."""
        return DesignUnits.slide_height_emu({"aspectRatio": self._slide_width_emu / self._slide_height_emu})

    def _read_theme(self) -> dict[str, Any]:
        """The theme's colours and fonts, in the deck's own keys. Mirrors PHP
        ``PptxReader::readTheme``: background = lt1, text = dk1, accent =
        accent1, muted = dk2, surface = lt2; heading = major font, body = minor
        font; mono only when NAMED (the writer's Consolas default is not
        reported, so a read stays a fixed point of write-then-read)."""
        xml = self._get_part("ppt/theme/theme1.xml")
        root = _parse_xml(xml) if xml is not None else None
        if root is None:
            return {}

        clr_scheme = _descendant(root, "clrScheme")
        colors: dict[str, str] = {}
        for key, slot in (("background", "lt1"), ("text", "dk1"), ("accent", "accent1"), ("muted", "dk2"), ("surface", "lt2")):
            node = _el(clr_scheme, slot)
            hex_value = _scheme_hex(node) if node is not None else None
            if hex_value is not None:
                colors[key] = "#" + hex_value

        font_scheme = _descendant(root, "fontScheme")
        fonts: dict[str, str] = {}
        for key, slot in (("heading", "majorFont"), ("body", "minorFont")):
            face = _at(_el(_el(font_scheme, slot), "latin"), "typeface") or ""
            if face != "":
                fonts[key] = face
        if self._mono_typeface != "" and self._mono_typeface != "Consolas":
            fonts["mono"] = self._mono_typeface

        out: dict[str, Any] = {}
        if colors:
            out["colors"] = colors
        if fonts:
            out["fonts"] = fonts
        return out

    def _shape_paint(self, sp_pr: _Node | None) -> dict[str, Any]:
        """A shape's fill and outline. Mirrors PHP ``PptxReader::shapePaint``:
        ``noFill`` is stated as ``transparent``, because an absent ``fill``
        writes the default tint and an absent ``stroke`` the theme accent."""
        out: dict[str, Any] = {}
        fill = _fill_color(sp_pr)
        if _el(sp_pr, "noFill") is not None:
            out["fill"] = "transparent"
        elif fill is not None:
            out["fill"] = fill

        ln = _el(sp_pr, "ln")
        stroke = _color(_el(ln, "solidFill"))
        if _el(ln, "noFill") is not None:
            out["stroke"] = "transparent"
        elif stroke is not None:
            out["stroke"] = stroke
            w = _number(ln, "w")
            if w is not None:
                out["strokeWidth"] = from_emu(w)
            if _attr(_el(ln, "prstDash"), "val") not in ("", "solid"):
                out["dashed"] = True
        return out

    def _parse_pic(self, pic: _Node) -> dict[str, Any] | None:
        box = self._box_of(_descendant(pic, "xfrm"))
        if box is None:
            return None

        src = ""
        size: tuple[int, int] | None = None
        blip = _descendant(pic, "blip")
        if blip is not None:
            rid = _at(blip, "embed") or ""
            if rid != "" and rid in self._current_slide_rels:
                target = self._current_slide_rels[rid]["target"]
                data_uri = self._read_media_as_data_uri(target)
                if data_uri is not None:
                    src = data_uri
                    size = image_size(self._parts[target])
        alt = _at(_el(_el(pic, "nvPicPr"), "cNvPr"), "descr") or ""

        c_nv_pr = _descendant(pic, "cNvPr")

        return {
            "id": self._element_id(c_nv_pr),
            "type": "image",
            **self._geometry(box),
            "src": src,
            **_picture_fit(_el(_el(pic, "blipFill"), "srcRect"), box, size),
            **({"alt": alt} if alt != "" else {}),
        }

    def _parse_graphic_frame(self, gf: _Node) -> dict[str, Any] | None:
        box = self._box_of(_descendant(gf, "xfrm"))
        if box is None:
            return None

        tbl = _descendant(gf, "tbl")
        if tbl is None:
            # A chart is read back as its ECharts option; a diagram or an OLE
            # object is recognised as something, modelled as nothing.
            return self._parse_chart_frame(gf, box)

        table = read_table(tbl)
        if table is None:
            return None

        c_nv_pr = _descendant(gf, "cNvPr")

        return {
            "id": self._element_id(c_nv_pr, "imported-table-"),
            "type": "table",
            **self._geometry(box),
            **table,
        }

    def _parse_chart_frame(self, gf: _Node, box: dict[str, int]) -> dict[str, Any] | None:
        # A native chart, back as the ECharts option that writes it. Mirrors PHP
        # PptxReader::parseChartFrame step for step.
        ref = _descendant(gf, "chart")
        rid = (_at(ref, "id") or "") if ref is not None else ""
        target = self._current_slide_rels.get(rid, {}).get("target")
        xml = self._get_part(target, again=True) if target is not None else None
        if xml is not None and target not in self._chart_parts:
            self._chart_parts[target] = _parse_xml(xml)
        pristine = self._chart_parts.get(target) if target is not None else None
        root = _copy_tree(pristine) if pristine is not None else None
        if root is None:
            return None

        own = _el(root, "clrMapOvr")
        self._theme_colors.resolve(root, self._color_map if own is None else color_map(own))

        chart_el = root if root.name == "chart" else _descendant(root, "chart")
        plot_area = _descendant(root, "plotArea")
        plot = None
        tag = ""
        for candidate in ("barChart", "lineChart", "areaChart", "pieChart", "scatterChart"):
            plot = _el(plot_area, candidate)
            if plot is not None:
                tag = candidate
                break
        if plot is None:
            return None
        chart_type = {"barChart": "bar", "pieChart": "pie", "scatterChart": "scatter"}.get(tag, "line")

        categories: list[str] = []
        category_sizes: dict[int, int] = {}
        series: list[dict[str, Any]] = []
        palette: list[str] = []
        for ser in [c for c in plot.children if c.name == "ser"]:
            if not categories and chart_type != "scatter":
                categories = _chart_points(ser, "cat", self._budget)
            one: dict[str, Any] = {"type": chart_type}
            name = _descendant(_el(ser, "tx"), "v")
            if name is not None:
                one["name"] = _deep_text(name)
            sp_pr = _el(ser, "spPr")
            line_color = _attr(_el(_el(_el(sp_pr, "ln"), "solidFill"), "srgbClr"), "val")
            color_val = _attr(_el(_el(sp_pr, "solidFill"), "srgbClr"), "val")
            if tag in ("lineChart", "areaChart"):
                color_val = color_val or line_color
            elif tag == "pieChart":
                color_val = ""
            elif tag == "scatterChart":
                color_val = _attr(_el(_el(_el(_el(ser, "marker"), "spPr"), "solidFill"), "srgbClr"), "val")
            color_val = color_val.upper()
            if _HEX6.match(color_val):
                # A scatter's colours are the option's palette, not the series'.
                if chart_type == "scatter":
                    palette.append("#" + color_val)
                else:
                    one["itemStyle"] = {"color": "#" + color_val}
            if tag == "areaChart":
                one["areaStyle"] = {}
            if _at(_el(ser, "smooth"), "val") == "1":
                one["smooth"] = True
            if _at(_el(_el(ser, "dLbls"), "showVal"), "val") == "1":
                one["label"] = {"show": True}

            if chart_type == "scatter":
                xs = _chart_points(ser, "xVal", self._budget)
                ys = _chart_points(ser, "yVal", self._budget)
                data: list[Any] = [[php_float(x), php_float(ys[i] if i < len(ys) else "0")] for i, x in enumerate(xs)]
            else:
                point_colors: dict[int, str] = {}
                for d_pt in [c for c in ser.children if c.name == "dPt"]:
                    idx = _at(_el(d_pt, "idx"), "val") or ""
                    clr = (_at(_descendant(d_pt, "srgbClr"), "val") or "").upper()
                    if _DIGITS.match(idx) and _HEX6.match(clr):
                        point_colors[int(idx)] = "#" + clr
                data = []
                values = _chart_points(ser, "val", self._budget)
                if chart_type == "pie":
                    needed = 0
                    for i in range(len(values)):
                        if i not in category_sizes:
                            category_sizes[i] = len((categories[i] if i < len(categories) else "").encode("utf-8"))
                        needed += category_sizes[i]
                    cat = _el(ser, "cat")
                    stored = len(_deep_text(cat).encode("utf-8")) if cat is not None else 0
                    if self._archive is not None:
                        self._archive.repeat_bytes(max(0, needed - stored))
                for i, v in enumerate(values):
                    value = php_float(v)
                    own = point_colors.get(i)
                    if chart_type == "pie":
                        point: dict[str, Any] = {"name": categories[i] if i < len(categories) else "", "value": value}
                        if own is not None:
                            point["itemStyle"] = {"color": own}
                        data.append(point)
                    elif own is not None:
                        data.append({"value": value, "itemStyle": {"color": own}})
                    else:
                        data.append(value)
            one["data"] = data
            series.append(one)
        if not series:
            return None

        option: dict[str, Any] = {}
        title_el = _el(chart_el, "title")
        title = "".join(_deep_text(t) for t in _descendants(title_el, "t")) if title_el is not None else ""
        if title != "":
            option["title"] = {"text": title}
        if _el(chart_el, "legend") is not None:
            option["legend"] = {}
        if chart_type == "scatter":
            option["xAxis"] = {"type": "value"}
            option["yAxis"] = {"type": "value"}
        elif chart_type != "pie":
            option["xAxis"] = {"type": "category", "data": categories}
            option["yAxis"] = {"type": "value"}
        option["series"] = series
        if palette and len(palette) == len(series):
            option["color"] = palette

        c_nv_pr = _descendant(gf, "cNvPr")
        return {
            "id": self._element_id(c_nv_pr, "imported-chart-"),
            "type": "chart",
            **self._geometry(box),
            "option": option,
        }


_DIGITS = re.compile(r"[0-9]+\Z")
_HEX6 = re.compile(r"[0-9A-F]{6}\Z")


def _chart_points(ser: _Node, host: str, budget: dict[str, int]) -> list[str]:
    """A series' cached points under its host child (cat, val, xVal, yVal), in
    index order; an index with no point is ``""``.

    The count is the file's own claim, so only so many are filled in on its word.
    Mirrors PHP ``chartPoints``.
    """
    h = _el(ser, host)
    points = _descendants(h, "pt")
    count = max(0, min(_to_int(_at(_descendant(h, "ptCount"), "val")), len(points) + budget["points"]))
    budget["points"] -= max(0, count - len(points))
    out = [""] * count
    for pt in points:
        idx = _to_int(_at(pt, "idx"))
        if 0 <= idx < count:
            v = _el(pt, "v")
            out[idx] = _deep_text(v) if v is not None else ""
    return out


def _scheme_hex(slot: _Node) -> str | None:
    """A colour slot's sRGB value (or a system colour's last-known one), upper-case, or None."""
    srgb = _el(slot, "srgbClr")
    sys_clr = _el(slot, "sysClr")
    if srgb is not None:
        val = _at(srgb, "val") or ""
    elif sys_clr is not None:
        val = _at(sys_clr, "lastClr") or ""
    else:
        val = ""
    val = val.upper()
    return val if _HEX6.match(val) else None
