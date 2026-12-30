"""One slide's raw XML in an otherwise ordinary package.

So the reader can be asked about files this writer would never produce. The cases
live in ``tests/pptx/read-back-cases.json``, which the PHP and Node engines run too.
"""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import dark_slide

CASES_FILE = Path(__file__).resolve().parent / "pptx" / "read-back-cases.json"
CASES: list[dict[str, Any]] = json.loads(CASES_FILE.read_text(encoding="utf-8"))["cases"]


def read_back_bytes(case: dict[str, Any]) -> bytes:
    slide = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld'
        ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        ' xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
        ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
        ' xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main"'
        ' xmlns:ds="urn:particle-academy:dark-slide">'
        "<p:cSld>" + case.get("background", "") + '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
        "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>"
        + case["tree"] + "</p:spTree></p:cSld>" + case.get("tail", "") + "</p:sld>"
    )
    rels = "".join(
        f'<Relationship Id="{r["id"]}" Type="{r["type"]}" Target="{r["target"]}"'
        + (f' TargetMode="{r["mode"]}"' if r.get("mode") else "")
        + "/>"
        for r in case.get("rels", [])
    )
    base = dark_slide.to_bytes({
        "id": "base", "title": "Base", "theme": {"name": "default"},
        "slides": [{"id": "s1", "layout": "blank", "elements": []}],
    })
    with zipfile.ZipFile(io.BytesIO(base)) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    rels_part = "ppt/slides/_rels/slide1.xml.rels"
    parts["ppt/slides/slide1.xml"] = slide.encode("utf-8")
    parts[rels_part] = parts[rels_part].replace(b"</Relationships>", rels.encode("utf-8") + b"</Relationships>")
    for name, payload in case.get("media", {}).items():
        parts["ppt/media/" + name] = base64.b64decode(payload)
    for name, text in case.get("parts", {}).items():
        parts[name] = text.encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return out.getvalue()
