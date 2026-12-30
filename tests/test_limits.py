"""The limits an app can set, and the links the writer writes.

One table for the PHP, Node and Python engines. What a limit on a slide's content
does is in ``read-back-cases.json``.
"""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Any, Callable

import pytest

import dark_slide
from dark_slide.exceptions import ArchiveRefused
from dark_slide.limits import limits_from
from tests import _oracle

FILE = Path(__file__).resolve().parent / "pptx" / "limits-cases.json"
TABLE = json.loads(FILE.read_text(encoding="utf-8"))


def linked_deck(href: str) -> dict[str, Any]:
    box = {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2, "href": href}
    return {"id": "d", "title": "D", "theme": {"name": "default"}, "slides": [{"id": "s", "elements": [
        {"id": "shape", "type": "shape", "shape": "rect", **box},
        {"id": "text", "type": "text", "content": "words", **box},
    ]}]}


def calls(tmp_path: Path) -> dict[str, Callable[[Any], Any]]:
    data = base64.b64decode(TABLE["file"])
    path = tmp_path / "deck.pptx"
    path.write_bytes(data)
    return {
        "read": lambda o: dark_slide.read(data, o),
        "read, from a path": lambda o: dark_slide.read(path, o),
        "convert_template": lambda o: dark_slide.convert_template(data, "template", o),
        "convert_template, from a path": lambda o: dark_slide.convert_template(path, "template", o),
        "to_bytes": lambda o: dark_slide.to_bytes(linked_deck("https://example.com/"), o),
    }


def refusal_of(call: Callable[[Any], Any], options: Any) -> str | None:
    try:
        call(options)
    except ArchiveRefused as refused:
        return refused.reason
    return None


@pytest.mark.parametrize("case", TABLE["links"], ids=range(len(TABLE["links"])))
def test_writes_a_link_only_when_it_is_one_that_can_be_read(case: dict[str, Any]) -> None:
    options = {"limits": case["limits"]} if "limits" in case else {}
    data = dark_slide.to_bytes(linked_deck(case["href"]), options)
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        xml = package.read("ppt/slides/slide1.xml").decode("utf-8")
        rels = package.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8")
    elements = dark_slide.read(data, options)["slides"][0]["elements"]

    assert xml.count("<a:hlinkClick") == (2 if case["written"] else 0)
    assert ("hyperlink" in rels) == case["written"]
    assert [e["id"] for e in elements] == ["shape", "text"]
    assert elements[0].get("href") == (case["href"] if case["written"] else None)


def test_has_the_defaults_it_documents() -> None:
    assert limits_from({}) == TABLE["defaults"]
    assert limits_from({"limits": {"maxEntries": 5}}) == {**TABLE["defaults"], "maxEntries": 5}


def test_refuses_a_file_past_an_archive_limit_wherever_it_comes_in(tmp_path: Path) -> None:
    for name, call in calls(tmp_path).items():
        for limit, value in ({} if name == "to_bytes" else TABLE["archive"]).items():
            assert refusal_of(call, {"limits": {limit: value}}) == "archive_limit", f"{name} {limit}"
        assert refusal_of(call, {}) is None, name


def test_refuses_a_limit_it_does_not_know_or_that_is_not_a_whole_number(tmp_path: Path) -> None:
    for name, call in calls(tmp_path).items():
        for limits in [*TABLE["refused"], "none"]:
            assert refusal_of(call, {"limits": limits}) == "archive_limits", f"{name} {limits}"


def test_runs_the_same_cases_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "limits-cases.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert TABLE == json.loads(theirs.read_text(encoding="utf-8"))
