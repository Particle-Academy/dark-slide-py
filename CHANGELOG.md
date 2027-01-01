# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

**Pre-1.0: breaking changes land in MINOR releases.** Until `1.0.0` a bumped
minor may change an API, so read the entry before upgrading — the version
number cannot make a promise the 0.x range does not allow it to keep.

## [Unreleased]

## [0.18.2] - 2027-01-01

### Security

- A small crafted presentation could consume far more memory or time than
  its size suggests. Additional notes, charts and derived text share the existing
  configurable expanded-byte budget, and sparse tables avoid unnecessary
  work. Shared pictures are encoded and held once per read, without a
  per-use picture charge. Stored first uses remain unchanged. **Consumer action:** upgrade
  if you read presentations from other people; raise a limit only for
  trusted files after measuring them.

### Fixed

- Saving a deck with repeated pictures now stores identical bytes with the same
  extension once per file, including backgrounds and chart images. Each slide
  keeps its own relationships. Decks without repeated pictures keep the same
  output bytes. **Consumer action:** none.


## [0.18.1] - 2026-12-31

### Changed

- Shared notes and chart parts are parsed once per read. Archive limits and each slide's chart colours are unchanged. **Consumer action:** none.

## [0.18.0] - 2026-12-31

### Security

- **BREAKING: a picture in a deck no longer opens a local file unless your app allows it.** Until now the
  writer read any path or `file://` address a deck named, whatever kind of file it was, and put its contents
  in the presentation. Anybody who could send you a deck could read files your program can read.
  **Update now if a user, a model or another program writes any part of your decks.** All earlier versions
  are affected.
  **Consumer action:** pictures sent as `data:` URIs need nothing. If your decks name local pictures, say
  where they are: `to_bytes(deck, {"allow_local_images": "/srv/app/pictures"})`, or a list of folders.
  `True` allows any local picture and is only for decks your own code writes. Only PNG, JPEG, GIF, WebP and
  SVG files are embedded, known by their contents and not by their name.
- The shared guide clarifies input handling at the host boundary. Continue
  passing bytes for uploaded contents; this package's typed readers keep their
  existing behavior, with no new source option or runtime change.

## [0.17.0] - 2026-12-30

### Fixed

- **A `PptxReader` that reads a second file no longer takes colours from the first.** Nothing to do. `read()`
  uses a new reader each time and was never affected.

### Security

- **BREAKING: a file with more than 256 attributes on one XML element is refused** with `ArchiveRefused`:
  `reason` is `archive_limit`, and the new `limit`, `max` and `actual`, and the message, name the limit
  `maxAttributes`, its value and what the file needs. This package reads such a file quickly, but not every
  reader does, and the PHP, Node and Python packages give one file one answer. A part in an encoding that
  these files do not use (UTF-7 or EBCDIC, say) is refused too, with the reason `archive_unsupported`. Files
  from Office, LibreOffice and this package are far below the limit and read as before.
  **Consumer action:** none. If a file you trust is refused, raise the limit:
  `dark_slide.read(data, {"limits": {"maxAttributes": 1000}})`. `convert_template()` takes it too.
- **BREAKING: a file with more than 250 million namespace lookups is refused** the same way, with the limit
  `maxNamespaceLookups`: the declarations in scope, added up over the elements and attributes of the file.
  Files from Office, LibreOffice and this package are far below it.
  A layout, a master and a theme are parsed once however many slides use them.
  **Consumer action:** none. If a file you trust is refused, raise the limit:
  `dark_slide.read(data, {"limits": {"maxNamespaceLookups": 1_000_000_000}})`, wherever `maxAttributes` goes.

## [0.16.0] - 2026-12-30

### Added

- **`read()` returns a slide's transition and its elements' entrance animations.** `slide.transition` and `element.animation` used to be lost, so writing a read deck again removed every one. PowerPoint's own files read too, where the effect is one the deck has: fade, push and circle transitions; fade, fly-in, wipe and zoom entrances. Any other effect is left out, not replaced by a similar one. Nothing to do.
  - A transition's `duration` is exact when the file states it, as PowerPoint's files do and ours do from this version on. A file that only says slow or fast reads as 700 or 250, and one that says neither has no `duration`.
  - A deck-wide `theme.defaultTransition` comes back as the same transition on each slide.
- **`read()` returns the rest of what this package writes.** Each of these used to be lost, so reading a deck and writing it again removed it. All are new keys; nothing to do.
  - On any element: `rotation`, and `href`. A link is read only with the schemes `http`, `https`, `mailto` and `tel`, or with none; a `javascript:` link in a file never reaches you.
  - On text: headings (`#`, `##`, `###`), bullets, line height, spacing, capitals, padding, border, corner radius and accent bar. An empty text box comes back as an empty text element.
  - On a shape: `radius`, dashes, and its label with the label's style.
  - On a table: merged cells, row heights, borders, padding and the styles of single cells.
  - On a chart: the colours of a scatter chart, and of an area.
  - On the slide and the deck: `layout`, where it is one of this package's own, and `metadata.author`.
- **Code blocks are written with a small note that says they are code, and its language.** It sits in the place the format keeps for such notes, and PowerPoint ignores it.
- **Every limit on reading a file can be set.** `read()` takes `limits`: the archive's sizes, how deep groups may nest, how long a link or a line of code may be, and more. The README lists them with their defaults, which are the values used until now. The writer and `convert_template()` take the ones that apply to them. An unknown name or a value that is not a whole number is refused. Nothing to do.

### Changed

- **BREAKING: `fit` on a picture read from a file now says how the picture really sits in its box.** It was always `contain`. A stretched picture now reads as `fill`, one cropped to fill its box as `cover`, one cropped any other way as `fill` with a `crop`, and one in a box with its own proportions still as `contain`. What to do: if you draw `fit` as given, nothing. If you relied on every picture being `contain`, set it yourself after reading, and drop `crop`.
- **BREAKING: a code block now reads as a `code` element.** It was a text element full of backticks. What to do: if you handle elements by `type`, handle `code` (`code`, `language`, `style.fontSize`). Only blocks written from this version on are recognised, and only while nobody has edited them; any other still reads as text.
- **BREAKING: a text box set entirely in the deck's code typeface reads as plain text with `style.fontFamily`.** Every line of it used to be wrapped in backticks. What to do: nothing, unless you looked for the backticks.
- **BREAKING: a shape with words on it reads as a `shape` with `content`.** It was a text element, so its outline and form were lost. What to do: if you collect a deck's words, take `content` from shapes too. A text box is still `text`.
- **BREAKING: `direction` means the same everywhere, and the same as in fancy-slides.** `left` = from the left edge, `right` = from the right edge, `up` = from the bottom edge moving up, `down` = from the top edge moving down. In the file a slide transition and a wipe had left and right the wrong way round, and a fly-in had up and down. PowerPoint now plays a deck the way fancy-slides shows it.
  - What to do: if you chose a direction by how the deck looked in fancy-slides, nothing. If you chose it by how it looked in PowerPoint, swap `left` and `right` on slide transitions and wipes, and `up` and `down` on fly-ins.
  - A file written by an earlier version still plays in PowerPoint as it always did, and now reads as what it plays: a slide transition written as `left` reads as `right`, a wipe the same, and a fly-in written as `up` reads as `down`. Write such a deck again from its own data, not from the old file, to get the direction you asked for.
  - A wipe with no direction now comes from the left; it came from the right. A slide transition with none still comes from the right, and reads as `right`.
- **BREAKING: lengths read from a slide that is not 10 inches wide are in proportion to it.** PowerPoint's own default slide is 13.33 inches wide, and its text sizes, padding, borders, corners, spacing and table heights read a third too large next to the slide. 18pt on such a slide now reads as `fontSize: 36`, not 48. Slides 10 inches wide, which is what this package writes, read as before.
  - What to do: if you scaled the lengths of such decks yourself, stop. If you stored reads, read the files again. If you want the point size PowerPoint shows, work it out from the slide's width in the file.
  - The slide written from a read deck is still 10 inches wide, and as high as its shape asks for. The whole slide is smaller, so it looks the same on a screen. The original size is not kept.
  - A 13.33 by 7.5 inch slide no longer adds `theme.aspectRatio`: it is 16:9, which is what a deck without one means.
- **BREAKING: a shape whose fill cannot be read has `fill: "transparent"`.** The key was left out, and writing the deck again painted the shape in this package's own violet tint. It applies to a picture as a fill, to a colour that cannot be worked out, and to a shape that states no fill because a style gives it one. What to do: nothing, unless you looked for a missing `fill`; look for `transparent` instead. A shape you author without a `fill` still gets the tint.
- **BREAKING: a border's `style` reads as `dashed` or `dotted` where the file says `dash` or `sysDot`,** on text boxes and tables. Both words can now be written too; a text box lost its dashes to them, and a table drew a solid rule. PowerPoint's own names (`dash`, `sysDot`, `dot`, `lgDash` and so on) are still written as they are. What to do: if you compare a style you read with `dash` or `sysDot`, compare with `dashed` or `dotted`. fancy-slides up to 0.28.0 draws `dotted` as dashes.
- **BREAKING: see-through text and text box fills are written see-through.** `rgba(…)` and `#RRGGBBAA` as a text's `color`, in a table cell too, or as a text box's `fill` were written solid, and read back solid. What to do: if a deck states such a colour and you want it solid, state it without the transparency. Text with the `color` `transparent` or `none` can no longer be seen.
- **The id of a read deck changes once if the file has anything this version newly reads.** The id is made from what `read()` returns, and it now returns more. If you compare stored reads, read the stored files again rather than comparing across versions.
- **An empty text box reads as `text` with empty `content`.** It was a rectangle nobody drew. Nothing to do.
- A size read from a file is the simplest number that writes the same file, so a `fontSize` of 29.01 is now 29. Nothing to do.
- Characters that would read as markdown are escaped in text read from a file, and only there: `2*3*4` in a file stays `2*3*4` on a slide. Nothing to do.
- **Colours a file takes from its theme are read.** A fill, text, border, background, table or chart colour given as "accent 1", or as a lighter, darker or see-through version of one, was left out, and the writer then used its own. It now reads as the colour the slide shows. A shape whose fill and outline were both given that way, and which has words on it, now reads as a `shape` with `content`. Nothing to do.
- **Gradient and pattern fills of shapes, text boxes and table cells are read as one colour:** the gradient's first, or the pattern's foreground. They were left out. A shape with words and such a fill now reads as a `shape` with `content`. Nothing to do.
- **CI: the lab-certificate gate verifies against the lab's rotated key list.**
  The lab's first signing key is retired: certificates it already issued still
  verify, and nothing new it signs ever can. Consumers do nothing.
- **Releases need a lab-run certificate.** `publish.yml` gains a read-only
  `lab-certificate` job that every publishing job needs: a tag is published only
  when the fancy-labs lab has certified that exact version and commit. Consumers
  do nothing; this changes how releases are cut, not what the package does.
- Rebranded the display name to Fancy Dev Kit (README and package description). Package names, the npm scope, URLs and the `fancy-ui` MCP id are unchanged.
- **Docs:** `AGENTS.md` is now the guide to using this package (install, its entries on the Fancy MCP catalog server, API essentials, traps). The contributor notes it held moved to `CONTRIBUTING.md`, and `CLAUDE.md` is now a symlink to it. The README points to the MCP server and to `AGENTS.md`. No code changed; nothing to do.
- CI: re-pin org third-party allowlist to 2614224
- Tests: the pinned fancy-conformance fixtures are now 0.72.0. No change to the package; nothing to do.

### Fixed

- **A read deck keeps the order things are drawn in.** Elements used to come back with every shape and text box first, then every picture, then every table and chart, so writing the deck again put pictures on top of whatever had been drawn over them. They now come back in the file's own order. Nothing to do, unless you relied on the old grouping: filter on `type` instead.
- **Shapes inside a group are read where the slide shows them.** Their position and size came back in the group's own coordinates. Nothing to do.
- **Content a file offers in two versions is read once.** PowerPoint stores some objects twice, for new and for older programs, and both came back, one on top of the other. Nothing to do.
- An element with no name in the file is numbered in the order it is drawn, so its generated id can differ from the one an earlier version gave it. If you store reads and compare them, expect one change per such deck.
- **Writing a read picture again no longer reshapes it.** A stretched or cropped picture came back letterboxed. Its crop now comes back too, as `crop`. Nothing to do.
- A picture's alternative text comes back as `alt`. Nothing to do.
- A `contain` picture whose box already has the picture's proportions, to within a tenth of a point, keeps that box exactly instead of moving by a rounding error. Nothing to do.
- **A rotated picture, table or chart is written rotated.** On a picture `rotation` was ignored; on a table or chart it put stray text in the slide. If you had set it, it now takes effect.
- **Line ends of the Windows and old Mac kind no longer reach the file as stray characters** in text, code and notes, and an animation by paragraph counts its paragraphs right. Nothing to do.
- **Italic words that end in punctuation, or that are bold too, end where you ended them.** `*really!* now` left a star on the slide and slanted the rest of the line. Nothing to do.
- An outline another program states as solid is no longer read as dashed. Nothing to do.
- A chart part that claims a huge number of empty points can no longer make a read return them all: 100,000 blank points a file is the limit. Nothing to do.
- A heading marker followed by a non-breaking space is text, and a number beside an accented letter in code is coloured, as in the PHP package. Nothing to do.
- A deck whose title is empty in the file reads as empty, as in the PHP package. It read as `Imported`. Nothing to do, unless you relied on it.
- **`fill: "transparent"` on a text box writes no fill.** It painted the box white. Nothing to do.
- **The writer leaves out a link that `read()` would refuse.** Only `http`, `https`, `mailto`, `tel` and addresses without a scheme are written; the element is written without a link otherwise. If you link to anything else, use a page address instead.
- **A star or underscore that marks nothing stays in the text.** `2 * 3` lost its
  star and slanted what followed, and an unclosed `**` made the rest of the line
  bold. Now a marker counts only when a partner further on ends it. As in CommonMark, except that `2*3*4` stays a product and `**Label: **value` is still bold. If you relied on an unclosed `**` making the rest of the line bold, close it.
- Bold text that starts or ends with a space reads with the space outside the markers. It looks the same. Nothing to do.
- **Line breaks and fields in text are read.** A break inside a paragraph joined the words on either side of it and is now a new line. A field, such as a slide number or a date, was left out and is now the text it showed. Nothing to do.
- **The first picture in a deck could be missing in other programs.** It shared a
  relationship id with the slide's layout (or, on the second slide, its notes),
  so a program could look up the wrong one. Every picture now has its own id.
  Files written earlier still read in full here; write them again to repair them.
- **Slides are read in the order the deck shows them.** They came back in the order the file stores them, which differs once someone has moved a slide. A slide the deck does not show is no longer read. Nothing to do.
- **Speaker notes keep their lines.** A paragraph whose words were styled in parts came back broken into several lines, empty lines were lost, and the page number, header, footer and date of the notes page were mixed in. Nothing to do.
- **A line break in a table cell is a line break.** Reading a cell with several paragraphs joined their words, and writing one with a line break did not start a new line. Nothing to do.
- Slides and notes that a file names by their full path in it are found. Nothing to do.
- **A slide with `transition: {"kind": "none"}` has no transition, whatever `theme.defaultTransition` is.** The theme's transition was written instead. fancy-slides already showed none. If you relied on it, leave `transition` out of the slide.
- `bullet: true` is the round bullet. It was written as the characters `1` or `true`. Nothing to do.
- Fly-ins in files saved by LibreOffice are read. Nothing to do.
- **A slide transition keeps its exact `duration`.** Only slow, medium or fast was written, so 2000 came back as 700 and 500 not at all. The time is now written the way PowerPoint 2010 and later do it, with the old speed beside it for programs that do not know it. Nothing to do.

### Security

- **A long run of text could keep the package busy for a long time.** Two places took
  quadratic time, so twice the text took four times as long. Every version up to 0.15.3:
  - Writing a slide whose background gradient has a long run of spaces in it, 14 to 23
    seconds for 40 KB.
  - Reading a file that repeats the tag of an embedded font, a minute and a half for
    200 KB. One that repeats the font list or the slide size was slow too.

  All of them now take well under a second.
  **What to do:** upgrade. No code changes, and the same files and decks give the same result.

## [0.15.3] - 2026-11-10

### Changed

- **The agent guide (`guide()`) catches up with the PHP package's 0.20 to
  0.22.** New: a "Reading and editing an existing deck" section (`read` /
  `from_bytes`, charts and styled tables coming back, `describe`, `.potx`
  templates and `convert_template`, `ArchiveRefused` as final, plus the
  PHP-only ops and streaming), `validate_and_repair` in the build loop, and
  markdown backslash escapes. Byte-identical to PHP and Node (new SHA-256 in
  all three). **What to do:** nothing; guide text only, a patch.
- Dev only: `tests/test_agent_guide_covers_the_api.py` fails when an exported
  function of `dark_slide.agent` is not named in the guide and not on its
  allowlist (each entry carries a reason).

## [0.15.2] - 2026-11-04

### Security

- **A package whose `[Content_Types].xml` carries a `DOCTYPE` is now refused.**
  The check on that part did not hold in every case, and a part with one was
  otherwise treated as declaring nothing, so the checks that depend on what a
  package declares did not run on it. Reading or converting one now raises
  `ArchiveRefused` with reason `archive_unsupported`.
  **What to do:** nothing, unless you catch only `OfficeTemplateRefused` around a
  read. `ArchiveRefused` is a `ValueError`.
- **Every XML part of a pptx now goes through one gate**, which refuses a
  `DOCTYPE` and behaves as PHP's does. No file contents were reachable and no
  external file was loaded. A refused part is read as absent, as a malformed one
  always was.
  **What to do:** upgrade if you read files you did not write. No code changes.

### Fixed

- **Parts encoded as UTF-16 now read.** They were decoded as UTF-8 before parsing,
  so a slide in UTF-16 came back with no elements. PHP has always read them.
- **A declaration in an encoding this parser cannot read no longer escapes as a
  bare `ValueError`.** It raises `ArchiveRefused`, and any other part in such an
  encoding reads as absent. PHP can decode some of these, so such a file reads
  there and not here.
- **Text that only looks like a `DOCTYPE` is no longer refused.** A slide or chart
  title whose CDATA holds an HTML page lost its whole part. It now reads.

## [0.15.1] - 2026-10-27

### Fixed

- **Markdown text now honours CommonMark backslash escapes**, matching PHP
  dark-slide and dark-slide-js. In a `format: "markdown"` text element, a
  backslash before any ASCII punctuation character makes that character literal
  and is removed, so `\*\*not bold\*\*` writes the literal text `**not bold**`
  and `` \`not code\` `` writes a literal backtick pair. Before, the backslash
  printed into the `.pptx` AND the character still acted as a marker (an
  escaped asterisk opened italics, an escaped backtick opened a code span). A
  backslash before anything else (a letter, a digit, a space, non-ASCII, the end
  of a line) is still a literal backslash, so `C:\path` is unchanged, and a
  backslash inside a code span is always literal. `\#` and `\-` at the start of
  a line now write a literal `#` or `-` instead of keeping the backslash.
  Plain-format text is unaffected. A new `markdownEscapes` parity fixture
  compares the bytes with the PHP engine.
  **What a consumer must do:** a deck that relied on a backslash before
  punctuation printing literally, such as `\*` meant to show both characters,
  now loses that backslash. Double it: `\\*` writes `\*`. Nothing else changes.

## [0.15.0] - 2026-10-27

### Added

- **PowerPoint `.potx` templates**, matching PHP and Node dark-slide. `read()` /
  `PptxReader().from_bytes()` read one exactly as its `.pptx` twin and add
  `"sourceKind": "template"`, stamped AFTER the content digest so a `.potx` and
  its `.pptx` read to the same deck `id`. Presentation reads carry no
  `sourceKind` key: nothing to do unless you want to tell the two apart.
- **`convert_template(bytes_or_path, to=None)`** and a `dark-slide` script
  (also `python -m dark_slide`): `dark-slide template:convert <in> <out>
  [--to=document|template] [--force]`. Only the main part's content-type value
  in `[Content_Types].xml` is rewritten; every other zip member is copied as its
  original record, byte for byte.
- `ArchiveRefused` and `OfficeTemplateRefused`, each with a constant `reason`.
- OpenDocument presentations (`.otp` / `.odp`) are NOT supported: there is no
  ODF presentation reader, so the converter refuses them as `not_convertible`.

### Changed

- **A macro-enabled template (`.potm`) is now refused** with
  `OfficeTemplateRefused` reason `macro_enabled`; it used to be read with its
  VBA silently ignored. So is a `.potx` carrying a `vbaProject.bin`. A `.pptm`
  still reads as before but is never converted.
- A package declaring a Word or Excel template type, or a template type on a
  part other than `/ppt/presentation.xml`, is refused with `family_mismatch`.

### Security

- **The reader now goes through the same bounded archive guard as PHP and
  Node** (`dark_slide.archive.SourceArchive`, standard library only). Before
  this it opened packages with bare `zipfile` and read every member in full: a
  65 MiB zero-filled member was inflated without complaint, and a `../` member
  name was accepted. Now input over 64 MiB, a part over 64 MiB, more than 256 MiB
  expanded, a ratio over 1000:1, more than 16,384 members, duplicate or unsafe
  names, forged sizes or CRCs, ZIP64, encryption and inconsistent headers are
  refused with `ArchiveRefused`. It subclasses `ValueError`, which is what a
  damaged zip raised here before, so existing `except ValueError` handling keeps
  working. A path read is bounded the same way before allocation. Every
  package our writers (and LibreOffice) produce reads exactly as before.

## [0.14.0] - 2026-10-19

### Changed

- **`read()` keeps a table's styling**, as the cell model that writes it: the
  header row's look becomes `style.header` (`fill`, `color`, `bold`, and a
  `fontSize` when it differs), the colour and size every body cell shares
  become the table's `style.color` / `style.fontSize`, the band on every second
  body row becomes `style.stripe: {fill}`, and a cell is an object
  (`{text, fill, color, bold, italic, fontSize, align, fontFamily}`) only where
  it differs from all of that. A table used to come back as bare text, so a
  viewer drew a status scorecard with no status colours and an edit-and-write
  printed it in the defaults. Writing what was read reproduces the slide.
  **What to do:** a table that was read back as plain strings still is, unless
  its cells were styled; a styled cell now reads as an object, and the table
  gains a `style`. Borders, merged cells and a per-column header style are not
  read back yet.

## [0.13.0] - 2026-10-19

### Changed

- **`read()` brings native charts back** as the ECharts `option` that writes
  them: the kind (an area chart is a line with `areaStyle`), the title, the
  category labels, each series' name, values, colour (`itemStyle.color`) and
  smoothing, single-point colours (`data[i].itemStyle`), data labels
  (`label.show`) and the legend. Charts used to vanish on read, so every viewer
  of a read-back deck showed an empty slide where the chart was, and an
  edit-and-write lost it. Writing what was read reproduces the chart part byte
  for byte. **What to do:** a deck with charts now reads back with one more
  element per chart, and, as with any change to what a read contains, its
  content-digest id differs from the previous version's.

### Fixed

- **Table text and stripes follow the theme.** Body text was always the
  light-theme `#0F172A` and stripes `#F8FAFC`, so on a dark deck every
  unstriped row printed navy on navy and read as empty, in PowerPoint and
  LibreOffice alike. Body text now takes `theme.colors.text` (as a text box
  does), and the stripe band takes `theme.colors.surface`, or on a dark
  background without one, the background blended 8% toward the text colour.
  **What to do: nothing.** A light deck that sets no text colour is
  byte-identical; one that does now gets that colour in its tables.

## [0.12.1] - 2026-10-19

### Fixed

- **A bar or column chart's value axis starts at zero** when every plotted value
  is zero or more. Left to the renderer, an axis over values like 90-97 started
  near 88, so a three-point gap read as a collapse; reviewers gated an
  agent-built deck for exactly that. A chart with a negative value, and a line
  chart, keep the renderer's own scaling. **What to do: nothing**; bar charts
  you already write now carry `<c:min val="0"/>` on the value axis.

## [0.12.0] - 2026-10-19

### Added

- **An agent guide ships with the package: `agent-guide/professional-decks.md`, and
  `dark_slide.guide()` returns it.** What makes a deck professional and the schema
  idioms that produce it, distilled from rubric-judged agent builds in the
  Fancy document lab: every rule in it moved a measured score. Give it to a
  model together with the JSON schema; it works with any agent loop. The same
  bytes ship in the PHP, Node and Python packages (a test in each pins the
  hash). **Nothing to do**; nothing else changed.

## [0.11.1] - 2026-10-19

### Fixed

- **`Agent::lint` wraps text by WORD, as a renderer does.** It counted
  characters (total width over line width), so "Q3 Business Review" at 150px
  in a 0.54-wide box measured two lines and was not flagged. No renderer breaks
  inside a word and "Q3 Business" does not fit, so it is three lines, and the
  title ran into the subtitle on an agent-built cover slide. Lines are now
  wrapped greedily by word, in integer arithmetic so the three engines agree; a
  word longer than a line still breaks across lines. **What to do: nothing.**
  More findings can appear for text that genuinely will not fit.

## [0.11.0] - 2026-10-19

### Added

- **Chart colours, as ECharts states them.** Charts took every colour from the
  writer's own palette and read none of the option's, so an agent could not
  highlight the bar a slide was about, and a pie's second slice was a stock
  hot pink whatever the brand. Reviewers marked both down on every comparison
  deck. Three ECharts keys are honoured now:
  - `option.color`: the palette, series by series (slice by slice for a pie);
  - `series[].itemStyle.color`: one series' colour;
  - `series[].data[i].itemStyle.color`: one point, the bar, line marker or
    slice the slide is about (a DrawingML data point).
  All three are published in the deck schema.
- **`Agent::lint` names markdown that will print as typed** (`literal-markdown`):
  `**bold**` or a `# heading` in a text or shape whose `format` is not
  `"markdown"`. A launch deck reviewed with "**The problem.**" on three slides
  is what this catches.
- **Nothing to do**: a chart that names no colour writes the bytes it always did.

## [0.10.0] - 2026-10-19

### Changed

- **`read()` keeps the styling a deck was written with.** It used to return
  geometry and text only, so an agent editing a branded deck (read it, change
  one slide, write it) shipped every slide in default 28px text, default
  colours and a purple tint on every panel, with nothing reporting the loss.
  It now recovers:
  - `theme.colors` (`background`, `text`, `accent`, `muted`, `surface`) and
    `theme.fonts` (`heading`, `body`, and `mono` when the deck named one);
  - a text element's `style`: `fontSize` (design pixels on the 1920 canvas),
    `weight: 700` / `italic` / `underline` when every run has them, `color`,
    `fontFamily`, `align` and `verticalAlign`;
  - a shape's `fill`, `stroke`, `strokeWidth` and `dashed`. "No fill" and
    "no outline" are stated as `"transparent"`, because an absent key writes
    the default paint.

  Writing what was read reproduces the slide and theme parts byte for byte for
  everything above (pinned by a round-trip test in all three engines).
- **A bold paragraph inside an otherwise plain box comes back bold.** Bold and
  italic used to be decided per paragraph, so a paragraph whose every run was
  bold read as "bold is the default" and lost it. They are decided per element
  now, and a bold lead line reads as `**Lead line**`.
- **What to do: nothing, unless you STORE read decks and compare their ids.**
  A read now contains more, so the content-digest id of a deck read with this
  version differs from the id the previous version gave the same file. Re-read
  stored decks once if you compare ids across versions. The id is still a pure
  function of the bytes, and identical across the three engines.

  Still not recovered: a text box's own fill and border, paragraph spacing,
  line height, a rounded corner's radius, markdown headings, and a composite
  (`kpiBand`, `metadataGrid`), which reads back as the table it became.

## [0.9.0] - 2026-10-19

### Added

- **`lint(deck)`**: layout problems that will show on the slides, from the deck
  alone -- `text-overflow`, `overlap`, `off-slide`, `kpi-overflow`, `small-text`,
  each with a message an agent can act on. Read-only. Same rules and
  byte-identical messages as `particle-academy/dark-slide` 0.16.0 and
  `@particle-academy/dark-slide` 0.14.0. **Nothing to do**: nothing calls it for you.

## [0.8.0] - 2026-10-19

Native charts now look like the chart fancy-slides draws from the same option.
Same change as `particle-academy/dark-slide` 0.15.0 and
`@particle-academy/dark-slide` 0.13.0; parity holds.

### Changed

- **A chart draws a legend only when `option.legend` is set** (and `show` is not
  `false`), as ECharts does. It used to draw one always. **To keep a legend, add
  `"legend": {}` to the option.**
- **A shape's outline defaults to `theme.colors.accent`**, as fancy-slides draws
  it, instead of a fixed purple. Set `stroke` (or `strokeWidth: 0`) to choose.
- **Axes state their tick marks** (no minor ticks). Nothing to do.

### Added

- **Data labels**: `series[].label: {"show": true}` draws each value on the
  chart. Off by default. Both new keys are in the published schema.

## [0.7.1] - 2026-10-18

### Fixed

- **Text with no `style.color` now takes `theme.colors.text`**, as fancy-slides
  draws it. It used a fixed `#0F172A`, so on any dark theme every unstyled text
  box was near-black on a dark background: the deck previewed correctly and
  exported with no visible text. An explicit `style.color` still wins, and a
  theme with no `text` colour keeps `#0F172A`. **Nothing to do** unless you
  relied on unstyled text ignoring your theme; to keep that look, set
  `style.color: "#0F172A"`. Same fix as `particle-academy/dark-slide` 0.14.1 and
  `@particle-academy/dark-slide` 0.12.1; parity holds.

## [0.7.0] - 2026-10-07

### Added

- **`metadata.created` / `metadata.modified` now set `docProps/core.xml`'s
  timestamps** (dark-slide#10). `modified` falls back to `created`, and `created`
  to `EPOCH_TIMESTAMP`. Non-strings and the empty string are ignored rather than written,
  because `0` in a W3CDTF field produces a document a reader can reject.

### Changed

- **`metadata.created` / `metadata.modified` are now asserted in their own suite**
  (`test_writer_timestamp.py`), not only implicitly through the determinism and
  reader-purity suites. **No behaviour changed in this engine** — it has honoured
  both keys since its first release, and the default is still `EPOCH_TIMESTAMP`.

  The release exists because the other two caught up: PHP 0.14.0 and Node 0.12.0
  now read the same two keys with the same `modified`-falls-back-to-`created` rule
  (dark-slide#10). A deck supplying both is byte-identical across all three for
  the first time.

### Fixed

- **Two stale claims in `AGENTS.md` and one in a docstring.** Rule 6's ledger note
  and `EPOCH_TIMESTAMP`'s comment both said PHP "offers no way to pin" the
  core-props stamp. True when written; false as of PHP 0.14.0. **A divergence
  ledger with a wrong entry is worse than no ledger**, because it is the one place
  anyone checks before trusting the trio.

  `KNOWN_DIVERGENT_PARTS` keeps its single entry: the DEFAULT still differs (the
  other two fall back to their clock, this port to the sentinel), which is now
  what the entry describes.

## [0.6.0] - 2026-10-07

### Changed

- **``option.categories`` is now honoured on its own**, matching the Node engine
  and the PHP reference. It was read only when an ``xAxis`` was present WITHOUT
  ``data``, because the candidate list was seeded ``[]`` -- already a list, so the
  fallback could not fire -- and a chart authored with ``categories`` alone
  silently got ``1, 2, 3 ...`` labels.

  **This changes rendered output**: a chart relying on ``categories`` gains its
  real labels. Nothing else moves, and ``xAxis.data`` still wins where both are
  given. Owner ruling, 2026-10-07, which also retires the rule 8 divergence row --
  the one that was recorded with Node marked ``same`` when it never was.

  The schema describes ``categories`` as of this release.

## [0.5.0] - 2026-10-07

### Added

- **The published schema now describes a chart ``option``**, mirroring PHP
  ``Schema::chartOptionJsonSchema()`` byte for byte. It exported
  ``{"type": "object"}`` and nothing more, so a tool vocabulary generated from
  ``json_schema()`` could not teach an author what a chart needs -- and the failure
  is silent in both directions: ECharts draws an EMPTY CANVAS for an option it does
  not recognise, and this writer leaves a titled PLACEHOLDER the same size as the
  chart. Asked for in the fancy-slides#14 thread.

- **``validate()`` flags a chart element with no ``option`` object at all**, as
  PHP's does. Deliberately narrow: an option the translator cannot read is not
  flagged, because the placeholder is a supported fallback and ``write()`` raises
  on any validator error.

### Fixed

- **``translate()`` no longer raises on an option that is not a mapping.** It
  called ``.get`` on whatever it was handed, so an option of ``[]`` -- which is how
  the PHP engine serialises an EMPTY option, since PHP cannot tell an empty list
  from an empty map -- raised ``AttributeError`` and took down the whole deck,
  where PHP and Node both returned None and fell back to a placeholder. One
  malformed element must never do that.

- **The ``_extract_categories`` docstring said both shipped engines ignored a
  standalone ``categories``. They do not** -- Node honours it. Measured
  2026-10-07; the rule 8 ledger in ``AGENTS.md`` carried the same false claim and
  is corrected. A divergence ledger with a wrong row is worse than none, because it
  is the one place someone checks before trusting the trio. Pinned by a test here
  and in both sibling engines; resolving it changes existing decks and is the
  owner's call.

## [0.4.0] - 2026-10-07

### Added

- **The published schema now carries the ITEM shape of a table's ``columns`` and
  ``rows``**, mirroring PHP ``Schema::tableColumnsJsonSchema()`` /
  ``tableRowsJsonSchema()`` byte for byte. It exported ``{"type": "array"}`` and
  nothing more, so a tool vocabulary generated from ``json_schema()`` could not
  teach an author that a column's ``key`` is what every row is keyed BY. Reported as
  fancy-slides#14.

- **``validate()`` flags a table row that matches no column**, as PHP's does. A
  positional row, a partially-filled row and a row carrying only style are not
  flagged; the hint names the keys that would have worked.

### Changed

- **A table row given as a LIST is now read in COLUMN ORDER** rather than DROPPED
  FROM THE DECK. ``rows: [["Starter", "$49"]]`` means
  ``[{"plan": "Starter", "price": "$49"}]``. The grid loop tested
  ``is_plain_object(row)`` and ``continue``d, so a list row vanished -- while the
  PHP engine kept it and emitted a row of empty cells. Three engines held to
  byte-identical OOXML disagreed on the ROW COUNT of the same deck, silently.

  **Nothing a consumer did stops working**: a keyed row is unchanged, and a list row
  produced no row at all before. Pinned cross-language by ``fancy-conformance``
  0.34.0 rows 0029-0033.

- ``table_resolver.STYLE_KEYS`` and ``ROW_KEYS`` are public, so the validator reads
  the same list the resolver does rather than a second copy of it.

- Pinned ``fancy-conformance`` fixtures move 0.22.1 -> 0.34.0.

### Fixed

- **The PHP schema-parity check compared a HAND LIST of seven element properties**,
  so ``columns`` and ``rows`` sat outside it and went years undescribed in all three
  engines with the check green. It now compares every element property, and asserts
  the key sets match.

### Fixed

- **Documentation: the reader docstring no longer implies this package diffs
  decks.** It described how a clock- or RNG-derived id "turns a one-element edit
  into a whole-deck diff" without saying where the differ lives — which reads as
  a promise that something upstream handles it. ``Differ``, ``Reducer`` and the
  ``DeckOp`` vocabulary are **PHP-only**; there is no diff surface here. A
  consumer of this package writes their own comparison and nothing in this repo
  guards it. What is owed here is a pure ``read()``, and that is now what the
  docstring claims. Raised by a consumer.

## [0.3.3] - 2026-09-16

**The third attempt at one defect, and the one that changes its basis.** The
history matters if you are deciding whether to upgrade:

| | id derived from | how it failed |
|---|---|---|
| `0.3.0` | `time.time()` at READ time | intermittent — same file, two reads, ~1 in 5 |
| `0.3.1` | CRC-32 of the whole package | the package embeds a save timestamp, so it followed the WRITER's clock: every save, every time |
| `0.3.2` | CRC-32 of the package minus `docProps/core.xml` | removed the clock, kept a bytes-derived id |
| **0.3.3** | **CRC-32 of the deck `read()` returns** | — |

0.3.2 removed one source of byte variance and left the others. Two
serialisations of one deck are simply not byte-equal: re-saving a deck that
carries a shape or a code block rewrites `ppt/slides/slideN.xml` whatever the
timestamp says. **Bytes were the wrong basis** — a digest of bytes identifies a
serialisation, not a deck — and no exclusion list was going to fix that.

The guarantee now, stated precisely because the loose version is wrong:

> **Any two byte layouts that read to the same structure get the same id.**

It does **not** say a file from another producer and one of ours "of the same
deck" share an id. That holds only as far as `read()` normalises them to the
same structure, which is not promised and is not what this fixes.

Measured on the case that survived 0.3.2: a deck whose only element is a shape,
written, read, and written again. The two packages differ in
`ppt/slides/slide1.xml`; before this release the ids differed with them, and now
they do not.

All three engines ship it together: `particle-academy/dark-slide` 0.10.3 and
`@particle-academy/dark-slide` 0.8.3, and all three derive the id identically
(verified by reading one file with all three).

Worth repeating from 0.3.2: this port's own writer never stamped the clock, so
the 0.3.1 failure was milder here — but the 0.3.2 failure was NOT, because byte
variance is not only the timestamp.

### Added

- **`tests/pptx/foreign-libreoffice.pptx` — the first `.pptx` fixture this
  package has ever had.** Every other fixture is generated by our own writer at
  test time, so nothing exercised a foreign serialisation: the same blind spot
  left the reader's `random.randint()` path unexercised for several releases. It is
  produced with LibreOffice (an independent producer, not PowerPoint) and the
  regeneration command is in the purity suite's docblock.

### Changed

- **Renaming a deck changes its id again.** 0.3.2 had it not change, as a side
  effect of excluding `docProps/core.xml` whole — `<dc:title>` lives in that
  part. A title is content: `read()` returns it, so it counts. If you shipped
  against 0.3.2 and relied on a rename being id-neutral, it no longer is.

- **If you PERSISTED diffs, this is a data-format change** — the same clause as
  0.3.2, now with one more scheme in the window. Read this only if you store
  diffs as rows; if you diff transiently, or do not diff at all, there is nothing
  to do.

  Ordinary edits emit targeted ops, which carry no deck id and are unaffected.
  But **a diff taken while two ids had diverged emits a whole-deck `replace`, and
  that payload carries the id.** Those rows are already written and we cannot
  rewrite them. Replaying one restores a deck bearing an old-scheme id, so the
  next diff against a freshly-read deck sees a mismatch and emits another full
  replace.

  **It is not corruption.** The op carries everything it needs, so a restore
  still returns the correct bytes — this degrades **storage**, not correctness.
  It is self-limiting to the window in which a diverging id was live.

  **What to do:** nothing is a legitimate choice — you keep paying full price for
  that window and nothing breaks. If you would rather reclaim it, re-baseline the
  affected chains (re-read, re-diff) and compactness returns. There is no
  migration script and there will not be one: those rows live in your store, in
  your shape, and anything generic we shipped would be guessing at both.

### Fixed

- **A deck saved and re-read keeps its id, whatever moved in the bytes.** The
  digest is over a canonical encoding of the deck itself. That encoding is a
  cross-engine contract — all three engines implement the same one and the
  reader-parity suites compare the resulting id — and it is written out in full
  in each reader: numbers as raw IEEE-754 bits (the three languages disagree
  about a number's TYPE, and PHP's float rendering depends on a `php.ini`
  setting a consumer can change), length-prefixed strings, one marker for an
  empty list or map (PHP cannot tell them apart), and sorted keys.

## [0.3.2] - 2026-09-16

**A fix to a fix: 0.3.1 moved this defect rather than removing it.** That release
made the deck id CRC-32 of the whole package — and the package embeds a
write-time stamp in `docProps/core.xml`, so the clock read moved out of the
reader and into the writer. Two reads of one buffer agreed, which is why every
test passed, but a deck saved and re-read got a **different id every single
time** instead of one time in five.

That is strictly worse than what it replaced: an intermittent flake became a
deterministic break. It took out **pptx version history in a consumer's shipped
product** — a feature, not a format unit test — because every version in the
chain was serialised at a different moment.

The id is now derived from the package's entries **excluding
`docProps/core.xml`**. Measured, not guessed: of a 43-entry package written
either side of a second boundary, that is the only entry that differs. Saving a
deck that changed nothing now yields the same id. Everything else about the id
is unchanged — CRC-32, same algorithm in all three engines, same cross-engine
agreement.

All three engines ship it together: `particle-academy/dark-slide` 0.10.2 and
`@particle-academy/dark-slide` 0.8.2.

**This port's own writer never had the write-time half.** `_build_core_props`
stamps `EPOCH_TIMESTAMP` and honours `metadata.created`, so `to_bytes()` here is
already deterministic and a Python-only round trip was never affected. The fix
still matters, and ships: a Python consumer overwhelmingly reads packages the
PHP or Node engines wrote, and those do stamp the clock.

### Changed

- **A deck's `<dc:title>` is outside the id, so renaming a deck does not change
  it.** `<dc:title>` shares `docProps/core.xml` with the save timestamp, and the
  exclusion is the whole part. The returned `title` still changes, so a differ
  still sees a rename; only the id holds still. Narrowing the exclusion to the
  two `<dcterms:*>` elements would change this, at the cost of regexing XML
  inside the digest path in three engines — measured as unnecessary and
  deliberately not done. Pinned by a test so it stays a decision.

- **If you PERSISTED diffs, this is a data-format change.** Read this only if
  you store diffs as rows; if you diff transiently, or do not diff at all, there
  is nothing to do.

  Ordinary edits emit targeted ops, which carry no deck id and are unaffected.
  But **a diff taken while two ids had diverged emits a whole-deck `replace`,
  and that payload carries the id.** Those rows are already written and we
  cannot rewrite them. After this fix, replaying one restores a deck bearing an
  old-scheme id, so the next diff against a freshly-read deck sees a mismatch
  and emits another full replace.

  **It is not corruption.** The op carries everything it needs, so a restore
  still returns the correct bytes — this degrades **storage**, not correctness.
  It is also self-limiting: only diffs captured while the bug was live carry an
  id, so the window bounds itself, and history written before or after stays
  compact.

  **What to do:** nothing is a legitimate choice — you keep paying full price
  for that window and nothing breaks. If you would rather reclaim it, re-baseline
  the affected chains (re-read, re-diff) and compactness returns. There is no
  migration script and there will not be one: those rows live in your store, in
  your shape, and anything generic we shipped would be guessing at both.

### Fixed

- **`read()` is a pure function of its bytes, including across a save.**
  Previously the id was CRC-32 of the whole package, so it followed
  `the writer's clock stamp` at write time. ``tests/test_reader_is_pure.py`` covers it
  with the case the earlier tests all missed: a deck serialised, read,
  re-serialised a second later and re-read must come back identical. Every test
  in that file had read ONE buffer twice, which is exactly the blind spot a
  defect one serialisation away sits in.

## [0.3.1] - 2026-09-16

**`read()` is a pure function of its bytes again.** Reading the same `.pptx`
twice returned two different structures, so a consumer diffing two reads of an
unchanged file saw the whole deck replaced — a save that changed nothing storing
the entire deck. Reported against the PHP engine as
[dark-slide#9](https://github.com/Particle-Academy/dark-slide/issues/9); this
port had it identically.

All three engines are fixed together: `particle-academy/dark-slide` 0.10.1 and
`@particle-academy/dark-slide` 0.8.1 ship the same change, and all three now
derive the deck id the same way, so any two of them read one file to the same id.

### Changed

- **Generated import ids have a new shape.** The deck id is now
  `imported-<crc32>` — eight hex digits of the file's own CRC-32, from `zlib`
  rather than any new dependency — and an element whose `<p:cNvPr>` carries no
  `name` to borrow one from is `imported-<slide>-<nth>`, its position in the
  file.

  **What to do: almost certainly nothing.** The old values came from
  `time.time()` and `random.randint()`, so no import id was ever reproducible and
  nothing could have been keyed on one. Only code that PARSES an import id —
  expecting exactly six hex digits after `imported-`, say — needs a look.

### Fixed

- **The deck id came from the clock.** `PptxReader` minted it from
  `time.time()`, so the same file read either side of a second boundary came back
  with a different id. It also COLLIDED: every deck imported in the same second
  shared one id.

- **An element with no `<p:cNvPr>` `name` got a random id** —
  `random.randint(1000, 9999)`, redrawn on EVERY read rather than only across a
  tick, and therefore the worse half. A deck DarkSlide wrote always names its
  shapes, so its own output never reached this path and no round-trip test could
  see it; files from other producers reach it constantly.

- **The reader-parity suite could catch neither**, because it DELETED the deck id
  before comparing against the PHP oracle. A comparison that drops the field it
  cannot explain asserts nothing about it, and a parity suite only ever detects
  DISAGREEMENT — three ports with the same bug agree perfectly. It now compares
  the id like every other field, and a new `tests/test_reader_is_pure.py` asserts
  the property directly, including for elements that have no name to borrow.

## [0.3.0] - 2026-09-13

**BREAKING, for how big things are, not for any API.** Pre-1.0, so this lands in a minor. Ports `particle-academy/dark-slide` 0.10 exactly; the parity suite compares every part against the PHP engine byte for byte, embedded fonts included.

### Changed

- **BREAKING: decks are drawn at the size fancy-slides draws them.** Every length in a deck is now a design pixel on a canvas `theme.slideWidth` wide (1920 by default) and converts as `points = px × 720 / slideWidth`. `fontSize: 96` is 36pt, 5% of the slide width, which is what fancy-slides shows.

  Before, `fontSize` was halved into points with an 8pt floor (96 → 48pt, a third larger than the preview) and every other length was taken as points, so one style object mixed two units. Now converted identically: `fontSize`, `strokeWidth`, `letterSpacing`, `spaceBefore`, `spaceAfter`, `padding`, `radius`, border and accent-bar widths, and table row heights. The floor is 1pt (PPTX's minimum). Built-in defaults that are PowerPoint's own (text insets, a 1pt outline, a 0.75pt table rule, minimum row heights, a 4pt accent bar) stay in points.

  **What to do:** nothing, if your decks were designed in fancy-slides; they now match it. To keep a 0.2 deck's output exactly, set `theme.slideWidth: 1440` and double every length you had written in points (the list above, minus `fontSize`). Composites (`kpiBand`, `metadataGrid`) already did this to their own defaults, so at 1440 they render as before.

- **The text default is 28 design px** (10.5pt), fancy-slides' own default, instead of 24.

- **Code blocks take `style.fontSize`**, default 32 design px (12pt, the size they were fixed at).

- **The published schema describes the design-pixel model**, including `theme.slideWidth`, `theme.aspectRatio` and element `strokeWidth`, identical to the PHP reference (`tests/test_schema_describes_style_units.py` diffs them).

- **The conformance pin moved from 0.21.2 to 0.22.0**, whose `dark-slide/table-cell-model` goldens follow the new model. All three tables were re-run first: `shared/strings` 8, `shared/decimal` 18, `dark-slide/table-cell-model` 28, nothing failed or skipped, rounding ties included.

### Fixed

- **`theme.aspectRatio` shapes the slide.** It was validated, published in the schema and ignored, so a 4:3 deck came out stretched onto 16:9. The slide stays 10in wide; 16:9, 16:10 and 4:3 get PowerPoint's named `<p:sldSz type>`, any other ratio a custom size.

- **The reader reads geometry against the file's own slide size** (`<p:sldSz>`) instead of assuming 16:9, and returns `theme.aspectRatio` (always a float) for any other shape. A 4:3 deck's `y` of 0.5 used to read back as 0.667.

- **Rounded corners are the radius asked for.** A roundRect corner is `min(w, h) * adj / 100000` (LibreOffice's preset table); decorated text boxes divided by half the shorter side and drew every corner twice as round. `rounded-rect` shapes now take `radius` (design px, default 8, and the default again when `radius` is not a number) instead of PowerPoint's default corner; the element `radius` is described in the published schema.

### Added

- **Embed the host's fonts in the file**, so brand typography survives machines that do not have it installed:

  ```python
  dark_slide.write(deck, "out.pptx", {"fonts": {
      "Bebas Neue": {"regular": "fonts/BebasNeue-Regular.ttf"},
      "Inter": {"regular": inter_regular_bytes, "bold": pathlib.Path("fonts/Inter-Bold.ttf")},
  }})
  ```

  Each variant (`regular`, `bold`, `italic`, `boldItalic`) is a path (`str` or `os.PathLike`) or the font's `bytes`. The deck itself never carries a font, so an agent can name a typeface but never make the writer read a file.

  Written as uncompressed Embedded OpenType in `ppt/fonts/fontN.fntdata`, with `<p:embeddedFontLst>` and `embedTrueTypeFonts="1"`, byte-identical to the PHP engine. **Verified by rendering in LibreOffice 26** (the opt-in `DARK_SLIDE_RENDER=1` test); **not verified in PowerPoint or Google Slides**.

  Refused, all at once and before anything is written, with `dark_slide.FontEmbeddingException` and the same text as PHP: fonts whose licence (`fsType`) forbids embedding or allows bitmaps only, CFF-outline `.otf` and `.ttc` collections, and a file whose family name is not the typeface it was supplied for.

  `read()` reports embedded typefaces and variants in `metadata.embeddedFonts`, never the bytes.

  **Nothing changes for a deck written without `fonts`**: same parts, same bytes.

- **The parity suite compares binary parts as bytes.** It decoded every part as UTF-8 with replacement, so two different images, or any two invalid byte sequences, could read equal. Only `.xml` and `.rels` parts are compared as text now; everything else, media included, byte for byte.

- **Parity fixtures** for the default and 1440 canvases, a 4:3 and a custom-ratio slide, rounded rectangles, and a two-typeface font embedding compared as bytes. `scripts/php_tobytes.php` takes an optional options JSON for the last.

## [0.2.1] - 2026-09-13

### Fixed

- **The published schema says what unit every `style` field is in.** `json_schema()` exported `style` as a bare `{"type": "object"}`, so a model filling it in had only the key names, and `fontSize` reads as points. It is design pixels on the 1920px fancy-slides canvas, halved into points with an 8pt minimum. In the fancy-labs document lab an agent described its headline as 232pt, and the file it wrote carried 116pt.

  The style object also mixes units: `letterSpacing`, `spaceBefore`, `spaceAfter`, `padding`, `radius` and the border and accent-bar widths are already points, and `lineHeight` is a multiple. Every field now carries a description with a worked example, and `x`, `y`, `w` and `h` say they are fractions of the slide.

  **Upgrade and do nothing.** Descriptions and permissive types only: the validator never reads this export and the writer's bytes are unchanged.

  `tests/test_schema_describes_style_units.py` checks each worked example against this writer's XML and diffs the element position and style schema against the PHP reference (`scripts/php_jsonschema.php`).

- **`VERSION` reads the INSTALLED distribution metadata instead of a literal.** The literal was corrected by hand last release and pinned by a test, which re-syncs the copy rather than removing it. Reading the metadata means there is no second number left to drift.

- **The conformance pin moved from 0.20.0 to 0.21.2.** fancy-conformance 0.21.x shipped while this port still pinned 0.20.0, so its own guard test was red against the fixture checkout CI uses. All three tables were re-run first: `shared/strings` 8, `shared/decimal` 18, `dark-slide/table-cell-model` 26, nothing failed or skipped.

## [0.2.0] - 2026-09-10

Rich document constructs: per-cell table control, decorated text boxes,
paragraph controls, text inside shapes, and two composite elements. Pre-1.0, so
this lands in a MINOR.

### Added

- **Per-cell table control.** A `table` element resolves through a documented
  precedence chain — `cell > row > column > band (header|stripe|body) > table >
  theme > default` — and every cell now carries its own decisions:

  - **Borders**, per side, with a width in points, a colour and a
    `solid`/`dash`/`dot` style. Shorthands: a bare `{width,color}` for all four
    sides, `all`, and `outer` / `inner` which resolve by the cell's position in
    the grid. Any side can be switched off with `false`.
  - **Insets** (`style.padding`), a number for all four sides or a map naming
    the ones you want.
  - **Vertical anchor** (`style.anchor`: `top` / `middle` / `bottom`).
  - **Merging**: `colSpan` and `rowSpan` on a cell. Spans are clamped to the
    grid, and the cells a span covers are still emitted as continuations — a row
    with fewer cells than the grid declares is a corrupt file, not a narrow
    table.
  - **Column widths** (`width` on a column). Values `<= 1` are fractions of the
    table and columns without one share the remainder; any value `> 1` makes
    them all weights. Widths are accumulated and differenced so they sum to the
    table's width EXACTLY.
  - **Per-row and per-cell styling**: a row may be written as
    `{cells: {...}, fill, color, bold, align, anchor, fontSize, letterSpacing,
    caps, padding, borders, height}`, and any cell value may be an object
    carrying the same keys plus `text`.
  - **Band configuration**: `style.header` (or `false` for no header row),
    `style.body`, `style.stripe` (or `false` for no striping), `style.rowHeight`.

- **Decorated text boxes.** A `text` element's `style` takes `fill`, `border`,
  `padding`, `radius`, and `accentBar` — a coloured bar down one edge, drawn as
  a hard-stop `<a:gradFill>` so the bar and the tint are ONE shape. DrawingML
  has no per-side border on a shape, so this construct previously meant stacking
  a background rect, a thin rect and a text box in the right z-order.

- **Paragraph and run controls** on any text body: `lineHeight` (a multiple),
  `spaceBefore` / `spaceAfter` (points), `letterSpacing` (points), `caps`
  (`small` / `all`), and `bullet` — a literal character (which is all a
  check-mark list is), `none`, or `number`.

- **Text inside shapes.** A `shape` element takes `content`, `format` and
  `style`. Its text body used to be unconditionally empty.

- **Composite elements `kpiBand` and `metadataGrid`.** Authoring sugar: each
  expands into an ordinary `table` before anything is serialised, so they add no
  new OOXML and no new reader shape. A composite read back comes back as the
  table it became.

- **A reference deck fixture and its acceptance test.** A nine-slide deck built
  from the construct classes of a real paginated business document — metadata
  grid, KPI band, accent-bar callouts, tables with a highlighted total row,
  check-mark lists, a three-column comparison. It is the shared fixture for all
  three engines, compared byte-for-byte.

- **A cross-language conformance suite**, `dark-slide/table-cell-model` in
  `fancy-conformance`, pinning the resolver's decisions. Byte parity proves the
  engines agree on the inputs it runs; these rows walk the precedence chain one
  layer at a time, which byte parity on a single deck cannot.

### Changed

Six changes alter emitted bytes. Five need nothing from you; one can.

- **Table header fill and zebra derive from `theme.colors.accent`** instead of a
  hardcoded violet. `#8B5CF6` is the default accent, so a deck that sets no
  accent is unchanged. **What you must do:** nothing — unless your deck sets an
  accent and you wanted the violet, in which case set `style.header.fill`.

- **Table cells now state their borders.** Previously no line elements were
  emitted at all, which is not "no rules" — it is "unspecified", and each reader
  drew its own default table style. The default is now an explicit 0.75pt
  `#D9DEE4` grid, and "no border" is emitted as an explicit empty line rather
  than by omission. **What you must do:** nothing — unless you want no rules, in
  which case `style: {borders: false}`.

- **Cell insets and vertical anchor moved from `<a:bodyPr>` to `<a:tcPr>`**,
  which is where the schema puts them for a table cell. **What you must do:**
  nothing.

- **The table style id changed** from Medium Style 2 Accent 1 to No Style, No
  Grid. Every fill and rule is now stated per cell, so a built-in style is a
  second opinion layered on ours rather than a default to fall back on. **What
  you must do:** nothing — unless you relied on PowerPoint's own banding, which
  is now baked per cell and configurable.

- **`strokeWidth: 0` or `stroke: "none"` on a shape emits no outline.** It used
  to emit `<a:ln w="0">`, which every renderer draws as a hairline, so "no
  outline" was not sayable. **What you must do:** nothing — unless you relied on
  the hairline, in which case give `strokeWidth` a real value.

- **An object-valued table cell is now read as a cell SPEC** when it carries any
  of the spec keys (`text`, `fill`, `color`, `bold`, `italic`, `underline`,
  `align`, `anchor`, `fontSize`, `letterSpacing`, `caps`, `fontFamily`,
  `padding`, `borders`, `colSpan`, `rowSpan`). It used to be JSON-stringified
  into the cell text. **What you must do:** if you were deliberately displaying
  the JSON of an object that happens to carry one of those keys, wrap it —
  `{"text": "<the json>"}`. An object with NONE of those keys still stringifies
  exactly as before, so most callers are unaffected.

### Fixed

- **`version()` reports the version the package actually ships as.** It returned
  `0.1.0` from `0.2.0`. `test_version_is_single_sourced.py` has asserted this
  since it was written; the release preflight is what stood at it.

- **`theme.fonts.mono` now reaches the code it names.** It was accepted by the
  validator, published in the JSON Schema handed to an LLM as the tool
  definition, and described in the writer's own docblocks as the font code runs
  switch to — and applied nowhere. Both places that render code (block elements
  and inline `` `code` `` spans) hardcoded `Consolas`, so a brand deck asking for
  JetBrains Mono got Consolas, rendered perfectly, and was quietly off-brand.

  All three engines had it, identically, which is why no parity test caught it:
  **parity detects disagreement, and they agreed.**

  **What you must do: nothing.** A deck that sets no `fonts.mono` still renders
  in Consolas, byte for byte as before.

- **A code run written in a brand mono font reads BACK as code.** The reader
  identified code by looking for "consola", "mono" or "courier" in the typeface
  name — sound while the writer always emitted Consolas, and not sound once a
  deck can name its own font, since "Fira Code" and "Cascadia" contain none of
  those words. The deck's mono typeface is now recorded in `theme1.xml`'s
  `<a:extLst>` (there is no third slot in `<a:fontScheme>` for it) and matched
  exactly on read; the name sniff remains the fallback for files written by
  anything else, including earlier versions of this package.

- **A highlighted line no longer comes back shredded into one span per token.**
  A syntax highlighter emits one run per token and every one of them is code, so
  the reader emitted a marker per run: `const deck = 1;` returned with each pair
  of adjacent backticks closing one span and opening the next, meaning a
  re-parse yields the INVERSE of the emphasis it was preserving. Adjacent runs
  carrying the same decoration are now merged before anything is emitted, so the
  output no longer depends on how many runs the writer split the text into.

- **The reader dropped the first data row of a header-less table.** It assumed
  row 0 was always a header; whether it is one is declared by
  `<a:tblPr firstRow="1">`. Header-less tables only became ordinary with this
  release — every `metadataGrid` and `kpiBand` is one — so the bug is new
  surface rather than an old one, but the reader now honours the declaration.

- **Column widths declared on a column were discarded**, and every table was an
  equal split. The reader also now recovers widths as fractions.

## [0.1.0] - 2026-08-18

### Added

- **Initial release: the Python member of the `dark-slide` trio.** A
  zero-dependency `.pptx` writer and reader, mirroring PHP
  `particle-academy/dark-slide` and Node `@particle-academy/dark-slide`. The
  same deck goes in and the same document comes out, whichever backend runs it.

- **Byte-level writer parity with the PHP engine, as a test result.** The suite
  drives the PHP writer as a subprocess and diffs every OOXML part for every
  fixture. One part is excused, with the reason recorded in
  `KNOWN_DIVERGENT_PARTS`: `docProps/core.xml` carries a write-time timestamp
  PHP offers no way to pin, so this port takes the document date from
  `metadata.created` / `metadata.modified` and is byte-stable instead. Every
  other byte of that part matches.

- **Structural reader parity with the PHP engine.** The same `.pptx` handed to
  both readers recovers the same deck — compared structurally, with only the
  volatile import `id` and the PHP empty-array/empty-object ambiguity
  normalised away.

- **The Agent surface** as module-level functions: `validate`,
  `validate_and_repair`, `to_bytes`, `write`, `read`, `from_bytes`, `describe`,
  `json_schema`, `version`. `write` is synchronous (PHP's is; Node's is async
  only because browsers have no synchronous filesystem) and `read` accepts
  **both bytes and a path**, resolving a real PHP↔Node divergence rather than
  picking a side.

- **`php_round`, and a test that forbids the builtin.** Python rounds half to
  even and PHP rounds half away from zero, and every coordinate in a deck is a
  `round(fraction × 9144000)`. An AST walk over the package fails the build if
  `round()` is called anywhere, and the `roundingTies` fixture pins two real
  ties against the PHP oracle.

- **The image-header sniffer covers PNG, JPEG, GIF, WebP and BMP**, and is held
  to PHP's `getimagesizefromstring` by a cross-runtime test. That is wider than
  the Node port, which reads PNG/GIF/JPEG only — so a WebP with `fit: cover`
  gets a real centre-crop here and in PHP, and a stretched fill in Node.

- **The `imageRelIds` fixture**, pinning a defect rather than hiding it. Image
  relationship ids come from a global media counter while a slide's own rels
  start at `rId1`, so a single image on a single slide emits two
  `<Relationship Id="rId1">` entries — a malformed OPC package that every
  engine has always written. It is reproduced here deliberately: fixing one
  engine alone would break part-level parity, so the fix has to land in all
  three at once, and this fixture is what will prove it did.

### Security

- **`allow_http_images` defaults to `False`.** A document naming an `http(s)`
  image does not cause a request; the caller opts in. A fixture asserts the
  default emits a placeholder and fetches nothing.
- **The reader refuses a DOCTYPE before parsing.** A `.pptx` never legitimately
  contains one, and the input is a file someone uploaded.

[Unreleased]: https://github.com/Particle-Academy/dark-slide-py/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Particle-Academy/dark-slide-py/releases/tag/v0.1.0
