"""Every relationship id in a part is used once.

And an older file where a picture shares an id with the slide's layout or notes
still reads whole. One table for the PHP, Node and Python engines.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest

import dark_slide
from tests import _oracle

FILE = Path(__file__).resolve().parent / "pptx" / "relationship-ids.json"
TABLE = json.loads(FILE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("older", [False, True], ids=["a-file-written-now", "an-older-file"])
def test_every_picture_and_note_is_found(older: bool) -> None:
    data = base64.b64decode(TABLE["olderFile"]) if older else dark_slide.to_bytes(TABLE["deck"])
    pictures: dict[str, Any] = {}
    notes: dict[str, Any] = {}
    for i, slide in enumerate(dark_slide.read(data)["slides"], start=1):
        for element in slide["elements"]:
            if element["type"] == "image":
                pictures.setdefault(f"s{i}", {})[element["id"]] = element["src"]
        if "notes" in slide:
            notes[f"s{i}"] = slide["notes"]

    assert pictures == TABLE["pictures"]
    assert notes == TABLE["notes"]


def test_runs_the_same_table_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "relationship-ids.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert TABLE == json.loads(theirs.read_text(encoding="utf-8"))
