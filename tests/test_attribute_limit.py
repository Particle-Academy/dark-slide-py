"""How many attributes one XML element of a file may have.

The cases are in ``attribute-limit-cases.json``, one file for the PHP, Node and Python
engines of Last Word and Dark Slide.
"""

from __future__ import annotations

import io
import json
import re
import time
import zipfile
from pathlib import Path
from typing import Any, Callable

import pytest

import dark_slide
from dark_slide.archive import tag_limit
from dark_slide.exceptions import ArchiveRefused

_DATA = Path(__file__).resolve().parent / "pptx"
FIXTURE = json.loads((_DATA / "attribute-limit-cases.json").read_text(encoding="utf-8"))
OVER = ("archive_limit", "maxAttributes", 256, 257)
ANSWERS = {"ok": None, "limit": OVER, "encoding": ("archive_unsupported", None, None, None)}


def part(case: dict[str, Any], count: int) -> bytes:
    attributes = "".join(case["attribute"].replace("#", str(i)) for i in range(1, count + 1))
    xml = case["before"] + (case["open"] + attributes + case["close"]) * case["elements"] + case["after"]
    mark = b"" if not case["encoding"].startswith("utf-16") else "\ufeff".encode(case["encoding"])
    return mark + xml.encode(case["encoding"])


def widen(data: bytes, name: str, count: int) -> bytes:
    """The file with `count` attributes on the first element of one part, its own included."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        assert name in source.namelist()
        for member in source.namelist():
            content = source.read(member)
            if member == name:
                tag = re.search(rb"<[A-Za-z][^>]*?(?=/?>)", content)
                assert tag is not None
                more = b"".join(b' more%d="1"' % i for i in range(count - tag.group().count(b"=")))
                content = content[: tag.end()] + more + content[tag.end():]
            target.writestr(member, content, zipfile.ZIP_STORED if member == "mimetype" else zipfile.ZIP_DEFLATED)
    return out.getvalue()


def answer(work: Callable[[], Any]) -> tuple[Any, ...] | None:
    try:
        work()
    except ArchiveRefused as refused:
        return (refused.reason, refused.limit, refused.max, refused.actual)
    return None


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=[c["name"] for c in FIXTURE["cases"]])
def test_counts_the_attributes_of_one_element_as_they_are_written(case: dict[str, Any]) -> None:
    assert answer(lambda: tag_limit.check(part(case, 256), 256)) == ANSWERS[case["at256"]]
    assert answer(lambda: tag_limit.check(part(case, 257), 256)) == ANSWERS[case["at257"]]
    if case["at257"] == "limit":
        assert answer(lambda: tag_limit.check(part(case, 257), 257)) is None


def test_says_which_limit_its_value_and_what_the_file_needs() -> None:
    with pytest.raises(ArchiveRefused) as caught:
        tag_limit.check(b"<a" + b' a="1"' * 1500 + b"/>", 1000)
    assert str(caught.value) == "Source archive refused: archive_limit (maxAttributes is 1,000; this file needs at least 1,500)"


LONG = {
    "attributes": lambda: b"<a" + b' a="1"' * 1000000 + b"/>",
    "tags in a comment": lambda: b"<r><!--" + (b"<a" + b' a="1"' * 300 + b"/>") * 3000 + b"--></r>",
    "tags in CDATA sections": lambda: b"<r>" + (b"<![CDATA[<a" + b' a="1"' * 300 + b"/>]]>") * 3000 + b"</r>",
    "blanks": lambda: b"<a" + b" " * 5000000 + b"/>",
    "a name": lambda: b"<a " + b"a" * 5000000 + b"/>",
    "an open quote": lambda: b"<a" + b' a="1"' * 200 + b' a="' + b" " * 5000000,
    "signs": lambda: b"<" * 5000000,
}


@pytest.mark.parametrize("name", LONG)
def test_checks_a_long_part_in_the_time_its_length_takes(name: str) -> None:
    data = LONG[name]()
    start = time.perf_counter()
    answer(lambda: tag_limit.check(data, 256))
    assert time.perf_counter() - start < 3


FILE = (_DATA / "foreign-libreoffice.pptx").read_bytes()
RAISED = {"limits": {"maxAttributes": 257}}


@pytest.mark.parametrize("name", FIXTURE["parts"]["pptx"])
def test_holds_every_part_it_reads_to_the_limit_and_reads_past_it_when_told(name: str) -> None:
    past = widen(FILE, name, 257)
    assert dark_slide.read(widen(FILE, name, 256)) == dark_slide.read(FILE)
    assert answer(lambda: dark_slide.read(past)) == OVER
    assert dark_slide.read(past, RAISED) == dark_slide.read(FILE)


def test_holds_a_conversion_to_the_limit_and_converts_past_it_when_told() -> None:
    past = widen(FILE, "[Content_Types].xml", 257)
    assert answer(lambda: dark_slide.convert_template(past)) == OVER
    assert answer(lambda: dark_slide.convert_template(past, None, RAISED)) is None
