"""What ``read()`` makes of slide XML other programs write.

From the fixture the PHP and Node engines run too: one table of answers for all
three.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import dark_slide
from tests import _oracle
from tests.read_back_package import CASES, CASES_FILE, read_back_bytes


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_reads(case: dict[str, Any]) -> None:
    deck = dark_slide.read(read_back_bytes(case), {"limits": case["limits"]} if "limits" in case else {})
    slide = deck["slides"][0]
    expect = case["expect"]

    if "ids" in expect:
        assert [e["id"] for e in slide["elements"]] == expect["ids"]
    if "elements" in expect:
        assert slide["elements"] == expect["elements"]
    # Listed keys must match; a null says the key must not be there.
    for i, keys in enumerate(expect.get("has", [])):
        for key, value in keys.items():
            assert slide["elements"][i].get(key) == value, f"element {i} {key}"
    for key, value in expect.get("slide", {}).items():
        assert slide.get(key) == value, f"slide {key}"
    for key, value in expect.get("deck", {}).items():
        assert deck.get(key) == value, f"deck {key}"

    # Whatever came out is a deck we accept, and writing it settles it.
    assert dark_slide.validate(deck) == []
    # (`settles: false`: the file says something our files cannot hold.)
    again = dark_slide.read(dark_slide.to_bytes(deck))
    if expect.get("settles", True):
        assert again == deck
    else:
        assert again != deck
        assert dark_slide.read(dark_slide.to_bytes(again)) == again


def test_does_not_make_up_points_on_the_word_of_a_count() -> None:
    """The part says how many points a series has; only the ones it holds, and a
    bounded number of blanks between them, are read."""
    series = '<c:ser><c:val><c:numLit><c:ptCount val="2000000000"/><c:pt idx="0"><c:v>7</c:v></c:pt></c:numLit></c:val></c:ser>'
    chart = (
        '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart><c:plotArea><c:barChart>'
        + series * 3 + "</c:barChart></c:plotArea></c:chart></c:chartSpace>"
    )
    deck = dark_slide.read(read_back_bytes({
        "tree": '<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="c"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
        '<p:xfrm><a:off x="0" y="0"/><a:ext cx="9" cy="9"/></p:xfrm><a:graphic><a:graphicData>'
        '<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="rId7"/></a:graphicData></a:graphic></p:graphicFrame>',
        "rels": [{"id": "rId7", "type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart", "target": "../charts/chart1.xml"}],
        "parts": {"ppt/charts/chart1.xml": chart},
    }))

    series_read = deck["slides"][0]["elements"][0]["option"]["series"]
    assert [len(s["data"]) for s in series_read] == [100001, 1, 1]
    assert series_read[0]["data"][0] == 7.0


def test_runs_the_same_cases_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "read-back-cases.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert json.loads(CASES_FILE.read_text(encoding="utf-8")) == json.loads(theirs.read_text(encoding="utf-8"))
