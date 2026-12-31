"""A picture address in a deck opens no file the app did not allow."""

from __future__ import annotations

import base64
import io
import json
import os
import zipfile
from pathlib import Path

import pytest

import dark_slide

MARKER = b"TOP-SECRET-MARKER-41"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)
ROUTES = ["element", "background", "chart"]


def _deck(src: str, route: str = "element") -> dict:
    box = {"x": 0.1, "y": 0.1, "w": 0.5, "h": 0.5}
    slide: dict = {"id": "s1", "layout": "blank", "elements": []}
    if route == "element":
        slide["elements"] = [{"id": "e1", "type": "image", "src": src, **box}]
    elif route == "background":
        slide["background"] = {"image": src}
    else:
        slide["elements"] = [{"id": "c1", "type": "chart", "mode": "image", "image": src, "option": {}, **box}]
    return {"id": "d1", "title": "T", "theme": {"name": "default"}, "slides": [slide]}


def _parts(src: str, route: str = "element", **options: object) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(dark_slide.to_bytes(_deck(src, route), options))) as package:
        return {name: package.read(name) for name in package.namelist()}


def _media(src: str, route: str = "element", **options: object) -> list[bytes]:
    return [data for name, data in _parts(src, route, **options).items() if name.startswith("ppt/media/")]


@pytest.fixture
def folder(tmp_path):
    inside = tmp_path / "pictures"
    inside.mkdir()
    (inside / "logo.png").write_bytes(PNG)
    (inside / "notes.png").write_bytes(MARKER)
    (tmp_path / "secret.env").write_bytes(MARKER)
    (tmp_path / "outside.png").write_bytes(PNG)
    (tmp_path / "pictures-private").mkdir()
    (tmp_path / "pictures-private" / "logo.png").write_bytes(PNG)
    return inside


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("name", ["secret.env", "outside.png"])
@pytest.mark.parametrize("prefix", ["", "file://"])
def test_a_deck_opens_no_local_file_by_default(folder, route, name, prefix):
    parts = _parts(prefix + str(folder.parent / name), route)

    assert not [name for name in parts if name.startswith("ppt/media/")]
    assert not any(MARKER in data for data in parts.values())


@pytest.mark.parametrize("route", ["element", "background"])
def test_true_opens_a_local_picture(folder, route):
    assert _media(str(folder / "logo.png"), route, allow_local_images=True) == [PNG]


def test_the_picture_of_a_chart_is_only_ever_sent_inside_the_deck(folder):
    assert _media(str(folder / "logo.png"), "chart", allow_local_images=True) == []


def test_a_file_that_is_no_picture_is_never_embedded(folder):
    for path in (folder.parent / "secret.env", folder / "notes.png"):
        assert _media(str(path), allow_local_images=True) == []


@pytest.mark.parametrize(
    "payload",
    [b"GIF is a word", b"\xff\xd8 not a jpeg", b"BMARKER", b"RIFF....text", b"\x89PNG\r\n\x1a\n password=1", b"<config><svg/></config>", b"<svgx/>", b"<!--"],
)
def test_bytes_that_only_start_like_a_picture_are_refused(folder, payload):
    (folder / "odd.png").write_bytes(payload)

    assert _media(str(folder / "odd.png"), allow_local_images=True) == []


def test_an_svg_is_known_by_its_root_element(folder):
    svg = b'\xef\xbb\xbf<?xml version="1.0"?>\n<!-- a --><!DOCTYPE svg>\n<svg xmlns="http://www.w3.org/2000/svg"/>'
    (folder / "a.svg").write_bytes(svg)
    (folder / "b.svg").write_bytes(b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg>&x;</svg>')

    assert _media(str(folder / "a.svg"), allow_local_images=str(folder)) == [svg]
    assert _media(str(folder / "b.svg"), allow_local_images=str(folder)) == []


@pytest.mark.parametrize("as_list", [False, True])
def test_a_folder_opens_only_what_is_inside_it(folder, as_list):
    allow = [folder, str(folder.parent / "not-there")] if as_list else str(folder)

    assert _media(str(folder / "logo.png"), allow_local_images=allow) == [PNG]
    assert _media("file://" + str(folder / "logo.png"), allow_local_images=allow) == [PNG]
    for outside in (
        folder.parent / "outside.png",
        folder / ".." / "outside.png",
        folder.parent / "pictures-private" / "logo.png",
    ):
        assert _media(str(outside), allow_local_images=allow) == []


def test_a_link_out_of_the_folder_is_followed_before_it_is_judged(folder):
    try:
        os.symlink(folder.parent / "outside.png", folder / "link.png")
    except OSError:
        pytest.skip("this account may not create symbolic links")

    assert _media(str(folder / "link.png"), allow_local_images=str(folder)) == []


POLICY = json.loads((Path(__file__).parent / "pptx" / "local-image-policy.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", POLICY["cases"], ids=lambda case: case["id"])
def test_the_rules_shared_with_the_php_package(tmp_path, monkeypatch, case):
    pictures = {name: base64.b64decode(data) for name, data in POLICY["pictures"].items()}
    for name, data in {
        "allowed/red.png": pictures["red"],
        "allowed/marker.png": MARKER,
        "outside/blue.png": pictures["blue"],
        "allowed-too/blue.png": pictures["blue"],
        "here/red.png": pictures["blue"],
    }.items():
        file = tmp_path / name
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(data)
    (tmp_path / "allowed" / "nested").mkdir()
    monkeypatch.chdir(tmp_path / "here")

    def real(value):
        return value.replace("@", tmp_path.as_posix() + "/")

    scope = case["scope"]
    if isinstance(scope, list):
        scope = [real(folder) for folder in scope]
    elif isinstance(scope, str) and scope != "omitted":
        scope = real(scope)
    options = {} if scope == "omitted" else {"allow_local_images": scope}
    wanted = [] if case["picture"] is None else [pictures[case["picture"]]]

    assert _media(real(case["src"]), **options) == wanted


def test_an_empty_list_opens_nothing(folder):
    assert _media(str(folder / "logo.png"), allow_local_images=[]) == []


@pytest.mark.parametrize("allow", ["", [""], 1, [None], {"a": "b"}])
def test_an_unclear_answer_is_an_error_not_a_guess(allow):
    with pytest.raises(ValueError, match="allow_local_images"):
        dark_slide.to_bytes(_deck("x.png"), {"allow_local_images": allow})


def test_a_missing_and_a_refused_file_give_the_same_slide(folder):
    refused = str(folder.parent / "secret.env")
    missing = str(folder.parent / "nothing.env")

    def slide(src: str, **options: object) -> bytes:
        return _parts(src, **options)["ppt/slides/slide1.xml"].replace(src.encode(), b"SRC")

    for allow in (False, True, str(folder)):
        assert slide(refused, allow_local_images=allow) == slide(missing, allow_local_images=allow)


@pytest.mark.parametrize("src", ["\\\\host\\share\\a.png", "//host/share/a.png", "/\\host/share/a.png", "file:////host/share/a.png", "file://host/share/a.png"])
def test_a_name_on_another_computer_is_never_looked_up(monkeypatch, src):
    from dark_slide.helpers import local_images

    looked: list[str] = []
    monkeypatch.setattr(local_images.os.path, "realpath", lambda path: looked.append(path) or path)

    assert local_images.LocalImages(True).load(src) is None
    assert looked == []


def test_write_takes_the_option_too(folder, tmp_path):
    out = tmp_path / "deck.pptx"
    dark_slide.write(_deck(str(folder / "logo.png")), out, {"allow_local_images": folder})

    with zipfile.ZipFile(out) as package:
        assert package.read("ppt/media/image1.png") == PNG


def test_a_picture_sent_inside_the_deck_still_works():
    assert _media("data:image/png;base64," + base64.b64encode(PNG).decode()) == [PNG]
