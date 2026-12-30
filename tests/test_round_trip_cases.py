"""Write a deck, read it, write that, read it again.

The first read carries every field the file holds, and the second is the first.
The PHP and Node engines run the same cases.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import dark_slide
from dark_slide.schema.schema import Schema
from dark_slide.table.table_resolver import STYLE_KEYS
from tests import _oracle

FILE = Path(__file__).resolve().parent / "pptx" / "round-trip-cases.json"
FIXTURE: dict[str, Any] = json.loads(FILE.read_text(encoding="utf-8"))
CASES: list[dict[str, Any]] = FIXTURE["cases"]


def deck_of(case: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "round-trip",
        "title": "Round trip",
        "theme": {"name": "default", **case.get("theme", {})},
        "slides": [{"id": "s1", **case["slide"]}],
        **({"metadata": case["metadata"]} if "metadata" in case else {}),
        **case.get("deck", {}),
    }


@pytest.mark.parametrize("case", CASES, ids=[f"{c['field']} #{i}" for i, c in enumerate(CASES)])
def test_keeps(case: dict[str, Any]) -> None:
    authored = deck_of(case)
    assert dark_slide.validate(authored) == []

    first = dark_slide.read(dark_slide.to_bytes(authored))

    # A None says the key must not be there.
    def check(want: dict[str, Any] | None, got: dict[str, Any], where: str) -> None:
        for key, value in (want or {}).items():
            assert got.get(key) == value, f"{where}.{key}"

    read = case["read"]
    check(read.get("slide"), first["slides"][0], "slide")
    check(read.get("theme"), first["theme"], "theme")
    check(read.get("deck"), first, "deck")
    if "elements" in read:
        assert len(first["slides"][0]["elements"]) == len(read["elements"])
        for i, want in enumerate(read["elements"]):
            check(want, first["slides"][0]["elements"][i], f"elements.{i}")

    assert dark_slide.validate(first) == []
    assert dark_slide.read(dark_slide.to_bytes(first)) == first


def test_has_a_case_for_every_field_of_the_deck_or_says_why_it_is_lost() -> None:
    """So that a field added to the schema cannot be written and quietly not read."""
    known = {c["field"] for c in CASES} | set(FIXTURE["notRecoverable"])
    schema = Schema.json_schema()["properties"]
    slide = schema["slides"]["items"]["properties"]
    element = slide["elements"]["items"]["properties"]
    on_an_element = ("element", "text", "image", "shape", "code", "table", "chart", "composite")
    missing: list[str] = []

    def need(keys: Any, *under: str, but: tuple[str, ...] = ()) -> None:
        for key in keys:
            names = [f"{u}.{key}" for u in under]
            if key not in but and not known.intersection(names):
                missing.append(" or ".join(names))

    # Those that hold other fields are covered by what they hold.
    need(schema, "deck", but=("theme", "slides"))
    need([*schema["theme"]["properties"], "defaultTransition"], "theme")
    need(slide, "slide", but=("elements", "background", "transition"))
    need(slide["background"]["properties"], "background")
    need(slide["transition"]["properties"], "transition")
    need([*element, "crop", "image", "items"], *on_an_element, but=("style", "animation"))
    need(element["animation"]["properties"], "animation")
    need(element["style"]["properties"], "style")
    need(element["columns"]["items"]["properties"], "column", but=("key", "label", "width"))
    need([*STYLE_KEYS, "colSpan", "rowSpan"], "cell")

    assert missing == []
    assert len(known) > 100


def test_runs_the_same_cases_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "round-trip-cases.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert FIXTURE == json.loads(theirs.read_text(encoding="utf-8"))
