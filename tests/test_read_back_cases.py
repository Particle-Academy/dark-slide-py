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
    deck = dark_slide.read(read_back_bytes(case))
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

    # Whatever came out is a deck we accept, and writing it settles it.
    assert dark_slide.validate(deck) == []
    # (`settles: false`: the file says something our files cannot hold.)
    again = dark_slide.read(dark_slide.to_bytes(deck))
    if expect.get("settles", True):
        assert again == deck
    else:
        assert again != deck
        assert dark_slide.read(dark_slide.to_bytes(again)) == again


def test_runs_the_same_cases_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "read-back-cases.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert json.loads(CASES_FILE.read_text(encoding="utf-8")) == json.loads(theirs.read_text(encoding="utf-8"))
