---
name: papers
description: Search, retrieve and answer questions about the local papers library using its full-text index. Use whenever the user asks which papers cover a topic, asks to find/open a paper, asks what the library says about something, asks where to file a new PDF, or asks for a reading list, a summary across papers, or a citation. Never grep the PDFs directly — always use the `paper` tool described here.
---

# Searching the papers library

The library lives at `__LIBPATH__`. Every PDF is indexed (full text, abstract, year,
DOI/arXiv id) in a local SQLite FTS5 database. Search is instant and offline.
**Do not** run `grep`/`rg` over the PDFs, and do not read PDFs one by one to find
something — use the index.

```
paper --library "__LIBPATH__" search "cognitive stability flexibility tradeoff"
```

(Inside the library folder the `--library` flag is unnecessary — `paper` finds the
`.papers/` index by walking up from the working directory.)

## Commands

| command | what it does |
|---|---|
| `search "<query>"` | BM25 full-text ranked search. Title weighted 12×, authors 4×, abstract 3×, body 1×. |
| `title "<query>"` | Match filenames only (filenames are the real paper titles). Use when the user names a paper. |
| `like <N \| path \| "free text">` | TF-IDF nearest neighbours — "what else is there on this?" |
| `show <N>` | Metadata + abstract of result N from the last search. |
| `open <N>` | Open result N in the system PDF viewer. Only when the user asks. |
| `where <N>` | The folder a paper lives in (`--full` for the whole path). |
| `stats` | Counts, per-folder totals, duplicate check, list of PDFs with no text layer. |
| `map` | Regenerate `_LIBRARY-MAP.md`'s tree and counts from disk. |
| `topics` | Open the visual topic map. A snapshot — `--rebuild` to redraw (see below). |

Add `--json` to `search`, `title`, `like`, `show`, `where` and `stats` for structured
output — prefer it when you need to process results rather than show them.

Every command that reads the index — `search`, `title`, `like`, `show`, `where`, `open`,
`stats` — compares the folder against it first (a few ms) and indexes anything added,
moved or deleted before answering, so the index is never stale and you do not need to run
`index` after changing files. Use `--no-refresh` only if the user is mid-reorganisation.

This means you can move a paper and immediately act on it: after a `mv`, `where <N>` and
`open <N>` report the new location, and `show <N>` still resolves the paper by its
filename even though its path changed.

`topics` is the one exception. `_TOPIC-MAP.html` is a snapshot whose "Open the PDF" links
are fixed paths, so they break when a paper moves — a move, not merely an addition, is
what invalidates them. `paper topics` warns on stderr when the library has drifted from
the map; if you have just reorganised anything, run `paper topics --rebuild` rather than
handing the user a map with dead links.

Flags on `search`/`title`: `-n 25` (more results), `--folder "<name>"`,
`--since 2023`, `--recent` (sort by year), `--brief` (no snippets).

Query syntax is SQLite FTS5: bare words are ANDed, `"exact phrase"` for phrases,
`OR`, `NOT`, `term*` for prefix. Plain words are auto-quoted, so hyphens and
punctuation are safe.

## How to answer well

1. **Expand the query yourself before searching.** The index matches words, not
   meaning. Run 2–4 searches with different vocabulary the literature actually uses,
   then merge. "Anything on people getting stuck in a mental set?" →
   `perseveration`, `"set shifting"`, `"cognitive rigidity"`, `"task set inertia"`.
2. **Use `like` for the second hop.** Once one clearly on-target paper is found,
   `like <N>` surfaces neighbours that share no keywords with the original query.
3. **Read before asserting.** A BM25 hit is a candidate, not evidence. If the user
   asks what a paper *argues*, `show <N>` for the abstract, and Read the PDF itself
   for anything more specific. Never characterise a paper's findings from the
   filename or a snippet alone.
4. **Always report the folder** with each hit — it says where the paper lives and
   doubles as a check that it was filed in the right place.
5. **Say what you searched.** Listing the query terms lets the user spot a missed
   synonym.
6. **The topic map is a snapshot** — its "Open the PDF" links are frozen paths. If
   `paper topics` warns that it is out of date, say so and offer
   `paper topics --rebuild` rather than telling the user to click through.
7. **Know where the text came from.** Scanned papers are OCR'd at index time
   (`ocr = 1` in `--json` output); their text is searchable but may contain garbled
   words, so quote from them with care and open the PDF to confirm wording. `stats`
   lists papers that are still title-only.

## Filing a new PDF

`_LIBRARY-MAP.md` in the library root documents the taxonomy and is the place to look
for where things go. To place a new paper: `like "<its title + abstract>"` — the
folder of the top neighbours is almost always the right destination.

## Rules that outrank convenience

- **Never delete a paper** unless it is byte-identical to a copy that stays
  (`stats` lists byte-identical groups).
- Filenames are the paper's full title — no acronyms, no truncation. Keep it that way
  when adding files.
- On macOS, a `:` in a *folder* name is how the filesystem stores a `/` shown in
  Finder (`Math:Physics:Programming` displays as `Math/Physics/Programming`). Do not
  "fix" it.
