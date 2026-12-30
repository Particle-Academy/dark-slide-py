"""A table, read as the cell model that writes it.

The inverse of :mod:`dark_slide.table.table_resolver`: what the body cells share
becomes the table's ``style``, the header row's look becomes ``style.header``, the
band on every second body row becomes ``style.stripe``, and a cell carries only
what it does differently. Mirrors PHP ``Reader\\TableReader`` step for step.

Text colour and size, and the fill of the band, are always stated. The rest
(insets, borders, vertical alignment, row heights, underline, letter spacing,
capitals) is stated only where it is not what the writer does by itself, so a
plain table stays as short as it was written.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .drawing import attr, color, number, opaque
from .nodes import Node, deep_text, el
from .pixels import from_emu, from_hundredths
from .text_body import ALIGNMENTS
from .text_box import DEFAULT_INSETS, differing_sides

__all__ = ["read_table"]

_SIDES = (("left", "lnL"), ("right", "lnR"), ("top", "lnT"), ("bottom", "lnB"))

#: What the writer draws when nothing is said: 0.75pt.
_DEFAULT_BORDER = {"width": 2, "color": "#D9DEE4"}

#: Row heights the writer uses when nothing is said: 40pt and 30pt.
_HEADER_HEIGHT = 508000
_BODY_HEIGHT = 381000

#: Cell properties that are stated only when they differ from these.
_DEFAULTS: dict[str, Any] = {"underline": False, "letterSpacing": 0, "caps": "none", "anchor": "middle"}

#: A border is a dict, or False for no line, or None when the file does not say.
_Lines = dict[str, dict[str, Any]]


def read_table(tbl: Node) -> dict[str, Any] | None:
    trs = [c for c in tbl.children if c.name == "tr"]
    if not trs:
        return None
    grid = [[_cell(tc) for tc in tr.children if tc.name == "tc"] for tr in trs]
    heights = [number(tr, "h") for tr in trs]

    # Whether row 0 is a header is DECLARED, not assumed. `a:tblPr/@firstRow` is
    # the only thing that says so, and header-less tables are ordinary now, every
    # metadataGrid and kpiBand is one. Assuming a header promoted a row of DATA to
    # column labels and dropped it from the rows, silently losing content on the
    # way back in.
    has_header = attr(el(tbl, "tblPr"), "firstRow") == "1"
    body = grid[1:] if has_header else grid
    heads = grid[0] if has_header else []

    # Column widths come from the grid, as fractions of the table, so a table
    # written with unequal columns reads back with them.
    tbl_grid = el(tbl, "tblGrid")
    widths = [_leading_int(attr(c, "w")) for c in (tbl_grid.children if tbl_grid is not None else []) if c.name == "gridCol"]
    total = sum(widths)
    column_count = max(len(grid[0]), len(widths))

    cells = [cell for row in body for cell in row]
    live = [cell for cell in cells if not cell["covered"]]
    text_color = _modal([c["color"] for c in cells])
    size = _modal([c["fontSize"] for c in cells])
    stripe = _modal([c["fill"] for row in body[1::2] for c in row])

    style: dict[str, Any] = {"stripe": False if stripe is None else {"fill": stripe}}
    if text_color is not None:
        style["color"] = text_color
    if size is not None:
        style["fontSize"] = size

    # What the table says for every cell, the header's included.
    shared: dict[str, Any] = {}
    for key, default in _DEFAULTS.items():
        value = _modal([c[key] for c in live])
        shared[key] = default if value is None else value
        if shared[key] != default:
            style[key] = shared[key]
    insets = _modal([c["insets"] for c in live]) or DEFAULT_INSETS
    if insets != DEFAULT_INSETS:
        style["padding"] = differing_sides(insets)
    plain_lines: _Lines = {side: {"outer": _DEFAULT_BORDER, "inner": _DEFAULT_BORDER} for side, _ in _SIDES}
    lines = _table_lines(body, column_count, not has_header, True)
    spec = None if lines is None or _agrees(lines, plain_lines) else _border_spec(lines)
    if lines is not None and spec is not None:
        style["borders"] = spec
    else:
        lines = plain_lines
    height = _modal(heights[1 if has_header else 0 :])
    height = _BODY_HEIGHT if height is None else height
    if height != _BODY_HEIGHT:
        style["body"] = {"height": from_emu(height, 4)}

    # The first cell with words speaks for the row; an empty one has no look.
    head = next((c for c in heads if c["text"] != ""), heads[0] if heads else None)
    if head is not None:
        header: dict[str, Any] = {"fill": "none" if head["fill"] is None else head["fill"], "bold": head["bold"]}
        if head["color"] is not None:
            header["color"] = head["color"]
        if head["fontSize"] is not None and head["fontSize"] != size:
            header["fontSize"] = head["fontSize"]
        if head["italic"]:
            header["italic"] = True
        if head["fontFamily"] is not None:
            header["fontFamily"] = head["fontFamily"]
        for key, value in shared.items():
            if head[key] is not None and head[key] != value:
                header[key] = head[key]
        if head["insets"] != insets:
            header["padding"] = _own_insets(head["insets"])
        head_lines = _table_lines([heads], column_count, True, not body)
        if head_lines is not None and not _agrees(head_lines, lines):
            spec = _border_spec(head_lines)
            if spec is not None:
                header["borders"] = spec
        if heights[0] is not None and heights[0] != _HEADER_HEIGHT:
            header["height"] = from_emu(heights[0], 4)
        style["header"] = header
    else:
        style["header"] = False

    # Only a column can align one header cell and not the next, and its cells then
    # follow it unless they say otherwise. Column KEYS are made up (`col1`,
    # `col2`): the authored ones are not in the file, only the labels are.
    columns: list[dict[str, Any]] = []
    for i in range(column_count):
        cell = heads[i] if i < len(heads) else None
        column: dict[str, Any] = {"key": f"col{i + 1}", "label": "" if cell is None else cell["text"]}
        if total > 0 and i < len(widths):
            column["width"] = widths[i] / total
        if cell is not None and cell["align"] is not None:
            column["align"] = cell["align"]
        if cell is not None and head is not None and cell["anchor"] != head["anchor"]:
            column["anchor"] = cell["anchor"]
        columns.append(column)

    rows: list[dict[str, Any]] = []
    for r, row in enumerate(body):
        band = stripe if r % 2 == 1 else None
        data: dict[str, Any] = {}
        for i, column in enumerate(columns[: len(row)]):
            cell = row[i]
            if cell["covered"]:
                data[column["key"]] = ""
                continue
            own: dict[str, Any] = {}
            if cell["fill"] != band:
                # A cell with no fill on a banded row has to say so.
                own["fill"] = "none" if cell["fill"] is None else cell["fill"]
            if cell["color"] is not None and cell["color"] != text_color:
                own["color"] = cell["color"]
            for flag in ("bold", "italic"):
                if cell[flag]:
                    own[flag] = True
            if cell["fontSize"] is not None and cell["fontSize"] != size:
                own["fontSize"] = cell["fontSize"]
            if cell["align"] is not None or "align" in column:
                own["align"] = cell["align"] or "left"
            if cell["fontFamily"] is not None:
                own["fontFamily"] = cell["fontFamily"]
            for key, value in {**shared, "anchor": column.get("anchor", shared["anchor"])}.items():
                if cell[key] is not None and cell[key] != value:
                    own[key] = cell[key]
            if cell["insets"] != insets:
                own["padding"] = _own_insets(cell["insets"])
            borders = _own_borders(cell["borders"], lines, {
                "left": i == 0, "right": i == column_count - 1,
                "top": not has_header and r == 0, "bottom": r == len(body) - 1,
            })
            if borders is not None:
                own["borders"] = borders
            # A span reaches no further than the table does.
            for key, room in (("colSpan", column_count - i), ("rowSpan", len(body) - r)):
                if min(cell[key], room) > 1:
                    own[key] = min(cell[key], room)
            data[column["key"]] = {"text": cell["text"], **own} if own else cell["text"]
        tall = heights[r + (1 if has_header else 0)]
        if tall is not None and tall != height:
            data["height"] = from_emu(tall, 4)
        rows.append(data)

    return {"columns": columns, "rows": rows, "style": style}


def _leading_int(value: str) -> int:
    """PHP's ``(int)`` cast: junk is 0."""
    match = re.match(r"\s*[+-]?[0-9]+", value)
    return int(match.group(0)) if match else 0


def _cell(tc: Node) -> dict[str, Any]:
    """One cell's words and look.

    A property its words carry is None when there are no words to carry it; a
    border is None when the file does not state it.
    """
    text = ""
    r_pr: Node | None = None
    end: Node | None = None
    algn: str | None = None
    tx_body = el(tc, "txBody")
    for p in tx_body.children if tx_body is not None else []:
        if p.name != "p":
            continue
        algn = attr(el(p, "pPr"), "algn") if algn is None else algn
        for child in p.children:
            if child.name in ("r", "fld"):
                t = el(child, "t")
                text += deep_text(t) if t is not None else ""
            if child.name == "r":
                r_pr = el(child, "rPr") if r_pr is None else r_pr
            elif child.name == "endParaRPr":
                end = child if end is None else end
    look = end if r_pr is None else r_pr
    words = text != ""
    size = number(look, "sz")
    caps = attr(look, "cap")
    tc_pr = el(tc, "tcPr")

    insets = {}
    for side, name in (("left", "marL"), ("right", "marR"), ("top", "marT"), ("bottom", "marB")):
        value = number(tc_pr, name)
        insets[side] = DEFAULT_INSETS[side] if value is None else value
    col_span = number(tc, "gridSpan")
    row_span = number(tc, "rowSpan")

    return {
        "text": text,
        "covered": attr(tc, "hMerge") in ("1", "true") or attr(tc, "vMerge") in ("1", "true"),
        "colSpan": 1 if col_span is None else col_span,
        "rowSpan": 1 if row_span is None else row_span,
        "fill": color(el(tc_pr, "solidFill")),
        "color": color(el(look, "solidFill")),
        "bold": attr(look, "b") == "1",
        "italic": attr(look, "i") == "1",
        "fontSize": None if size is None else from_hundredths(size),
        "fontFamily": attr(el(look, "latin"), "typeface") or None,
        "align": ALIGNMENTS.get(algn or ""),
        "anchor": {"ctr": "middle", "b": "bottom"}.get(attr(tc_pr, "anchor"), "top"),
        "underline": attr(look, "u") not in ("", "none") if words else None,
        "letterSpacing": from_hundredths(number(look, "spc", True) or 0) if words else None,
        "caps": (caps if caps in ("small", "all") else "none") if words else None,
        "insets": insets,
        "borders": {side: _border(el(tc_pr, name)) for side, name in _SIDES},
    }


def _border(line: Node | None) -> Any:
    if line is None:
        return None
    if el(line, "noFill") is not None:
        return False
    line_color = opaque(el(line, "solidFill"))
    width = 9525 if attr(line, "w") == "" else number(line, "w")
    if line_color is None or not width:
        return None
    dash = attr(el(line, "prstDash"), "val")

    # A table rule is solid, dashed or dotted; any other pattern is drawn solid.
    return {
        "width": from_emu(width, 4),
        "color": line_color,
        **({"style": dash} if dash in ("dash", "dot") else {}),
    }


def _table_lines(rows: list[list[dict[str, Any]]], column_count: int, first: bool, last: bool) -> _Lines | None:
    """The rules most cells have, side by side, told apart by whether the side is
    the table's own edge. None when no cell states any.

    ``first`` says whether the first of these rows is the table's first, ``last``
    whether the last is its last.
    """
    seen: dict[str, dict[str, list[Any]]] = {side: {"outer": [], "inner": []} for side, _ in _SIDES}
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if cell["covered"]:
                continue
            edge = {
                "left": c == 0, "right": c == column_count - 1,
                "top": first and r == 0, "bottom": last and r == len(rows) - 1,
            }
            for side, line in cell["borders"].items():
                seen[side]["outer" if edge[side] else "inner"].append(line)
    out = {side: {place: _modal(values) for place, values in places.items()} for side, places in seen.items()}
    return out if any(line is not None for places in out.values() for line in places.values()) else None


def _agrees(lines: _Lines, others: _Lines) -> bool:
    """Whether two sets of rules agree wherever the first one says anything."""
    return all(
        line is None or line == others[side][place]
        for side, places in lines.items()
        for place, line in places.items()
    )


def _parted(places: dict[str, Any]) -> bool:
    return places["outer"] is not None and places["inner"] is not None and places["outer"] != places["inner"]


def _border_spec(lines: _Lines) -> Any:
    """The rules as a ``borders`` spec: ``outer`` and ``inner`` where the edge of
    the table differs from the inside, then every side they do not account for.

    None when no spec can say it. ``lines`` is changed to what the spec really says.
    """
    split = next((dict(places) for places in lines.values() if _parted(places)), None)
    sides: dict[str, Any] = {}
    for side, places in lines.items():
        if split is not None and all(places[p] is None or places[p] == split[p] for p in ("outer", "inner")):
            lines[side] = dict(split)
            continue
        if _parted(places):
            return None
        line = next((places[p] for p in ("outer", "inner") if places[p] is not None), _DEFAULT_BORDER)
        sides[side] = line
        lines[side] = {"outer": line, "inner": line}

    return {**split, **sides} if split is not None else _compact(sides)


def _compact(sides: dict[str, Any]) -> Any:
    """One spec for four sides that agree; the sides themselves otherwise."""
    first = sides.get("left")
    return first if first is not None and all(sides.get(side) == first for side, _ in _SIDES) else sides


def _own_borders(borders: dict[str, Any], lines: _Lines, edges: dict[str, bool]) -> Any:
    """What a cell says about its rules that the table does not."""
    own = {
        side: line
        for side, line in borders.items()
        if line is not None and line != lines[side]["outer" if edges[side] else "inner"]
    }
    if not own:
        return None
    return _compact(own) if len(own) == 4 else own


def _own_insets(insets: dict[str, int]) -> Any:
    """A cell's insets where they are not the table's: with every side, when they
    are the ones a table has by itself."""
    sides = differing_sides(insets)
    return {side: from_emu(emu, 4) for side, emu in insets.items()} if sides is None else sides


def _modal(values: list[Any]) -> Any:
    """The most common value that is not None; a tie goes to the one seen first,
    so the three engines pick the same."""
    best = None
    best_count = 0
    seen: dict[str, int] = {}
    for v in values:
        if v is None:
            continue
        key = json.dumps(v)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > best_count:
            best = v
            best_count = seen[key]
    return best
