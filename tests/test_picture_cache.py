import base64
import json
from pathlib import Path

import pytest
from dark_slide.reader import pptx_reader

PICTURE = json.loads((Path(__file__).parent / "fixtures/reader-budget.json").read_text())["picture"]
EXPECTED = "data:image/png;base64," + PICTURE["image"]

def sources(deck):
    return [slide["elements"][0].get("src") if slide["elements"] else None for slide in deck["slides"]]

@pytest.mark.parametrize("mode,wanted", [("same", 1), ("limited", 1), ("key", 2), ("reset", 4)])
def test_stored_pictures_are_shared_without_additional_use_charges(monkeypatch, mode, wanted):
    reader = pptx_reader.PptxReader()
    real = pptx_reader.base64.b64encode
    calls = []
    def counted(data, *args, **kwargs):
        calls.append(len(data))
        return real(data, *args, **kwargs)
    monkeypatch.setattr(pptx_reader.base64, "b64encode", counted)
    def read(name, options=None):
        return sources(reader.from_bytes(base64.b64decode(PICTURE[name]), options))
    if mode in ("same", "limited"):
        options = {"limits": {"maxExpandedBytes": PICTURE["expanded"]}} if mode == "limited" else None
        assert read("data", options) == [EXPECTED] * PICTURE["uses"]
    elif mode == "key":
        values = read("two")
        assert values[:6] == [EXPECTED] * 6
        assert values[6] != EXPECTED and len(set(values[6:])) == 1
    else:
        first = read("data")
        assert read("data") == first
        different = read("different")
        assert different[0] != first[0] and len(set(different)) == 1
        assert read("missing") == [""] * PICTURE["uses"]
        assert read("opaque") == ["data:application/octet-stream;base64,RXhhbXBsZQ=="] * PICTURE["uses"]
    assert len(calls) == wanted
