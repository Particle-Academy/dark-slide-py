# dark-slide

## User-supplied contents

Pass bytes for document contents, not a string pathname. The typed byte readers
already keep those inputs separate; their behavior is unchanged. The shared
guide also documents the PHP host's explicit source selection.

[![Fancified](art/fancified.svg)](https://particle.academy)

Zero-dependency `.pptx` writer + reader for agentic deck creation. The Python
mirror of the PHP [`particle-academy/dark-slide`](https://github.com/Particle-Academy/dark-slide)
and Node [`@particle-academy/dark-slide`](https://github.com/Particle-Academy/dark-slide-js)
— same deck in, same `.pptx` out.

"Same" is a test result here, not a claim. The suite drives the PHP writer as a
subprocess and asserts this port emits **byte-identical OOXML parts** for every
fixture, so a deck rendered by the PHP backend and one rendered by the Python
backend are the same document.

The deck schema is identical to
[`@particle-academy/fancy-slides`](https://github.com/Particle-Academy/fancy-slides),
so a `fancy-slides` DeckEditor deck exports to PowerPoint with no translation.

```python
import dark_slide

deck = {
    "id": "d1",
    "title": "Quarterly Review",
    "theme": {"name": "default"},
    "slides": [
        {
            "id": "s1",
            "layout": "title",
            "elements": [
                {"id": "t1", "type": "text", "x": 0.1, "y": 0.4, "w": 0.8, "h": 0.2,
                 "content": "# Q3 Results", "format": "markdown"},
            ],
        }
    ],
}

payload = dark_slide.to_bytes(deck)      # bytes, no disk
dark_slide.write(deck, "deck.pptx")      # {'path': ..., 'bytes': ..., 'slides': 1}
```

---

<!-- fancy-agents-note:start -->
> **For agents.** This package is listed on the Fancy MCP catalog server at
> `https://ui.particle.academy/mcp` (streamable HTTP, no API key; MCP id `fancy-ui`),
> with install commands and docs, alongside the rest of the kit. How an agent
> installs and uses this package is in [AGENTS.md](https://github.com/Particle-Academy/dark-slide-py/blob/main/AGENTS.md).
<!-- fancy-agents-note:end -->

## The deck

A deck is a plain `dict`. That is a decision, not a shortcut: the input is loose
agent JSON and the **validator** is the gate. A dataclass would move the gate
into a constructor and reject exactly the sloppy input `validate_and_repair()`
exists to rescue. `dark_slide.schema.types` ships `TypedDict`s for editor
support; nothing enforces them at runtime.

```
Deck
├── id, title                  required
├── theme                      required; { name, colors?, fonts?, defaultTransition? }
├── metadata?                  { author?, created?, modified?, ... }
└── slides[]                   required
    ├── id, elements[]         required
    ├── layout?                blank | title | title-content | two-column
    │                          | section-divider | image-text | text-image | quote
    ├── background?            { color? } | { gradient? } | { image? }
    ├── transition?            { kind: none|fade|slide|zoom, duration?, direction? }
    ├── notes?                 speaker notes (one paragraph per line)
    └── narration?             opaque to the writer; for TTS pipelines
```

Every element carries `id`, `type`, and `x` / `y` / `w` / `h` as **0..1
fractions of the slide** — never pixels, never EMU. Optional on any element:
`rotation`, `z`, `hidden`, `href` (a whole-element hyperlink), and `animation`.

| `type` | Renders as | Key fields |
|---|---|---|
| `text` | a styled text box | `content`, `format` (`plain` \| `markdown`), `style` |
| `image` | an embedded picture | `src` (data URI; a local file or http with opt-in), `fit`, `crop`, `alt` |
| `shape` | preset geometry | `shape` (`rect`, `rounded-rect`, `ellipse`, `triangle`, `line`, `arrow`), `fill`, `stroke`, `strokeWidth`, `dashed` |
| `code` | highlighted mono runs on a dark fill | `code`, `language` |
| `table` | a real `<a:tbl>` | `columns` (`{key, label}`), `rows` |
| `chart` | a native OOXML chart, or a pre-rendered picture | `option` (ECharts-shaped), `mode`, `image` |
| `embed` | a `[embed: …]` placeholder — PPTX has no equivalent | `src` |

`format: "markdown"` on a text element turns on inline runs: `**bold**`,
`__bold__`, `*italic*`, `` `code` ``, plus `#`/`##`/`###` headings and `- ` / `* `
bullets at the start of a line. Everything else is literal.

---

## The Agent API

Module-level functions — the same call shape as the peers' static methods.

| | |
|---|---|
| `validate(deck)` | `[]` when writable, else `[{path, expected, got, value, hint}, …]` |
| `validate_and_repair(deck)` | `{ok, schema, errors}` — heuristic repairs, never mutates the input |
| `to_bytes(deck, options=None)` | `bytes` |
| `write(deck, path, options=None)` | `{path, bytes, slides}` — **synchronous** |
| `read(data, options=None)` | a deck, from **bytes or a path**; `options` holds the [limits](#limits) |
| `from_bytes(data, options=None)` | the bytes-only alias |
| `describe(deck)` | a plain-text summary for an agent tool |
| `json_schema()` | JSON Schema, for LLM tool registration |
| `version()` / `__version__` | this package's version |

Write options: `temp_dir` (accepted for signature parity; the archive is built
in memory), `allow_http_images` and `allow_local_images`, **both `False` by
default**. A deck is somebody's input, so a picture address in it makes no
request and opens no file unless your app allows it. Pass the folder your
pictures are in, or a list of folders:

```python
dark_slide.to_bytes(deck, {"allow_local_images": "/srv/app/pictures"})
```

A relative name is looked up in the first folder. `..` and links are followed first, and the file must really be inside the folder
and be a picture. `True` allows any local picture; use it only for decks your own
code writes. A picture that is not allowed becomes an `[image: …]` placeholder.

Validation is deliberately liberal — missing optional fields, unknown keys and
unrecognised layouts all pass. Only what the writer cannot recover from is an
error, and the error list is shaped to be handed straight back to an agent:

```python
result = dark_slide.validate_and_repair(agent_output)
if not result["ok"]:
    return result["errors"]          # actionable, per-field
payload = dark_slide.to_bytes(result["schema"])
```

`read()` returns every field this package writes and the file holds: position,
order, `rotation`, `href`, picture `fit` / `crop` / `alt`, transitions,
animations, text and table styling, and code blocks as `code`. The file does not
hold deck and slide ids, `theme.name`, `theme.slideWidth`, `narration`, slide
`metadata`, a background's `imageFit`, or an element's `z`, `locked` and
`hidden`. With another program's file it is best-effort. Constructs it cannot
model are **skipped, never raised** — a deck out of
PowerPoint always contains several, and failing the whole import over one of
them is the wrong trade for a tool an agent drives.

**Files from other programs.** A deck states lengths on a canvas 1920 wide, so a
length is read as its share of the slide it is on: 18pt on PowerPoint's 13.33 inch
slide is `fontSize: 36`. The slide this package writes is always 10 inches wide, with
the shape the deck has. Colours given by the theme's names read as the colours
they stand for, with `lumMod`, `lumOff`, `tint`, `shade` and `alpha` applied. What a
shape takes from a style, a placeholder or the master (its size of type, for one)
is not looked up, and is left out.

A `direction`, on a slide transition, a fly-in and a wipe alike, is the side it
comes from: `left` = from the left edge, `right` = from the right edge, `up` =
from the bottom edge moving up, `down` = from the top edge moving down.

`read()` is a **pure function of its bytes.** The same `.pptx` read twice — in
the same second or a year apart, on this machine or another — returns an
identical structure, down to every generated id, so reads can be stored and
diffed: two reads of unchanged bytes diff to nothing. The deck `id` is
`imported-<crc32 of the deck>`, and an element whose `<p:cNvPr>` carries no
`name` to borrow one from gets `imported-<slide>-<nth>` from its position in the
file. The CRC-32 is taken over the **deck this returns**, not over the package bytes.
That distinction is the whole point: a digest of bytes identifies a
*serialisation*, and two serialisations of one deck are never byte-equal — a
re-save rewrites `ppt/slides/slideN.xml` for a deck carrying a shape or a code
block, quite apart from the save timestamp. So the guarantee is:

> **Any two byte layouts that read to the same structure get the same id.**

Read that precisely. It does **not** say that a file from another producer and
one of ours "of the same deck" share an id — that holds only as far as `read()`
normalises them to the same structure, which is not promised.

Before 0.3.1 the first came from `time.time()` and the second from `random.randint()`. 0.3.1 and 0.3.2
both derived it from the package bytes, which is why 0.3.3 is the third attempt
at one defect.

### What is lost without a word

These changes happen without a word: no error, and nothing in the result says so.
If one matters to your app, keep the original file, and show a deck you did not
write as read-only.

In a deck this package wrote itself:

- An SVG picture with `contain`, `cover` or `scale-down` is stretched, and reads as `fill`.
- A background's `imageFit` is ignored: the picture is stretched.
- `weight` is bold or not. 600 comes back as 700; 300 and 500 are lost.
- An `accentBar` at the top or bottom becomes one at the left.
- An outline, an accent bar and the fill or rules of a table cell are written solid, however see-through they were.

In a deck from another program:

- Everything on the master and the layout: a template comes back without its artwork.
- Shapes other than `rect`, `rounded-rect`, `ellipse`, `triangle`, `line` and `arrow`, connectors, SmartArt, ink and comments. A shape with words keeps the words.
- A gradient or pattern becomes its first or foreground colour. A picture as a fill is no fill.
- Colours and sizes a shape, a placeholder or a table takes from a style. Text that states no size or colour is written at 28 pixels in the deck's text colour, and a shape that states no outline gets one in the accent colour.
- A link, colour, size or typeface on part of a text. The text takes the look of its first words.
- The sizes of text in a chart.
- Numbering starts again after an item with a line break in it, and its later lines lose their indent.
- Shadows and other effects, and transitions other than fade, push and circle and entrances other than fade, fly-in, zoom and wipe.
- The size of the slide. It is written 10 inches wide, in the same shape.

### PowerPoint templates (.potx)

A `.potx` is a `.pptx` whose main part is declared a template. `read()` reads
one exactly as its twin and adds `"sourceKind": "template"` (the deck `id` is
unchanged by it). A presentation read has no `sourceKind` key.

```python
dark_slide.read("brand.potx")["sourceKind"]   # "template"
dark_slide.convert_template("brand.potx")     # .pptx bytes ("document" | "template" | None = flip)
```

```
dark-slide template:convert brand.potx brand.pptx
python -m dark_slide template:convert deck.pptx deck.potx --to=template
```

Only the content-type value in `[Content_Types].xml` changes; every other zip
member is copied as its original record. Refused with `OfficeTemplateRefused`
(constant `reason`): `.potm` (`macro_enabled`), another family's template
(`family_mismatch`). The bounded archive guard runs first and raises
`ArchiveRefused` (a `ValueError`) for bombs and unsafe names. `.otp` / `.odp`
are not handled: there is no ODF presentation reader.

---

### Limits

A file can come from anyone, so a read is bounded. Every bound is yours to set:
raise one for files you trust, lower one to be stricter.

```python
deck = dark_slide.read("huge.pptx", {"limits": {"maxArchiveBytes": 200_000_000}})
```

| Limit | Default | Past it |
| --- | --- | --- |
| `maxArchiveBytes` | 67108864 | the file is refused: its size |
| `maxEntries` | 16384 | the file is refused: how many parts it holds |
| `maxPartBytes` | 67108864 | the file is refused: one part, expanded |
| `maxExpandedBytes` | 268435456 | the file is refused: stored expanded parts plus additional content uses and derived text beyond what its source stores |
| `maxCompressionRatio` | 1000 | the file is refused: how much a part expands |
| `maxAttributes` | 256 | the file is refused: attributes on one XML element |
| `maxNamespaceLookups` | 250000000 | the file is refused: namespace declarations in scope, added up over its elements and attributes |
| `maxGroupDepth` | 32 | what is in a deeper group is left out |
| `maxLinkLength` | 8192 | the link is left out, by the writer too |
| `maxCodeCharacters` | 500000 | later code blocks in the file read as text |
| `maxCodeLineLength` | 5000 | the code block reads as text |
| `maxCodeLanguageLength` | 64 | the code block reads as text |
| `maxBlankChartPoints` | 100000 | points the file claims but does not hold are left out |
| `maxAnimationDepth` | 4 | an effect nested deeper below its click is left out |

The expanded-byte budget is shared across the whole file. A stored part
counts once; additional uses as content (including notes and charts)
count again. Borrowing cached layout, master or theme metadata adds no byte
charge. Chart text derived beyond the text stored in that series shares
the same budget. Counts start fresh for each read.

A picture used many times is encoded once and held once in memory per read;
its uses share the same data URI and add no repeated-byte charge. An app
that serializes the deck as JSON writes that picture out at every use.
If you do that with files from other people, limit your own output size.

When writing, identical picture bytes with the same extension share one media
part across image elements, backgrounds and chart images. Inline sources are
decoded once per write; handling of other sources is unchanged. Part names
follow the first use, while relationship IDs remain per use.
The writer has no picture-count or picture-byte cap: archive limits apply to
reading the resulting file, where each stored media part counts once. Fonts
and link limits are unchanged.

Lengths of text are UTF-8 bytes. `convert_template()` takes the first seven, and `write()` and `to_bytes()`
take `maxLinkLength`. A name that is not in the table, or a value that is not a
whole number, raises `ArchiveRefused` with the reason `archive_limits`.

## Moving between runtimes

The same deck, three backends:

| | PHP | Node / TypeScript | Python |
|---|---|---|---|
| install | `composer require particle-academy/dark-slide` | `npm i @particle-academy/dark-slide` | `pip install fancy-dark-slide` |
| import | `use DarkSlide\Agent;` | `import { Agent } from "@particle-academy/dark-slide"` | `import dark_slide` |
| validate | `Agent::validate($deck)` | `Agent.validate(deck)` | `dark_slide.validate(deck)` |
| repair | `Agent::validateAndRepair($deck)` | `Agent.validateAndRepair(deck)` | `dark_slide.validate_and_repair(deck)` |
| bytes | `Agent::toBytes($deck)` | `Agent.toBytes(deck)` | `dark_slide.to_bytes(deck)` |
| write | `Agent::write($deck, $path)` | `await Agent.write(deck, path)` | `dark_slide.write(deck, path)` |
| read | `Agent::read($path)` | `Agent.read(bytes)` | `dark_slide.read(bytes_or_path)` |
| describe | `Agent::describe($deck)` | `Agent.describe(deck)` | `dark_slide.describe(deck)` |
| schema | `Agent::jsonSchema()` | `Agent.jsonSchema()` | `dark_slide.json_schema()` |

Three differences are real and worth knowing before you port a caller:

- **`write` is async only in Node**, because a browser has no synchronous
  filesystem. PHP's is sync and so is this one; there is nothing to await.
- **`read` takes a path in PHP and bytes in Node.** That divergence is theirs,
  not yours to resolve — this accepts **both**, so a caller moving in either
  direction keeps working.
- **PHP's `Agent::toStream()` has no counterpart here.** It returns a PHP
  `resource` for a streamed HTTP response; Python callers hand `to_bytes()` to
  whatever their framework wants, and inventing a wrapper would be a new API
  rather than a mirrored one.

Not ported, deliberately: `Reducer`, `Differ`, `DeckOpSchema`, `Layout::fit`,
`ImageResolver`, `ChartRenderer`, and the Laravel bridge. The Node port omits
them too, so building them here would make Python the odd runtime out and give
the op vocabulary a third implementation before it has a second. Image
`data:` URIs still work, and local files with `allow_local_images`: that is the
writer's own path, not the resolver abstraction.

---

## Why there are no dependencies, permanently

`zipfile` and `xml.etree.ElementTree` are standard library and are generic
infrastructure. There is nothing left to depend **on**, and one specific
dependency would be actively wrong:

> **Do not reach for `python-pptx`.** The XML in all three engines is string
> concatenation, and reproducing it means concatenating the same strings. An
> all-in-one office library owns the XML layout, and **the XML layout is the
> contract** — attribute order, self-closing style, the absence of
> inter-element whitespace, and exactly which parts exist and which do not.
> A port built on one cannot achieve parity; not "would find it hard", cannot.

The same reasoning rules out `lxml` on the write side and `Pillow` for image
dimensions — the PNG / JPEG / GIF / WebP / BMP header sniffing is hand-rolled
and held to PHP's `getimagesizefromstring` by a test.

---

## ⭐ Star Fancy Dev Kit

If this package is useful to you, a quick ⭐ on the repo really helps us build a better kit. Thank you!
