"""A part as a tree of namespace-stripped nodes, and the ways to walk it."""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree

from ..archive.part_xml import parse_xml_or_none

__all__ = ["Node", "at", "body_text", "deep_text", "descendant", "descendants", "el", "parse_xml"]


class Node:
    """A namespace-stripped XML element.

    ``tails`` holds each child's trailing text, which ElementTree hangs off the
    CHILD but which belongs to this node's content — the difference matters
    only for :func:`deep_text`, and only for mixed content.
    """

    __slots__ = ("name", "attrs", "text", "children", "tails")

    def __init__(self, name: str, attrs: dict[str, str], text: str) -> None:
        self.name = name
        self.attrs = attrs
        self.text = text
        self.children: list[Node] = []
        self.tails: list[str] = []


def local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def parse_xml(xml: bytes) -> Node | None:
    """Parse to a namespace-stripped tree, or ``None`` if it will not parse or is refused."""
    root = parse_xml_or_none(xml)
    return None if root is None else convert(root)


def convert(element: ElementTree.Element) -> Node:
    attrs = {local(k): v for k, v in element.attrib.items()}
    # `<p:sldId id="256" r:id="rId2"/>` has two: the second is also kept as `:id`.
    for key, value in element.attrib.items():
        if key.endswith("}id"):
            attrs[":id"] = value
    node = Node(local(element.tag), attrs, element.text or "")
    for child in element:
        node.children.append(convert(child))
        node.tails.append(child.tail or "")
    return node


def el(node: Node | None, name: str) -> Node | None:
    """The first DIRECT child with this local name."""
    if node is None:
        return None
    for child in node.children:
        if child.name == name:
            return child
    return None


def at(node: Node | None, name: str) -> str | None:
    """An attribute by local name."""
    if node is None:
        return None
    return node.attrs.get(name)


def descendant(node: Node | None, name: str) -> Node | None:
    """The first descendant (self excluded) with this local name, depth-first."""
    if node is None:
        return None
    for child in node.children:
        if child.name == name:
            return child
        found = descendant(child, name)
        if found is not None:
            return found
    return None


def descendants(node: Node | None, name: str) -> list[Node]:
    """Every descendant (self excluded) with this local name, in document order."""
    out: list[Node] = []
    if node is None:
        return out
    for child in node.children:
        if child.name == name:
            out.append(child)
        out.extend(descendants(child, name))
    return out


def deep_text(node: Node) -> str:
    """The node's text plus every descendant's, concatenated."""
    parts = [node.text]
    for i, child in enumerate(node.children):
        parts.append(deep_text(child))
        if i < len(node.tails):
            parts.append(node.tails[i])
    return "".join(parts)


def body_text(body: Node | None) -> str:
    """A text body's words without their looks: a line for each paragraph and break.

    A field is the text it shows. Nothing but empty lines is ``""``.
    """
    lines = []
    for p in body.children if body is not None else []:
        if p.name != "p":
            continue
        line = ""
        for child in p.children:
            if child.name == "br":
                line += "\n"
            elif child.name in ("r", "fld"):
                t = el(child, "t")
                line += deep_text(t) if t is not None else ""
        lines.append(line)
    text = "\n".join(lines)
    return text if text.strip("\n") else ""
