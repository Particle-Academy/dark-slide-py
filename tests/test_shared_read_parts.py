"""Shared parts are parsed once; their limits and slide-specific colours remain local."""
from __future__ import annotations

import io
import re
import zipfile
from typing import Any

import pytest

from dark_slide import to_bytes
from dark_slide.reader import pptx_reader as reader_module
from dark_slide.reader.pptx_reader import PptxReader


def parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def packed(entries: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_STORED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return stream.getvalue()


def shared(notes: str = "Shared notes", points: int = 2) -> dict[str, bytes]:
    entries = parts(to_bytes({"id": "shared", "title": "Shared parts", "theme": {"name": "default"}, "slides": [
        {"id": f"s{i}", "layout": "blank", "notes": notes, "elements": [{"id": f"chart-{i}", "type": "chart",
          "x": .1, "y": .1, "w": .8, "h": .6, "option": {"xAxis": {"data": [f"Point {n}" for n in range(1, points + 1)]},
          "series": [{"type": "bar", "data": list(range(1, points + 1))}]}}]} for i in range(1, 4)]}))
    for i in range(1, 4):
        name = f"ppt/slides/_rels/slide{i}.xml.rels"
        entries[name] = re.sub(rb"charts/chart\d+\.xml", b"charts/chart1.xml",
                               re.sub(rb"notesSlides/notesSlide\d+\.xml", b"notesSlides/notesSlide1.xml", entries[name]))
    return entries


def watch(monkeypatch: pytest.MonkeyPatch, entries: dict[str, bytes]) -> dict[str, int]:
    counts = {"notes": 0, "chart": 0}
    original = reader_module._parse_xml
    def counted(data: bytes) -> Any:
        for label, name in (("notes", "ppt/notesSlides/notesSlide1.xml"), ("chart", "ppt/charts/chart1.xml")):
            if data == entries[name]:
                counts[label] += 1
        return original(data)
    monkeypatch.setattr(reader_module, "_parse_xml", counted)
    return counts


def test_shared_parts_are_parsed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = shared()
    counts = watch(monkeypatch, entries)
    for slide in PptxReader().from_bytes(packed(entries))["slides"]:
        assert slide["notes"] == "Shared notes"
        assert slide["elements"][0]["option"]["series"][0]["data"] == [1, 2]
    assert counts == {"notes": 1, "chart": 1}


def test_malformed_parts_are_cached_without_changing_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = shared()
    entries["ppt/notesSlides/notesSlide1.xml"] = b"<notes>"
    entries["ppt/charts/chart1.xml"] = b"<chart>"
    counts = watch(monkeypatch, entries)
    for slide in PptxReader().from_bytes(packed(entries))["slides"]:
        assert "notes" not in slide
        assert slide["elements"] == []
    assert counts == {"notes": 1, "chart": 1}


def test_shared_chart_uses_each_slides_colour_map(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = shared()
    theme = entries["ppt/theme/theme1.xml"]
    for slot, value in (("accent1", "111111"), ("accent2", "222222")):
        theme = re.sub(fr"<a:{slot}>.*?</a:{slot}>".encode(), fr'<a:{slot}><a:srgbClr val="{value}"/></a:{slot}>'.encode(), theme, flags=re.S)
    entries["ppt/theme/theme1.xml"] = theme
    entries["ppt/charts/chart1.xml"] = re.sub(rb'<a:srgbClr val="[0-9A-Fa-f]+"\s*/>', b'<a:schemeClr val="accent1"/>', entries["ppt/charts/chart1.xml"])
    slide = entries["ppt/slides/slide2.xml"]
    mapping = b'<p:clrMapOvr><a:overrideClrMapping accent1="accent2"/></p:clrMapOvr>'
    entries["ppt/slides/slide2.xml"] = re.sub(rb"<p:clrMapOvr>.*?</p:clrMapOvr>", mapping, slide, flags=re.S) if b"<p:clrMapOvr>" in slide else slide.replace(b"</p:sld>", mapping + b"</p:sld>")
    counts = watch(monkeypatch, entries)
    slides = PptxReader().from_bytes(packed(entries))["slides"]
    assert [s["elements"][0]["option"]["series"][0]["itemStyle"]["color"] for s in slides] == ["#111111", "#222222", "#111111"]
    assert counts["chart"] == 1


def test_cache_is_reset_for_the_next_read() -> None:
    reader = PptxReader()
    assert reader.from_bytes(packed(shared("First")))["slides"][0]["notes"] == "First"
    assert reader.from_bytes(packed(shared("Second")))["slides"][0]["notes"] == "Second"


def test_blank_points_are_charged_for_each_reference() -> None:
    entries = shared(points=1)
    entries["ppt/charts/chart1.xml"] = re.sub(rb'(<c:val>.*?<c:ptCount val=")\d+("\s*/?>)', rb'\g<1>3\2', entries["ppt/charts/chart1.xml"], count=1, flags=re.S)
    slides = PptxReader().from_bytes(packed(entries), {"limits": {"maxBlankChartPoints": 1}})["slides"]
    assert [s["elements"][0]["option"]["series"][0]["data"] for s in slides] == [[1, 0], [1], [1]]


def test_archive_is_charged_on_each_reference(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = shared()
    original = reader_module.SourceArchive.read
    calls: list[tuple[str, bool]] = []
    def counted(self: Any, name: str, again: bool = False) -> bytes | None:
        calls.append((name, again))
        return original(self, name, again)
    monkeypatch.setattr(reader_module.SourceArchive, "read", counted)
    PptxReader().from_bytes(packed(entries))
    for name in ("ppt/notesSlides/notesSlide1.xml", "ppt/charts/chart1.xml"):
        assert calls.count((name, True)) == 3
