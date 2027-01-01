import hashlib
import io
import json
from pathlib import Path
import zipfile

import pytest
from dark_slide.writer import pptx_writer
from dark_slide.reader.pptx_reader import PptxReader

FIXTURE = json.loads((Path(__file__).parent / "fixtures/writer-share.json").read_text())

@pytest.mark.parametrize("row", FIXTURE["cases"], ids=lambda row: row["name"])
def test_stores_pictures_once_with_stable_first_use_names(row):
    data = pptx_writer.PptxWriter().to_bytes(row["deck"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    assert [n for n in parts if n.startswith("ppt/media/")] == row["parts"]
    read = PptxReader().from_bytes(data)
    read.pop("id")
    assert read == FIXTURE["baseline"]["python"]["reads"][row["name"]]
    import re
    for name, part in parts.items():
        if not re.fullmatch(r"ppt/slides/_rels/slide\d+\.xml\.rels", name): continue
        matches = re.findall(r'Id="(rIdImage\d+)"[^>]*Target="(\.\./media/[^\"]+)"', part.decode())
        assert len({m[0] for m in matches}) == len(matches)
        assert all("ppt/" + target[3:] in parts for _, target in matches)
    if row["name"] == "noRepeat":
        assert {n: hashlib.sha256(b).hexdigest() for n,b in parts.items()} == FIXTURE["baseline"]["python"]["parts"]

def test_resets_picture_staging_on_every_write():
    writer = pptx_writer.PptxWriter()
    for row in [FIXTURE["cases"][0], FIXTURE["cases"][1], FIXTURE["cases"][0]]:
        assert writer.to_bytes(row["deck"]) == pptx_writer.PptxWriter().to_bytes(row["deck"])

def test_decodes_and_fingerprints_inline_source_only_once(monkeypatch):
    real = pptx_writer.base64.b64decode
    calls = []
    def decode(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)
    monkeypatch.setattr(pptx_writer.base64, "b64decode", decode)
    hashes = []
    real_crc = getattr(pptx_writer, "crc32", lambda b: 0)
    def fingerprint(data):
        hashes.append(1)
        return real_crc(data)
    monkeypatch.setattr(pptx_writer, "crc32", fingerprint, raising=False)
    pptx_writer.PptxWriter().to_bytes(FIXTURE["cases"][0]["deck"])
    assert len(calls) == 1
    assert len(hashes) == 1

def test_compares_bytes_even_when_fingerprints_collide(monkeypatch):
    monkeypatch.setattr(pptx_writer, "crc32", lambda b: 0, raising=False)
    data = pptx_writer.PptxWriter().to_bytes(FIXTURE["cases"][1]["deck"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [n for n in archive.namelist() if n.startswith("ppt/media/")]
        assert len(names) == 2
        assert archive.read(names[0]) != archive.read(names[1])
