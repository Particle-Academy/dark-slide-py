"""A slide's transition and entrance animations, read back into the deck's words.

Mirrors PHP ``Reader\\SlideMotion``.

Only what means the same thing in both places is returned. The deck knows three
transitions and four entrances; PowerPoint knows dozens, and one that has no
equivalent is left out rather than replaced by a neighbour. An effect is
recognised by what it DOES (the behaviours in the tree), not by its preset
number, because the same number is written with different contents.

Left out, each at the place it is decided: a transition of another kind
(:func:`read_transition`), an effect with no equivalent (:func:`_effect`), and a
shape whose builds do not add up to one entrance (:func:`_kept`).
"""

from __future__ import annotations

import re
from typing import Any

from .nodes import Node, at, el

__all__ = ["read_animations", "read_transition"]

#: A time in the file is a 32-bit count of milliseconds.
_MAX_MS = 2147483647

_TRIGGERS = {"clickEffect": "on-click", "withEffect": "with-prev", "afterEffect": "after-prev"}
# The file names the way the slide moves; the deck's left and right, the side it comes from.
_PUSHES = {"": "right", "l": "right", "r": "left", "u": "up", "d": "down"}
#: The filter names the edge the wipe starts from; up is from the bottom.
_WIPES = {"wipe(left)": "left", "wipe(right)": "right", "wipe(down)": "up", "wipe(up)": "down"}
_FLIGHTS = {
    ("ppt_x", "0-#ppt_w/2", "#ppt_x"): "left",
    ("ppt_x", "1+#ppt_w/2", "#ppt_x"): "right",
    ("ppt_y", "1+#ppt_h/2", "#ppt_y"): "up",
    ("ppt_y", "0-#ppt_h/2", "#ppt_y"): "down",
}

Build = dict[str, Any]


def read_transition(slide: Node) -> dict[str, Any] | None:
    """The slide's own transition, or ``None``.

    The file holds one per slide and nothing else, so a deck-wide
    ``theme.defaultTransition`` comes back as the same transition stated on every
    slide that used it.

    ``duration`` is PowerPoint's exact one where the file has it. Otherwise only
    the speed step is there: slow reads as 700 and fast as 250, the values that
    write the same step again, and medium, which is what no duration writes, as
    none.
    """
    node = _slide_part(slide, "transition")
    child = next((c for c in node.children if c.name not in ("sndAc", "extLst")), None) if node is not None else None
    if node is None or child is None:
        return None

    out: dict[str, Any] | None = None
    if child.name == "fade" and not _is_on(at(child, "thruBlk")):
        # "Fade through black" is another transition under the same name.
        out = {"kind": "fade"}
    elif child.name == "circle":
        out = {"kind": "zoom"}
    elif child.name == "push":
        direction = _PUSHES.get(at(child, "dir") or "")
        out = {"kind": "slide", "direction": direction} if direction is not None else None
    if out is None:
        return None

    duration = _milliseconds(at(node, "dur"))
    if duration is None:
        # The format's default speed is fast.
        duration = {"slow": 700, "med": None}.get(at(node, "spd") or "", 250)
    if duration is not None:
        out["duration"] = duration
    return out


def read_animations(slide: Node, shapes: list[dict[str, Any]], max_depth: int) -> dict[int, dict[str, Any]]:
    """The entrance animation of each element, by its place in ``shapes``.

    A shape is ``{"spid": str, "paragraphs": int | None}``, with ``None`` for
    anything but text. ``max_depth`` is the levels searched below a click;
    PowerPoint puts an effect on the second.
    """
    kept = _kept(_builds(slide, max_depth), shapes)

    # ``order`` is stated only when the slide plays its elements in another order
    # than it draws them; otherwise the drawing order says it.
    played = list(kept)
    reordered = played != sorted(played)
    out: dict[int, dict[str, Any]] = {}
    for n, index in enumerate(played):
        first, by_paragraph = kept[index]
        animation: dict[str, Any] = {"effect": first["effect"], "trigger": first["trigger"]}
        if first["direction"] is not None:
            animation["direction"] = first["direction"]
        animation["duration"] = first["duration"]
        if first["delay"] > 0:
            animation["delay"] = first["delay"]
        if reordered:
            animation["order"] = n + 1
        if by_paragraph:
            animation["byParagraph"] = True
        out[index] = animation
    return out


def _kept(builds: list[Build], shapes: list[dict[str, Any]]) -> dict[int, tuple[Build, bool]]:
    """The elements whose builds add up to one entrance the deck can state.

    In the order they play: the build that starts each, and whether it goes
    paragraph by paragraph. One whole-shape entrance qualifies, whatever is done
    to the shape after it. So does one entrance per paragraph, all alike, each
    later one on its own click, which is exactly what ``byParagraph`` writes.
    Anything else has no words here.
    """
    index_of: dict[str, int] = {}
    for index, shape in enumerate(shapes):
        if shape["spid"] != "":
            index_of.setdefault(shape["spid"], index)
    by_spid: dict[str, list[int]] = {}
    for i, build in enumerate(builds):
        if build["spid"] is not None and build["spid"] in index_of:
            by_spid.setdefault(build["spid"], []).append(i)

    by_first: dict[int, tuple[int, bool]] = {}
    for spid, ats in by_spid.items():
        index = index_of[spid]
        first = builds[ats[0]]
        entrances = [i for i in ats if builds[i]["entrance"]]
        if first["effect"] is None or first["trigger"] is None:
            continue
        if first["paragraph"] is None:
            if len(entrances) == 1:
                by_first[ats[0]] = (index, False)
        elif entrances == ats and _is_paragraph_build(builds, ats, shapes[index]["paragraphs"]):
            by_first[ats[0]] = (index, True)

    # A follower whose click was left out still waits for that click, so it takes
    # the click over, with the time it had already been given.
    kept: dict[int, tuple[Build, bool]] = {}
    clicked: set[int] = set()
    for i in sorted(by_first):
        index, by_paragraph = by_first[i]
        build = builds[i]
        lead = _lead_of(builds, i)
        if (
            build["trigger"] != "on-click"
            and builds[lead]["trigger"] == "on-click"
            and build["step"] not in clicked
            and lead not in by_first
            and not _continues(by_first, builds, lead, shapes)
        ):
            if by_paragraph and build["begin"] != build["delay"]:
                continue
            build = {**build, "trigger": "on-click", "delay": build["begin"]}
        clicked.add(build["step"])
        kept[index] = (build, by_paragraph)
    return kept


def _lead_of(builds: list[Build], i: int) -> int:
    """Where the click a build belongs to starts."""
    while i > 0 and builds[i - 1]["step"] == builds[i]["step"]:
        i -= 1
    return i


def _continues(
    by_first: dict[int, tuple[int, bool]], builds: list[Build], i: int, shapes: list[dict[str, Any]]
) -> bool:
    """Whether a build is a later paragraph of an element that was kept, so its
    click is written even though it does not start the element."""
    paragraph = builds[i]["paragraph"]
    start = by_first.get(i - paragraph) if paragraph is not None else None
    return start is not None and start[1] and shapes[start[0]]["spid"] == builds[i]["spid"]


def _is_paragraph_build(builds: list[Build], ats: list[int], paragraphs: int | None) -> bool:
    if len(ats) != paragraphs:
        return False
    first = builds[ats[0]]
    return all(
        i == ats[0] + n
        and builds[i]["paragraph"] == n
        and all(builds[i][key] == first[key] for key in ("effect", "direction", "duration", "delay"))
        and (n == 0 or builds[i]["trigger"] == "on-click")
        for n, i in enumerate(ats)
    )


def _builds(slide: Node, max_depth: int) -> list[Build]:
    """Every build in the slide's main sequence, in the order they play."""
    root = el(el(el(_slide_part(slide, "timing"), "tnLst"), "par"), "cTn")
    main = None
    for seq in _children(el(root, "childTnLst")):
        time_node = el(seq, "cTn") if seq.name == "seq" else None
        if time_node is not None and at(time_node, "nodeType") == "mainSeq":
            main = time_node
            break

    builds: list[Build] = []
    for step, click in enumerate(_children(el(main, "childTnLst"))):
        effects: list[tuple[Node, int, int | None]] = []
        for par in _children(el(el(click, "cTn"), "childTnLst")):
            _effect_nodes(par, 0, max_depth, effects)
        lead: Build | None = None
        for time_node, wait, own in effects:
            begin = wait + (own or 0)
            trigger, delay = _trigger(at(time_node, "nodeType") or "", lead, begin, own or 0)
            build = {
                **_effect(time_node),
                "trigger": None if own is None else trigger,
                "delay": delay,
                "begin": begin,
                "step": step,
            }
            lead = lead if lead is not None else build
            builds.append(build)
    return builds


def _effect_nodes(par: Node, wait: int, levels: int, found: list[tuple[Node, int, int | None]]) -> None:
    """The effect nodes below one click.

    Each with how long the nodes around it wait and how long it waits itself
    (``None`` when it waits for something else). PowerPoint puts a level between
    the click and the effect; this package does not.
    """
    time_node = el(par, "cTn") if levels > 0 and par.name == "par" else None
    if time_node is None:
        return
    condition = el(el(time_node, "stCondLst"), "cond")
    own: int | None = 0
    if condition is not None:
        own = _milliseconds(at(condition, "delay") or "0") if (at(condition, "evt") or "") == "" else None
    if (at(time_node, "presetClass") or "") != "":
        found.append((time_node, wait, own))
        return
    for child in _children(el(time_node, "childTnLst")):
        _effect_nodes(child, min(_MAX_MS, wait + (own or 0)), levels - 1, found)


def _trigger(node_type: str, lead: Build | None, begin: int, own: int) -> tuple[str | None, int]:
    """When a build starts, relative to the one before it.

    PowerPoint names it; this package writes only the time, counted from the
    build that has the click: from the lead's end on is ``after-prev``, before
    that ``with-prev``.
    """
    if node_type != "":
        return (_TRIGGERS.get(node_type), own)
    if lead is None:
        return ("on-click", begin)
    since = begin - lead["begin"]
    if lead["duration"] is not None and since >= lead["duration"]:
        return ("after-prev", since - lead["duration"])
    return ("with-prev", since) if since >= 0 else (None, 0)


def _effect(time_node: Node) -> dict[str, Any]:
    """What one effect node does and to what.

    ``effect`` is ``None`` when the deck has no word for it: another class of
    effect, a repeating or reversing one, one that runs letter by letter, or one
    whose parts are not exactly the parts of a fade, a fly-in, a wipe or a zoom
    over one duration.
    """
    plain = (
        el(time_node, "iterate") is None
        and (at(time_node, "repeatCount") or "") in ("", "1000")
        and (at(time_node, "repeatDur") or "") == ""
        and not _is_on(at(time_node, "autoRev"))
    )
    target: tuple[str, int | None] | None = None
    durations: set[int] = set()
    filters: list[str] = []
    moves: dict[str, tuple[str, str] | None] = {}
    scales = 0
    for behaviour in _children(el(time_node, "childTnLst")):
        common = el(behaviour, "cBhvr")
        name_node = el(el(common, "attrNameLst"), "attrName")
        attribute = name_node.text if name_node is not None else ""
        of = _target(common)
        target = target if target is not None else of
        plain = plain and of is not None and of == target
        if behaviour.name == "set":
            plain = (
                plain
                and attribute == "style.visibility"
                and at(el(el(behaviour, "to"), "strVal"), "val") == "visible"
            )
            continue
        durations.add(_milliseconds(at(el(common, "cTn"), "dur")) or 0)
        if behaviour.name == "animEffect" and at(behaviour, "transition") == "in":
            filters.append(at(behaviour, "filter") or "")
        elif behaviour.name == "anim" and attribute != "" and attribute not in moves:
            moves[attribute] = _from_to(behaviour)
        elif behaviour.name == "animScale" and _is_growth(behaviour):
            scales += 1
        else:
            plain = False

    entrance = at(time_node, "presetClass") == "entr"
    duration = next(iter(durations)) if len(durations) == 1 else None
    duration = duration if duration else None
    effect, direction = _name(filters, moves, scales) if plain and entrance and duration is not None else (None, None)
    return {
        "spid": target[0] if target is not None else None,
        "paragraph": target[1] if target is not None else None,
        "entrance": entrance,
        "effect": effect,
        "direction": direction,
        "duration": duration,
    }


def _name(
    filters: list[str], moves: dict[str, tuple[str, str] | None], scales: int
) -> tuple[str | None, str | None]:
    if filters == ["fade"]:
        if scales == 0 and not moves:
            return ("fade", None)
        grows = (scales == 1 and not moves) or (
            scales == 0 and moves == {"ppt_w": ("0", "#ppt_w"), "ppt_h": ("0", "#ppt_h")}
        )
        return ("zoom", None) if grows else (None, None)
    if scales > 0:
        return (None, None)
    if filters:
        direction = _WIPES.get(filters[0]) if not moves and len(filters) == 1 else None
        return ("wipe", direction) if direction is not None else (None, None)

    # PowerPoint states both axes and holds one still. A move on both is a fly-in
    # from a corner, which the deck has no word for.
    moving = [(a, m) for a, m in moves.items() if m != ("#" + a, "#" + a)]
    direction = None
    if len(moving) == 1 and moving[0][1] is not None:
        direction = _FLIGHTS.get((moving[0][0], *moving[0][1]))
    return ("fly-in", direction) if direction is not None else (None, None)


def _from_to(anim: Node) -> tuple[str, str] | None:
    """The two values an ``<p:anim>`` runs between, when it has exactly a start and an end."""
    values: dict[str, str] = {}
    for tav in _children(el(anim, "tavLst")):
        val = el(tav, "val")
        stated = el(val, "strVal")
        # LibreOffice leaves out the time of the start.
        values[at(tav, "tm") or "0"] = at(stated if stated is not None else el(val, "fltVal"), "val") or ""
    return (values["0"], values["100000"]) if set(values) == {"0", "100000"} else None


def _is_growth(scale: Node) -> bool:
    """Whether an ``<p:animScale>`` grows from nothing to full size."""
    start = el(scale, "from")
    end = el(scale, "to")
    return (
        at(start, "x") == "0"
        and at(start, "y") == "0"
        and at(end, "x") == "100000"
        and at(end, "y") == "100000"
        and el(scale, "by") is None
    )


def _target(common: Node | None) -> tuple[str, int | None] | None:
    """What a behaviour acts on: a whole shape or one of its paragraphs.

    ``None`` for anything else (a slide, a sound, a part of a chart, a run of
    characters).
    """
    shape = el(el(common, "tgtEl"), "spTgt")
    spid = at(shape, "spid") or ""
    if shape is None or spid == "":
        return None
    if not shape.children:
        return (spid, None)
    span = el(shape.children[0], "pRg") if shape.children[0].name == "txEl" else None
    start = _milliseconds(at(span, "st"))
    if start is None or at(span, "end") != at(span, "st"):
        return None
    return (spid, start)


def _slide_part(slide: Node, name: str) -> Node | None:
    """The slide's ``<p:transition>`` or ``<p:timing>``.

    PowerPoint wraps one it wrote with newer features in an alternative; the
    first branch that has it is the one meant, and a later one is a substitute
    for older programs.
    """
    direct = el(slide, name)
    if direct is not None:
        return direct
    for alternate in slide.children:
        if alternate.name != "AlternateContent":
            continue
        for branch in alternate.children:
            found = el(branch, name)
            if found is not None:
                return found
    return None


def _children(node: Node | None) -> list[Node]:
    return node.children if node is not None else []


def _is_on(value: str | None) -> bool:
    return value in ("1", "true")


def _milliseconds(value: str | None) -> int | None:
    if value is None or not re.fullmatch(r"[0-9]{1,10}", value):
        return None
    return int(value) if int(value) <= _MAX_MS else None
