import base64
import json
from pathlib import Path

import pytest
import dark_slide
from dark_slide.archive.source_archive import SourceArchive
from dark_slide.exceptions import ArchiveRefused

FIXTURE = json.loads((Path(__file__).parent / "fixtures/reader-budget.json").read_text())

def archive(extra=0):
    return SourceArchive.open(base64.b64decode(FIXTURE["data"]), {"maxExpandedBytes": FIXTURE["expanded"] + extra})

def refused(call):
    with pytest.raises(ArchiveRefused) as caught:
        call()
    assert caught.value.reason == "archive_limit"
    assert caught.value.limit == "maxExpandedBytes"

def test_additional_xml_uses_share_configured_byte_budget():
    source = archive(FIXTURE["partBytes"])
    assert source.read("payload.xml", True) is not None
    assert source.read("payload.xml", True) is not None
    refused(lambda: source.read("payload.xml", True))

def test_binary_and_xml_reads_share_additional_use_budget():
    source = archive(FIXTURE["partBytes"])
    source.read("payload.xml", True)
    assert source.raw("payload.xml", True) is not None
    refused(lambda: source.raw("payload.xml", True))

def test_stored_first_uses_and_borrowed_metadata_are_free():
    source = archive()
    for _ in range(8):
        assert source.read("payload.xml") is not None
    assert source.read("payload.xml", True) is not None
    assert source.raw("asset.bin", True) is not None
    assert source.read("second.xml", True) is not None
    assert source.raw("missing.bin", True) is None

def test_another_archive_starts_a_fresh_budget():
    source = archive()
    source.read("payload.xml", True)
    refused(lambda: source.read("payload.xml", True))
    assert archive().read("payload.xml", True) is not None

@pytest.mark.parametrize("row", FIXTURE["apps"], ids=lambda row: row["name"])
def test_app_read_honours_budget_for_reused_content(row):
    data = base64.b64decode(row["data"])
    ordinary = dark_slide.read(data)
    assert len(ordinary["slides"]) == 2
    if row["name"] == "notes":
        assert ordinary["slides"][0]["notes"] == "Speaker notes."
    else:
        assert ordinary["slides"][0]["elements"][0]["type"] == ("image" if row["name"] == "media" else "chart")
    refused(lambda: dark_slide.read(data, {"limits": {"maxExpandedBytes": row["expanded"]}}))

@pytest.mark.parametrize("row", FIXTURE["pies"], ids=lambda row: row["name"])
def test_chart_text_budget_does_not_charge_stored_values_twice(row):
    data = base64.b64decode(row["data"])
    ordinary = dark_slide.read(data)
    assert ordinary["slides"][0]["elements"][0]["option"]["series"][0]["data"][0]["name"] == "Label"
    extra = 5 if row["name"] == "global" else 4 if row["name"] == "shared" else 0
    read = lambda: dark_slide.read(data, {"limits": {"maxExpandedBytes": row["expanded"] + extra}})
    if row["name"] == "stored":
        assert read() == ordinary
    else:
        refused(read)
