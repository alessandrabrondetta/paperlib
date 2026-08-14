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
| `paper topics` | A visual map of the whole library (`--rebuild` to redraw). |
| `paper index` | Force a full check. Rarely needed — see below. |
| `paper doctor` | What is installed, what is missing. |
| `paper skill` | Install the Claude Code skill for this library. |

`N` refers to a result from your last search, so `search` → `like 3` → `open 1` reads
the way you'd say it.

Flags on `search`/`title`: `-n 25`, `--folder "<name>"`, `--since 2023`, `--recent`,
`--brief`.

## New papers are picked up on their own

Every `search`/`title`/`like` compares the folder against the index first — a walk of a
thousand files takes a few milliseconds — and quietly indexes anything added, moved,
renamed or deleted before answering. **Drop PDFs in and search.** A steady-state search
is around 0.1 s; the first search after adding a paper is around 0.3 s.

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

## How it ranks

`search` weights title 12×, authors 4×, abstract 3×, body 1× under BM25. Terms are
ANDed first, so papers containing *all* your words come first; remaining slots are
filled with partial matches, so a long query never comes back empty.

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

`_LIBRARY-MAP.md` and `_TOPIC-MAP.html` are written to the library root by `paper map`
and `paper topics`. `paper map` only rewrites the tree and the counts; any prose you add
to that file describing what your folders are *for* is preserved.

## Requirements

Python 3.9+, and a Python whose SQLite was built with FTS5 (the python.org installer,
Homebrew, and standard distro packages all qualify; some minimal pyenv builds do not —
`paper doctor` will tell you).

## Licence

MIT.
