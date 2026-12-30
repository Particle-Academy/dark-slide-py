"""What starts and ends emphasis, and what is only a star.

One table for the PHP, Node and Python engines.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from dark_slide.helpers.markdown_inline import tokenize
from tests import _oracle

FILE = Path(__file__).resolve().parent / "pptx" / "emphasis-cases.json"
TABLE = json.loads(FILE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", TABLE["cases"], ids=[json.dumps(c["text"]) for c in TABLE["cases"]])
def test_marks(case: dict[str, Any]) -> None:
    runs = [[r["text"], "b" * r["b"] + "i" * r["i"] + "c" * r["code"]] for r in tokenize(case["text"])]
    assert runs == case["runs"]


def test_runs_the_same_cases_as_the_php_engine() -> None:
    src = _oracle.php_src_root()
    theirs = src.parent / "tests" / "fixtures" / "emphasis-cases.json" if src is not None else None
    if theirs is None or not theirs.exists():
        pytest.skip("no PHP checkout with the fixture")
    assert TABLE == json.loads(theirs.read_text(encoding="utf-8"))
