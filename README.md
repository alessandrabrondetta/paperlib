# paperlib

A search engine for your own folder of PDFs. Offline, free, and it lives in the terminal.

Point it at a folder of papers and it builds a local index — full text, abstract, year,
DOI/arXiv id — then answers in about a tenth of a second. Nothing is uploaded, no API
key is needed, no model is called. It does not reorganise your files or rename anything;
it reads the folder you already have.

```sh
paper search "cognitive stability flexibility tradeoff"
paper like 3                       # what else do I have in this neighbourhood?
paper show 3                       # abstract and metadata
paper open 3                       # open the PDF
```

## Install

```sh
uv tool install git+https://github.com/alessandrabrondetta/paperlib
```

or, without `uv`:

```sh
pipx install git+https://github.com/alessandrabrondetta/paperlib
```

Then point it at your papers:

```sh
cd ~/path/to/your/papers
paper init
```

`init` creates a `.papers/` folder for the index and reads every PDF underneath.
Roughly 30 seconds for a thousand papers. Run `paper doctor` if anything looks off.

From then on, any `paper` command run **inside that folder or any subfolder** finds the
library automatically — like `git`. From elsewhere, use `--library PATH`, set
`PAPER_LIBRARY`, or run `paper init --default` once to record a default.

New to it, or sending it to a colleague? [**docs/getting-started.md**](docs/getting-started.md)
walks through the whole thing from zero — including the two questions everyone asks
first: no, your papers do not need to be sorted into folders, and no, nothing is ever
moved or renamed. If you decide you *want* folders,
[**docs/example-taxonomy.md**](docs/example-taxonomy.md) sketches one arrangement that
has held up across a few thousand papers — take it or ignore it.

## Commands

| | |
|---|---|
| `paper search "<query>"` | BM25 full-text search. Title 12×, authors 4×, abstract 3×, body 1×. |
| `paper title "<query>"` | Filenames only — for when you know the paper's name. |
| `paper like <N \| path \| "text">` | Nearest neighbours by TF-IDF. |
| `paper show <N>` | Metadata and abstract. |
| `paper open <N>` · `paper where <N>` | Open the PDF · print its folder. |
| `paper stats` | Coverage, duplicates, blind spots. |
| `paper map` | Regenerate `_LIBRARY-MAP.md` from disk. |
| `paper topics` | A visual map of the whole library. A snapshot — `--rebuild` to redraw after papers move. |
| `paper index` | Force a full check. Rarely needed — see below. |
| `paper doctor` | What is installed, what is missing. |
| `paper skill` | Install the Claude Code skill for this library. |

`N` refers to a result from your last search, so `search` → `like 3` → `open 1` reads
the way you'd say it.

Flags on `search`/`title`: `-n 25`, `--folder "<name>"`, `--since 2023`, `--recent`,
`--brief`, `--json`.

## New papers are picked up on their own

Every command that reads the index — `search`, `title`, `like`, `show`, `where`, `open`
and `stats` — compares the folder against it first (a walk of a thousand files takes a
few milliseconds) and quietly indexes anything added, moved, renamed or deleted before
answering. **Drop PDFs in and search.** A steady-state search is around 0.1 s; the first
search after adding a paper is around 0.3 s.

Because of that, moving a paper mid-session does not strand your result numbers: if the
paper behind `show 1` has been filed somewhere else since the search, it is still found
by its filename, and `where`/`open` report the new location rather than the old one.

Detection is by path + size + modification time, so moves and edits are caught too, not
just new files. `paper index` does the same thing with progress output; `--rebuild`
re-extracts everything from scratch. `--no-refresh`, or `PAPER_NO_AUTOINDEX=1`, skips
the check.

One exception: `like` needs a TF-IDF matrix fitted over the whole library, so it cannot
be updated incrementally. It is marked stale when papers change and refits on the next
`like` (a few seconds, once) rather than slowing down every `search`.

## Use it with any LLM, or with none

The tool never calls a model. Every query command takes `--json`, which is the whole
integration story:

```sh
paper search "task switching costs" --json | llm "summarise the common finding"
paper search "predictive coding" -n 30 --json | jq -r '.results[].title'
```

That works with any terminal assistant. For **Claude Code** specifically, `paper skill`
writes a skill file into `.claude/skills/papers/` that teaches it how to search well —
expand queries into real literature vocabulary, use `like` for the second hop, read
before asserting. Put it in `~/.claude/skills/papers/SKILL.md` to have it everywhere.

## How it works

Four stages, all local, all rebuildable from your PDFs:

1. **Extract.** PyMuPDF pulls the text of each PDF, plus its title, authors, year, and
   DOI or arXiv id, in parallel worker processes — up to 400,000 characters per paper,
   which is roughly a hundred pages of ordinary article text, so the ceiling only ever
   engages on books and long theses. A file with no real text layer — judged by an
   absolute floor *and* by characters per page, since a scanned book still emits its page
   numbers — is handed to OCR instead.
2. **Index.** Everything lands in one SQLite file, and the text is stored **twice, at two
   depths**: the FTS5 virtual table holds the *full* extracted text, and the paper's own
   row keeps only the first **20,000 characters** as a head. FTS5 is what makes search
   instant, and it is the one hard requirement on your Python.
3. **Stay current.** Every command that reads the index first compares the folder against
   it by path, size and modification time — a few milliseconds for a thousand files — and
   quietly re-extracts whatever changed before answering.
4. **Relate.** Separately, a TF-IDF matrix is fitted over title + abstract + that 20k
   head, with lines repeating within a document dropped first so a publisher's watermark
   cannot masquerade as a topic. `paper like` is cosine similarity over that matrix.
   `paper topics` reduces it with SVD, lays it out with t-SNE, and runs k-means twice —
   once for regions, once finer for the sub-topics you see on zoom.

**The two depths are worth knowing**, because they behave differently. `search` reads the
full text, so it matches a word wherever it appears — including one buried on page 30.
`like` and the topic map read only the 20k head, which is about the first five or six
pages: title, abstract, introduction, usually some method. A paper's discussion and
results mostly fall outside that window.

**That split is the point, not a limitation.** `like` answers "what else is in this
neighbourhood", and for that you want similarity to track a paper's field, framing and
method — not its findings. Two studies asking the same question with the same design are
neighbours whether or not they agree, and a failed replication belongs right beside the
study it failed to replicate; if results dominated the vector, those would drift apart.
The head lands almost exactly on that seam: *what this is about and how it was done* on
one side, *what came out* on the other.

The obvious worry — that weighting methods makes every fMRI paper look alike — is handled
by TF-IDF itself. Terms common across the whole library (`participants`, `regression`,
`significant`) carry almost no weight, so generic methodology washes out and what survives
is the distinctive combination of topic and approach.

So the division of labour is deliberate: **`search` for what a paper says, `like` for
where a paper sits.** If you need "who else found this", that is a `search` question — the
full text is indexed, so a distinctive result is findable by its own words. Widening the
head would not much improve `like` anyway: past the first 20k a paper is mostly
references, acknowledgements and appendices, which is bibliographic noise rather than
subject matter.

Nothing here calls a network. Stages 1–3 are incremental; stage 4 is refitted in one go
whenever the library changes, which is why `like` occasionally pauses for a few seconds.

## How it ranks

`search` weights title 12×, authors 4×, abstract 3×, body 1× under BM25. Terms are
ANDed first, so papers containing *all* your words come first; remaining slots are
filled with partial matches, so a long query never comes back empty.

`title` does **not** rank by BM25. SQLite normalises a BM25 score by the length of the
whole row, and `body` dwarfs every other column, so a long paper was ranked below short
ones even when its title matched every word. FTS is used only to gather candidates —
it tokenises and folds diacritics — and then the filename is scored directly: how much
of your query appears in it, with how much of the title is your query as a tiebreak.

A query FTS5 cannot parse is retried with every word quoted — which matters for titles
in capitals, where a bare `AND`/`OR`/`NOT`/`NEAR` reads as an operator. Deliberate
syntax (`"exact phrase"`, `OR`, `NOT`, `term*`) is unaffected.

`like` is cosine similarity over TF-IDF of title + abstract + the first 20k characters.
It finds papers that share vocabulary, not citations — good for "what else is in this
neighbourhood", useless for "what cites this".

## Scanned PDFs, and why your files are never touched

A PDF with no text layer is invisible to search. If an OCR backend is available its
pages are rendered and recognised, and the text is stored **in the database only** — the
PDF is opened read-only and stays byte-identical.

| backend | how to get it |
|---|---|
| **macOS Vision** — best quality, no system install | `pip install "paperlib[ocr-macos]"` |
| **Tesseract** — cross-platform | `brew install tesseract` / `apt install tesseract-ocr` |
| none | scans are indexed by title only; `paper stats` lists them |

"No text layer" is judged two ways, because neither alone works. Under 500 characters
is a scan; so is anything under 100 characters per page, since a scanned book still
emits its page numbers and over 500 pages that alone clears the absolute floor. The
density test is skipped for documents truncated at the 400k character cap, where low
density only means we stopped reading. Scans over 300 pages are left title-only: OCR
would take many minutes and full-text search of a textbook is rarely what you want —
`paper stats` lists them.

Handwriting makes OCR engines produce confident nonsense, so three pages are OCR'd
first and scored for how many tokens look like real words. Printed scans score
0.75–0.85; handwritten notes score around 0.25. Below 0.50 the result is thrown away
and the paper stays title-only, rather than polluting the index with words that are not
in the document.

Use `--ocr-lang en,it` for multilingual libraries, `--no-ocr` to skip it entirely.

## Limits worth remembering

- **Word matching, not meaning.** `mental set` will not find `perseveration`. Search
  once with your words, then `paper like` the best hit to jump to the neighbourhood.
- **OCR text is good, not perfect.** Degraded old print garbles letter pairs —
  `processing` can come out as `pr(Kessing`. Titles, authors and abstracts are reliable;
  an individual word deep in a 1990s scan may not be.
- **Year is inferred** from the latest plausible year on page 1 (PDF metadata as a
  fallback); a handful will be off by one.
- **Filenames are treated as titles.** The tool ranks them 12× precisely because in a
  well-kept library the filename *is* the paper's title. It reads better the more
  care you have put into naming.

## What lives where

Everything the tool generates sits in `.papers/` inside your library, and everything in
there is derived data — delete the folder and `paper index` rebuilds it. Your PDFs are
never modified, moved or renamed.

| in `.papers/` | |
|---|---|
| `index.db` | the SQLite index — documents and the FTS5 full-text table |
| `last-results.json` | the order of your last search, so `open 3` knows what you mean |
| `tfidf_matrix.npz` · `tfidf_ids.npy` · `tfidf_vec.pkl` | the fitted TF-IDF model behind `paper like` |
| `tfidf.npz` | marker that a fit exists |
| `tfidf_meta.json` | which scikit-learn fitted it; a mismatch forces a refit |
| `tfidf.stale` | written when papers change, so `like` refits on next use |
| `topic-map.sig` | fingerprint of the paths `_TOPIC-MAP.html` was drawn from |
| `.gitignore` | ignores all of the above, if the library itself is under git |

`_LIBRARY-MAP.md` and `_TOPIC-MAP.html` are written to the library root by `paper map`
and `paper topics`. `paper map` only rewrites the tree and the counts; any prose you add
to that file describing what your folders are *for* is preserved.

## The topic map is a snapshot

`_TOPIC-MAP.html` freezes a `file://` link for every paper at the moment it is drawn, so
a paper moved afterwards has a dead link — the click does nothing. `paper topics`
compares a fingerprint of the library's paths against `.papers/topic-map.sig` and warns
when they differ. It hashes paths, not timestamps or counts, because moving a file
changes neither.

Redraw with `paper topics --rebuild` after moving papers, not only after adding them.

The map is drawn from the same TF-IDF vectors as `paper like`, so anything that changes
how those are built moves the layout. If a redraw after upgrading looks unfamiliar —
clusters split, merged, or relabelled — that is the vectors improving, not the map
breaking. Papers do not move on disk.

Links also escape `?` and `#`. `encodeURI` leaves both alone — they start a query and a
fragment in an ordinary URL — so without this any paper whose title is a question has
its link truncated at the `?`, and clicking it silently does nothing.

## Layout of the code

For anyone reading or changing it. One module per job, no framework, ~2,000 lines total.

| | |
|---|---|
| `cli.py` | argparse, one `cmd_*` per command, the `paper` entry point |
| `config.py` | finding the library — `--library`, `$PAPER_LIBRARY`, walking up for `.papers/`, then the recorded default |
| `extract.py` | one PDF in, a row of text and metadata out; runs in a worker process |
| `index.py` | walking the folder, the incremental refresh, and the self-heal every command does |
| `db.py` | the SQLite schema and the FTS5 table |
| `search.py` | building FTS queries, BM25, and resolving `show 3` to a paper |
| `similar.py` | the TF-IDF matrix behind `paper like` |
| `topics.py` | SVD, t-SNE and k-means for `paper topics` |
| `librarymap.py` | the `_LIBRARY-MAP.md` tree and counts |
| `report.py` | all rendering — terminal, colour, and `--json` |
| `ocr/` | optional backends: macOS Vision, else Tesseract, else skip cleanly |
| `templates/` | `map_template.html` and the Claude Code `SKILL.md`, shipped as package data |

`pdf.py` exists only to keep the PyMuPDF import in one place.

Tests live in `tests/`, one per bug that actually happened, so none of them can come
back quietly:

```sh
pip install -e ".[dev]"
pytest
```

Most of the fiddly logic here is pure functions over strings — title scoring, query
building, the repeated-line filter, the year and abstract heuristics — so the bulk of the
suite needs no PDFs and no library, and runs in well under a second. The few tests that
need an index build one from synthetic rows rather than real files.

## Requirements

Python 3.9+, and a Python whose SQLite was built with FTS5 (the python.org installer,
Homebrew, and standard distro packages all qualify; some minimal pyenv builds do not —
`paper doctor` will tell you).

## How this was built

Written with substantial help from Claude (Anthropic). The direction, the bug reports and
the measurements behind them are mine; the implementation is largely its. Commits record
it individually with a `Co-Authored-By` trailer.

## Licence

MIT.
