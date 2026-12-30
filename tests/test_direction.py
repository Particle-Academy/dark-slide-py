"""Which side each ``direction`` comes from.

For a slide transition and for the two entrances that have one: what the file
holds, and what it reads back as. One table for the PHP, Node and Python engines.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

import dark_slide
from dark_slide.schema.schema import Schema
from tests import _oracle

FILE = Path(__file__).resolve().parent / "pptx" / "direction-cases.json"
CASES = json.loads(FILE.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[f"{c['effect']}-{c['direction'] or 'unstated'}-from-{c['from']}" for c in CASES])
def test_comes_from_the_side_its_direction_names(case: dict[str, Any]) -> None:
    way = {} if case["direction"] is None else {"direction": case["direction"]}
    slide: dict[str, Any] = {"id": "s", "elements": []}
    if case["effect"] == "slide":
        slide["transition"] = {"kind": "slide", **way}
    else:
        slide["elements"].append({
            "id": "e", "type": "shape", "shape": "rect", "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2,
            "animation": {"effect": case["effect"], **way},
        })
    data = dark_slide.to_bytes({"id": "d", "title": "D", "theme": {"name": "default"}, "slides": [slide]})
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        assert case["file"] in package.read("ppt/slides/slide1.xml").decode("utf-8")

    read = dark_slide.read(data)["slides"][0]
    motion = read["transition"] if case["effect"] == "slide" else read["elements"][0]["animation"]
    assert motion["direction"] == case.get("read", case["direction"])


def test_says_in_the_schema_what_each_direction_means() -> None:
    assert json.dumps(Schema.json_schema(), ensure_ascii=False).count(Schema.DIRECTIONS_MEAN) == 2


def test_runs_the_same_cases_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "direction-cases.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert json.loads(FILE.read_text(encoding="utf-8")) == json.loads(theirs.read_text(encoding="utf-8"))
