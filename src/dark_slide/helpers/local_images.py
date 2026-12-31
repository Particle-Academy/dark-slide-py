"""Which pictures a deck may take from this computer's disk.

A deck is written by a model, a user or another program, and its picture
addresses are part of it. So an address in a deck never opens a file unless the
app that runs the writer said so, and said from where. The PHP package follows
the same rules; ``tests/pptx/local-image-policy.json`` is shared.
"""

from __future__ import annotations

import os
import re
from typing import Any

from .image_fit import image_mime, image_size

_SLASHES = ("/", chr(92))
_DRIVE = re.compile(r"^[A-Za-z]:[/\\]")

#: What a picture of each kind the writer can embed starts with. Longer than
#: ``image_mime`` asks for, because two or three bytes also start other files.
_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),
}


class LocalImages:
    """The app's answer to ``allow_local_images``.

    ``False`` (the default) opens nothing. ``True`` opens any local picture. A
    folder, or a list of folders, opens pictures that really are inside one:
    ``..`` and links are followed first and the result is what counts. A relative
    name is looked up in the first folder.
    """

    def __init__(self, allow: Any = False) -> None:
        self._any = allow is True
        self._folders: list[str] = []
        if allow is None or isinstance(allow, bool):
            return
        for folder in allow if isinstance(allow, (list, tuple)) else [allow]:
            name = os.fsdecode(folder) if isinstance(folder, (str, os.PathLike)) else ""
            if name == "" or "\0" in name:
                raise ValueError("allow_local_images must be True, False, a folder or a list of folders.")
            self._folders.append(os.path.realpath(name))

    def load(self, src: str) -> dict[str, Any] | None:
        """``{bytes, mime}`` of the picture ``src`` names, or None.

        None is the one answer for a file that is not allowed, not there, not
        readable and not a picture, so a deck cannot be used to ask which files
        exist.
        """
        if not self._any and not self._folders:
            return None
        path = _path_of(src)
        if path is None:
            return None
        if self._folders and not path.startswith(_SLASHES) and not _DRIVE.match(path):
            path = os.path.join(self._folders[0], path)
        # Looking up a name on another computer makes Windows sign in there, so
        # it needs a folder on another computer that the app listed.
        network = any(_is_network(folder) for folder in self._folders)
        if _is_network(path) and not network:
            return None
        try:
            real = os.path.realpath(path)
            if _is_network(real) and not network:
                return None
            if not self._any and not any(_inside(real, folder) for folder in self._folders):
                return None
            if not os.path.isfile(real):
                return None
            with open(real, "rb") as handle:
                payload = handle.read()
        except (OSError, ValueError):
            return None
        mime = picture_mime(payload)

        return None if mime is None else {"bytes": payload, "mime": mime}


def picture_mime(payload: bytes) -> str | None:
    """The MIME type when the bytes are a picture the writer can embed, by content."""
    mime = image_mime(payload)
    if mime in _SIGNATURES and payload.startswith(_SIGNATURES[mime]) and image_size(payload) is not None:
        return mime

    return "image/svg+xml" if _is_svg(payload) else None


def _path_of(src: str) -> str | None:
    """The file name in a picture address, or None when it holds none."""
    path = src
    if src.startswith("file://"):
        path = src[7:]
        if os.name == "nt" and path.startswith("/") and _DRIVE.match(path[1:]):
            path = path[1:]
        elif path != "" and not path.startswith(_SLASHES) and not _DRIVE.match(path):
            path = "//" + path  # file://host/share
    elif "://" in src:
        return None

    return None if path == "" or "\0" in path else path


def _is_network(path: str) -> bool:
    return len(path) > 1 and path[0] in _SLASHES and path[1] in _SLASHES


def _inside(real: str, folder: str) -> bool:
    try:
        return os.path.normcase(os.path.commonpath([real, folder])) == os.path.normcase(folder)
    except ValueError:  # another drive
        return False


def _is_svg(payload: bytes) -> bool:
    """Whether the root element is ``<svg>``, past a declaration, comments and a doctype."""
    at = 3 if payload.startswith(b"\xef\xbb\xbf") else 0
    while True:
        while payload[at : at + 1].isspace():
            at += 1
        if payload.startswith(b"<?", at):
            end = payload.find(b"?>", at)
            skip = 2
        elif payload.startswith(b"<!--", at):
            end = payload.find(b"-->", at + 4)
            skip = 3
        elif payload[at : at + 9].upper() == b"<!DOCTYPE":
            end = payload.find(b">", at)
            # One that declares its own entities could name other files.
            if b"[" in payload[at : max(end, at)]:
                return False
            skip = 1
        else:
            after = payload[at + 4 : at + 5]
            return payload.startswith(b"<svg", at) and (after.isspace() or after in (b">", b"/"))
        if end < 0:
            return False
        at = end + skip
