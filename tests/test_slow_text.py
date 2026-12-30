"""Text from a file, or in a deck somebody else wrote, must not be able to keep a
pattern busy: a hundred thousand spaces used to take seconds. A long run is
planted in a whole deck, and the whole deck is read or written. The PHP and Node
engines run the same cases."""

from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest

import dark_slide
from dark_slide.reader.raw_part import raw_attribute, raw_between, raw_tag

FIXTURE: dict[str, Any] = json.loads((Path(__file__).parent / "pptx" / "slow-text-cases.json").read_text(encoding="utf-8"))
DECK: dict[str, Any] = {
    "id": "s", "title": "T", "theme": {"name": "default"},
    "slides": [{"id": "s1", "layout": "blank", "elements": []}],
}


def planted(package: bytes, case: dict[str, Any]) -> bytes:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    head, tail = parts[case["part"]].decode("utf-8").split(case["find"], 1)
    long = case["repeat"] * (FIXTURE["characters"] // len(case["repeat"]))
    parts[case["part"]] = (head + case["before"] + long + case["after"] + ("" if case.get("cut") else tail)).encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return out.getvalue()


@pytest.mark.parametrize("case", FIXTURE["read"], ids=lambda c: c["name"])
def test_reads_quickly(case: dict[str, Any]) -> None:
    plain = dark_slide.to_bytes(DECK)
    package = planted(plain, case)

    start = time.perf_counter()
    deck = dark_slide.read(package)

    assert time.perf_counter() - start < FIXTURE["seconds"]
    if case.get("same"):
        assert deck == dark_slide.read(plain)


@pytest.mark.parametrize("case", FIXTURE["write"], ids=lambda c: c["name"])
def test_writes_quickly(case: dict[str, Any]) -> None:
    deck = json.loads(json.dumps(case["deck"]).replace("{{long}}", " " * FIXTURE["characters"]))

    start = time.perf_counter()
    package = dark_slide.to_bytes(deck)

    assert time.perf_counter() - start < FIXTURE["seconds"]
    assert len(dark_slide.read(package)["slides"]) == 1


def test_finds_a_tag_an_attribute_and_what_stands_between_two_tags() -> None:
    assert raw_tag('<p:sldSzX/><p:sldSz cx="1"/>', "p:sldSz") == '<p:sldSz cx="1"/>'
    assert raw_tag('<p:sldSz cx="1"', "p:sldSz") is None
    assert raw_attribute('<p:font a="1"/><p:font typeface="Inter" b="2"/>', "p:font", "typeface") == "Inter"
    assert raw_attribute('<p:font xtypeface="Inter"/>', "p:font", "typeface") is None
    assert raw_attribute('<p:font typeface="Inter', "p:font", "typeface") is None
    assert raw_between("<a>1</a><a>2</a><a>3", "<a>", "</a>") == ["1", "2"]
