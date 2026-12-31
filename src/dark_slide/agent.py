"""The Agent surface — the structured-tool API. Mirrors PHP ``Agent`` / TS ``Agent``.

Where the peers use static methods on a class, this is **module-level
functions**, because that is the same call shape in Python:
``Agent::toBytes($deck)`` / ``Agent.toBytes(deck)`` / ``dark_slide.to_bytes(deck)``.

Validate-then-write semantics throughout: a deck that fails validation raises
:class:`~dark_slide.exceptions.SchemaException` carrying the structured error
list, so an agent gets something it can act on rather than a stack trace.
"""

from __future__ import annotations

from importlib import resources

import os
from typing import Any

from .archive import office_template
from .exceptions import FontEmbeddingException, SchemaException
from .reader.pptx_reader import read_bounded
from .fonts.embedded_fonts import EmbeddedFonts
from .limits import archive_limits, limits_from
from .reader.pptx_reader import PptxReader
from .schema.repairer import Repairer
from .schema.schema import Schema
from .schema.validator import Validator
from .util import php_string
from .writer.pptx_writer import PptxWriter
from .lint import lint_deck

__all__ = [
    "VERSION",
    "validate",
    "validate_and_repair",
    "to_bytes",
    "write",
    "read",
    "from_bytes",
    "describe",
    "lint",
    "json_schema",
    "version",
]

#: This package's own version. Note the peers' numbers differ from each other
#: and from this one — each ships on its own registry's schedule. Feature
#: parity is asserted by the parity suite, not by a matching number.
def _installed_version() -> str:
    """This package's version, read from the INSTALLED distribution metadata.

    Not a literal. A literal is a second copy of a number that already lives in
    ``pyproject.toml``, and the two drift with nothing comparing them — which is
    the whole reason ``test_version_is_single_sourced.py`` exists. Keeping the
    literal and pinning it with a test re-syncs the copy; reading the metadata
    deletes it, so there is nothing left that CAN drift.

    ``fancy-flow-py`` is where this stopped being theoretical: it shipped
    ``__version__ = "0.1.0"`` against a 0.4.0 distribution for three releases,
    and the runtime's first outside consumer installed 0.4.0 and was told 0.1.0.

    The fallback covers a source tree that was never installed — a case where
    ``pyproject.toml`` is the only truth and no distribution exists to disagree.
    """
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as _distribution_version

    try:
        return _distribution_version("fancy-dark-slide")
    except PackageNotFoundError:  # pragma: no cover — an uninstalled source tree
        return "0.0.0+unknown"


VERSION = _installed_version()


def _make_writer(options: dict[str, Any] | None) -> PptxWriter:
    """A writer from the shared options.

    ``fonts`` embeds typefaces in the file: ``{typeface: {variant: path or
    bytes}}``, variants ``regular``, ``bold``, ``italic``, ``boldItalic``. A font
    that cannot be embedded raises :class:`FontEmbeddingException` before
    anything is written. See :mod:`dark_slide.fonts.embedded_fonts`.
    """
    opts = options or {}
    fonts = opts.get("fonts")
    return PptxWriter(
        temp_dir=opts.get("temp_dir"),
        allow_http_images=bool(opts.get("allow_http_images", False)),
        allow_local_images=opts.get("allow_local_images", False),
        fonts=EmbeddedFonts.from_options(fonts) if isinstance(fonts, (dict, list)) and len(fonts) > 0 else None,
        max_link_length=limits_from(opts)["maxLinkLength"],
    )


def _assert_valid(deck: Any) -> None:
    errors = Validator().validate(deck)
    if errors:
        raise SchemaException(
            "Deck failed schema validation. Call validate_and_repair() for a recoverable form.",
            errors,
        )


def validate(deck: Any) -> list[dict[str, Any]]:
    """Validate a deck without writing. An empty list means it is writable.

    Pair it with :func:`json_schema` when registering an LLM tool so the model
    gets field hints before it emits, not after.
    """
    return Validator().validate(deck)


def validate_and_repair(deck: Any) -> dict[str, Any]:
    """Validate, then apply heuristic repairs. Returns ``{ok, schema, errors}``.

    * ``ok=True, errors=[]`` — the deck was already valid; ``schema`` is it.
    * ``ok=True, errors=[]`` after repair — ``schema`` is the repaired deck.
    * ``ok=False`` — ``errors`` is what repair could not fix. Hand it back to
      the agent; it is written to be actionable.
    """
    errors = validate(deck)
    if not errors:
        return {"ok": True, "schema": deck, "errors": []}
    repaired = Repairer().repair(deck)
    remaining = validate(repaired)
    return {"ok": not remaining, "schema": repaired, "errors": remaining}


def to_bytes(deck: Any, options: dict[str, Any] | None = None) -> bytes:
    """The ``.pptx`` bytes for a deck. No temp file, no disk.

    Options: ``temp_dir`` (accepted for signature parity; unused, since the
    archive is built in memory), ``allow_http_images`` (default ``False``),
    ``allow_local_images`` (default ``False``; ``True``, a folder or a list of
    folders lets the deck's pictures come from local files) and
    ``limits``, of which ``maxLinkLength`` applies here: a longer ``href`` is
    left out.
    """
    _assert_valid(deck)
    return _make_writer(options).to_bytes(deck)


def write(deck: Any, path: str | os.PathLike[str], options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Write a deck to disk. Returns ``{path, bytes, slides}``.

    **Synchronous**, like PHP's. The Node port's ``write`` is async only
    because a browser has no synchronous filesystem; Python has one, so
    there is nothing to await.
    """
    _assert_valid(deck)
    return _make_writer(options).write(deck, os.fspath(path))


def read(
    data: bytes | bytearray | str | os.PathLike[str], options: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Read a ``.pptx`` back into the deck schema, from bytes OR a path.

    Every field this package writes and the file holds comes back. What another
    program put there comes back where the schema has a field for exactly that;
    anything else is left out, never raised.

    ``limits`` changes what an untrusted file can make this do; the defaults are
    safe, and :mod:`dark_slide.limits` lists them all::

        dark_slide.read(path, {"limits": {"maxArchiveBytes": 200_000_000}})
    """
    return PptxReader().read(data, options)


def convert_template(
    bytes_or_path: bytes | bytearray | str | os.PathLike[str],
    to: str | None = None,
    options: dict[str, Any] | None = None,
) -> bytes:
    """Turn a PowerPoint ``.potx`` template into its ``.pptx`` twin, or back.
    ``to`` is ``"document"``, ``"template"``, or None to flip. Mirrors PHP
    ``Agent::convertTemplate()``.

    Only the main part's content-type value in ``[Content_Types].xml`` is
    rewritten; every other member is copied as its original zip record, byte
    for byte. Macro-enabled packages (.potm, .pptm) are refused, and so are
    OpenDocument presentations: dark-slide does not read them.

    Raises ``OfficeTemplateRefused`` and ``ArchiveRefused``.
    """
    limits = limits_from(options)
    if isinstance(bytes_or_path, (bytes, bytearray)):
        data = bytes(bytes_or_path)
    else:
        data = read_bounded(os.fspath(bytes_or_path), limits["maxArchiveBytes"])
    return office_template.convert(data, to, archive_limits(limits))


def from_bytes(data: bytes | bytearray, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Alias for :func:`read` restricted to bytes. Mirrors the Node port."""
    return PptxReader().from_bytes(bytes(data), options)


def lint(deck: Any) -> list[dict[str, Any]]:
    """Layout problems that will show on the slides, read-only. Mirrors PHP ``Agent::lint``.

    Hand the findings back to the agent that built the deck and let it write
    again; see ``lint.py`` for the metrics.
    """
    return lint_deck(deck)


def describe(deck: Any) -> str:
    """A plain-text summary — title, theme, slide count, element counts.

    Exists so an agent tool can answer "what is in this deck?" without the
    model paying for the full JSON.
    """
    def get(container: Any, key: str, default: Any) -> Any:
        """``$container[$key] ?? $default`` — null and absent are the same."""
        if not isinstance(container, dict):
            return default
        value = container.get(key)
        return default if value is None else value

    title = php_string(get(deck, "title", "Untitled"))
    theme_name = php_string(get(get(deck, "theme", {}), "name", Schema.DEFAULT_THEME_NAME))
    slides = get(deck, "slides", [])
    slides = slides if isinstance(slides, list) else []

    element_counts: dict[str, int] = {}
    for slide in slides:
        elements = get(slide, "elements", [])
        if not isinstance(elements, list):
            continue
        for element in elements:
            element_type = php_string(get(element, "type", "unknown"))
            element_counts[element_type] = element_counts.get(element_type, 0) + 1

    lines = [f"Deck: {title}", f"Theme: {theme_name}", f"Slides: {len(slides)}"]
    if element_counts:
        lines.append(
            "Elements: " + ", ".join(f"{n} {kind}" for kind, n in element_counts.items())
        )

    return "\n".join(lines)


def json_schema() -> dict[str, Any]:
    """JSON Schema for the deck, for LLM tool-use registration."""
    return Schema.json_schema()


def version() -> str:
    return VERSION


def guide() -> str:
    """The agent guide: what makes this kind of file professional, and the schema
    idioms that produce it. Give it to a model with the schema; it works with any
    agent loop. Byte-identical to the PHP package's agent-guide/professional-decks.md
    (tests/test_agent_guide.py pins the hash)."""
    return resources.files(__package__).joinpath("agent_guide.md").read_text("utf-8")
