# Getting started

A tutorial for someone who has a folder of PDFs and has never run `paper` before.
No prior setup is assumed. Everything here happens in a terminal.

## First, what this does and does not do

`paper` builds a searchable index of a folder of PDFs and answers queries from it in
about a tenth of a second. Nothing is uploaded, no API key is needed, no model is
called.

Three things it deliberately does **not** do, because they are the usual worries:

- **It does not organise your papers.** It never moves, renames or deletes a file, and
  it never writes to a PDF. It reads the folder you already have and leaves it exactly
  as it was.
- **It does not need your papers to be in folders.** A single flat folder of PDFs works
  completely: search, `like`, `show`, `open`, `stats` and the topic map all behave
  normally. Folders are an optional bonus, not a prerequisite — see
  [If you do use folders](#7-if-you-do-use-folders).
- **It does not need a tidy filename to work**, but it rewards one. The paper's title is
  taken from its filename and weighted twelve times more heavily than the body text, so
  `Miyake et al 2000 executive functions.pdf` is far more findable than `s41562.pdf`.
  You do not have to rename anything to start, but it is recommended to rename the pdfs with the paper's title to improve the search.

So the honest prerequisite is: a folder with some PDFs in it. That is all. If you want to organize your papers in folder and subfolders, you can do it manually or ask the help of an llm agent that has access to your folder.

## Before you start: the terminal, and where commands go

Everything here is typed into a terminal — a window where you type a command, press
Enter, and read what comes back.

| | how to open one |
|---|---|
| **macOS** | ⌘-Space, type `Terminal`, press Enter |
| **Linux** | Ctrl-Alt-T, or search your applications for `Terminal` |
| **Windows** | Start menu, type `PowerShell`, press Enter |

**The one idea worth understanding before anything else:** a terminal is always "sitting
in" some folder, and some commands care which one.

The commands in this tutorial come in exactly two kinds, and every step below says which
it is:

- **Anywhere** — checking your Python, and installing the tool. These do not touch your
  papers, so the folder you happen to be in makes no difference.
- **Inside your papers folder** — `paper init` and everything you do afterwards. These
  need to know *which* library you mean, and they work it out from where you are
  standing.

To move the terminal into a folder, use `cd` ("change directory") followed by the path:

```sh
cd ~/Documents/papers
```

`~` is shorthand for your home folder. On Windows the same command works in PowerShell,
though your path will look more like `cd C:\Users\you\Documents\papers`.

If you do not know the path, do not type it out. On **macOS** type `cd `, then drag the
folder from Finder onto the terminal window — the path is filled in for you. On
**Windows**, right-click the folder in Explorer and choose "Copy as path", then paste.
On **Linux**, most file managers offer "Open in Terminal" directly.

To check where you are, run `pwd` (`Get-Location` in PowerShell). Once `paper` is set up,
`paper doctor` tells you which library it has found from where you are standing — that is
usually the faster check.

### A note on Python's name

Every OS but Windows calls it `python3`. Windows installs it as `py` (the launcher) or
`python`. So wherever this tutorial writes `python3`, Windows users should read `py -3`:

```sh
python3 -m venv ~/.paperlib-env      # macOS and Linux
py -3 -m venv $HOME\.paperlib-env    # Windows PowerShell
```

### How much of this is tested where

Indexing and searching are ordinary Python and behave the same everywhere. Two things
hand off to your operating system and differ:

| | macOS | Linux | Windows |
|---|---|---|---|
| OCR for scanned PDFs | built-in Vision, installed as a Python extra | Tesseract, installed as a system package | Tesseract, installed with its Windows installer |
| `paper open` / `paper topics` | opens in Preview / your browser | uses `xdg-open` | uses the Windows file association |

In the interest of honesty: this tool was written and used on macOS. The Linux and
Windows paths are written but have not been exercised end-to-end, so if `paper open` or
`paper topics` misbehaves there, that is the likeliest place for a rough edge — please
report it rather than assume it is your setup. Searching itself is not platform-specific.

## 1. Check the one requirement

**Where: anywhere.** This command does not touch your papers.

You need Python 3.9 or newer, and its SQLite must include an extension called FTS5.
Almost every normal Python has it — the python.org installer, Homebrew, and standard
Linux packages all qualify. Some minimal pyenv builds do not.

```sh
python3 -c "import sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE t USING fts5(x)')"
```

On Windows, the same line with `py -3` in place of `python3`. It builds a throwaway
database in memory and never writes a file, which is why the folder you run it from does
not matter.

**Silence means you are fine** — no output is the success case here, which is unnerving
the first time. If instead it prints an error mentioning `fts5`, install a normal Python
(`brew install python` on macOS, `apt install python3-full` on Debian/Ubuntu, the
installer from python.org on Windows) and try again. `paper doctor` will also tell you
later, in words.

## 2. Install it

**Where: anywhere.** Installing puts a `paper` command on your system; it has nothing to
do with your papers yet.

### First, one question: do your papers include scans?

A scanned paper is a photograph of a page — the words are a picture, so search cannot see
inside it unless they are recognised first. That recognition is called OCR, and it is
worth asking for **now**, because it changes which install command you run.

**It is one command either way.** You are choosing between two versions of the same
command, not adding a second one.

If you are not sure, ask for OCR. It costs one extra download and nothing else, and
`paper stats` will tell you afterwards how many scans you actually had. Adding it later
also works, but by then your scans are indexed as title-only and you have to run
`paper index --rebuild` to redo them.

### Then run exactly one of these

The tidiest way is [uv](https://docs.astral.sh/uv/) or [pipx](https://pipx.pypa.io/),
either of which keeps the tool in its own environment so it cannot collide with anything
else you have installed. Find your row and run that one line:

| you | the one command |
|---|---|
| **macOS**, papers include scans | `uv tool install "paperlib[ocr-macos] @ git+https://github.com/alessandrabrondetta/paperlib"` |
| **macOS**, no scans | `uv tool install git+https://github.com/alessandrabrondetta/paperlib` |
| **Linux or Windows** | `uv tool install git+https://github.com/alessandrabrondetta/paperlib` |

Using pipx instead? Replace `uv tool install` with `pipx install` and change nothing else.

Why macOS is the odd row: its OCR engine is Apple's built-in Vision, which reaches Python
through packages that can ride along in the same command — that is what the
`[ocr-macos]` in square brackets asks for. On Linux and Windows the engine is Tesseract,
a separate system program, so there is nothing to add to the install line. See
[Tesseract](#tesseract-for-scans-on-linux-and-windows) below.

### If you have neither uv nor pipx

A plain virtual environment works just as well. Two commands — but note the second is
still the *only* install:

```sh
python3 -m venv ~/.paperlib-env
~/.paperlib-env/bin/pip install "paperlib[ocr-macos] @ git+https://github.com/alessandrabrondetta/paperlib"
```

On Windows, the same two steps with Windows spellings (and no `[ocr-macos]`, which is
macOS-only):

```sh
py -3 -m venv $HOME\.paperlib-env
$HOME\.paperlib-env\Scripts\pip install git+https://github.com/alessandrabrondetta/paperlib
```

To install without OCR on macOS, delete `paperlib[ocr-macos] @ ` from inside the quotes —
or drop the quotes entirely and keep just the plain `git+https://...` URL.

That gives you the command at `~/.paperlib-env/bin/paper` (macOS and Linux) or
`$HOME\.paperlib-env\Scripts\paper.exe` (Windows). You can type that full path every
time, but it is worth adding that folder to your `PATH` so plain `paper` works — then
the rest of this tutorial reads as written. `uv` and `pipx` do that part for you, which
is the main reason to prefer them.

### Tesseract, for scans on Linux and Windows

Only needed if your papers include scans.

```sh
apt install tesseract-ocr     # Debian / Ubuntu
brew install tesseract        # macOS, if you would rather use it than Vision
```

On Windows, use the installer linked from
[UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki).

`paper` finds it on its own — nothing to configure. `paper doctor` in step 4 will report
`ocr      tesseract` (or `ocr      vision` on macOS) once it is there, and
`ocr      none` if it is not.

You can also skip OCR entirely. Scanned papers are then indexed by title alone, and
`paper stats` lists them so you know what search cannot see.

One deliberate exception: a scan longer than 300 pages is left title-only even with OCR
installed. Reading a scanned textbook page by page takes many minutes, and full-text
search of a textbook is rarely what you actually want. `paper stats` lists those too, so
nothing disappears quietly.

## 3. Point it at your papers

**Where: inside your papers folder.** This is the first command that cares, and the
`cd` line is how you get there.

```sh
cd ~/path/to/your/papers
paper init
```

This creates a `.papers/` folder for the index, reads every PDF underneath it, and pulls
out the full text, abstract, year, and DOI or arXiv id of each. Expect roughly 30 seconds
per thousand papers, longer if scans are being OCR'd.

Everything it generates lives inside `.papers/` and is derived data — delete that folder
and `paper index` rebuilds it from your PDFs.

From now on, any `paper` command run **inside that folder or any subfolder** finds the
library automatically, the way `git` finds its repository. You never have to be in the
exact top folder — standing in `papers/cognition/switching/` works just as well, because
`paper` walks up until it sees the `.papers/` folder it made.

If you would rather not `cd` there every time, pick whichever of these suits you:

```sh
paper --library ~/path/to/your/papers search "attention"   # just this once
paper init --default        # run once; remembers it as your default library
```

```sh
export PAPER_LIBRARY=~/path/to/your/papers          # macOS and Linux, this session
$env:PAPER_LIBRARY = "$HOME\Documents\papers"       # Windows PowerShell, this session
```

`paper init --default` is the one most people want: run it once and `paper` works from
anywhere, forever.

## 4. Check it worked

**Where: anywhere**, once you have set a default — otherwise inside your papers folder.

```sh
paper doctor
```

This prints your Python version, whether FTS5 is present, each dependency, which OCR
backend was detected, and how many papers are indexed. Run it any time something looks
wrong — it is the fastest way to see what is missing.

## 5. Your first search

**Where: inside your papers folder** (or anywhere, if you ran `paper init --default`).

```sh
paper search "cognitive control task switching"
```

Results are numbered, and those numbers are what you use next. The numbers always refer
to your most recent search:

```sh
paper show 3      # metadata and abstract
paper open 3      # open the PDF
paper where 3     # print the folder it lives in
paper like 3      # other papers in the same neighbourhood
```

### You do not have to search first

The number is just the shortest way to say which paper you mean. `show`, `open`, `where`
and `like` also take **the title, or any distinctive piece of it**, so you can go
straight there:

```sh
paper open "Miyake et al 2000 executive functions"    # the whole title
paper open "miyake"                                    # a fragment is enough
```

Capitalisation does not matter. If nothing matches you get `not found`.

Two things to know about fragments, because they are loose by design:

- **They match the folder name too**, not only the filename. `paper where "Attention"`
  will happily match a paper simply because it lives in an `Attention/` folder.
- **If several papers match, you get one of them, with no warning.** There is no "did you
  mean…" — a short fragment can quietly hand you the wrong paper. Use enough of the title
  to be unambiguous, or search first and use the number.

`paper like` is the one worth learning early. Search finds your words; `like` finds
papers with similar vocabulary to a paper you already have. The productive pattern is
two hops: search once with your own words, then `like` the best hit to reach the papers
you did not know how to ask for.

`paper like` also takes free text, which is how you file a new download:

```sh
paper like "paste the title and abstract of a new paper here"
```

The folders of the top few neighbours are almost always where it belongs.

Useful flags on `search`:

| flag | effect |
|---|---|
| `-n 25` | more results (default 12) |
| `--since 2020` | only papers from that year on |
| `--recent` | sort by year instead of relevance |
| `--brief` | titles only, no snippets |
| `--folder "<name>"` | restrict to folders matching this |

And `paper title "<query>"` searches filenames only, for when you know the paper's name
and want to skip straight to it.

## 6. Adding new papers

**Where: no command needed at all.** Put the file in the folder with Finder, Explorer or
your file manager — you do not have to go back to the terminal to register it.

Nothing to do. Drop the PDF in and search.

Every search checks the folder against the index first — a few milliseconds for a
thousand files — and quietly indexes anything added, moved, renamed or deleted before
answering. Detection is by path, size and modification time, so edits and moves are
caught too, not only new files.

A steady-state search takes about 0.1 seconds; the first one after adding a paper takes
about 0.3 seconds. If you would rather run it yourself and watch the output, `paper index`
does the same thing with progress printed.

**One thing does not update itself: the topic map.** If you have run `paper topics`, the
"Open the PDF" links in it are fixed paths recorded when the map was drawn — so after you
*move* a paper, its link points at where the file used to be and clicking it does nothing.
`paper topics` notices and tells you; run `paper topics --rebuild` to redraw. This applies
to moving papers, not just adding them.

## 7. If you do use folders

None of this is required, and none of it changes how search works. But if your papers
are already sorted by topic, four things become useful:

- `--folder "<name>"` restricts a search to one part of the library.
- `paper stats` breaks your collection down by top-level folder, and lists duplicates
  and papers with no readable text.
- `paper map` writes `_LIBRARY-MAP.md`, a tree of your folders with paper counts. It
  rewrites only the tree and the numbers, so any prose you add describing what each
  folder is *for* survives.
- `paper topics` draws `_TOPIC-MAP.html`, a visual map placing every paper by what it is
  about rather than where it is filed, and flags papers whose nearest neighbours nearly
  all sit in a different folder — a decent misfiling check. It needs at least 12 papers.

If your library is flat, these still run; the map is simply one bucket and the misfiling
check has nothing to compare against.

## 8. What it cannot do

Worth knowing before you conclude something is missing from your library.

- **It matches words, not meaning.** Searching `mental set` will not surface a paper that
  only ever says `perseveration`. This is the reason `paper like` exists: search with
  your words, then jump to the neighbourhood.
- **OCR text is good, not perfect.** Degraded old print garbles letter pairs, so
  `processing` can come out as `pr(Kessing`. Titles, authors and abstracts are reliable;
  an individual word deep inside a 1990s scan may not be.
- **The year is inferred** from the most plausible year on the first page, falling back to
  the PDF's metadata. A handful will be off by one.
- **Handwriting is deliberately rejected.** OCR engines turn handwritten notes into
  confident nonsense, so a few pages are recognised first and scored for how many tokens
  look like real words. Below a threshold the result is discarded and the paper stays
  title-only, rather than polluting the index with words that are not in the document.

## 9. Optional: pairing it with an AI assistant

**Everything above works on its own.** `paper` never calls a model, needs no API key and
sends nothing anywhere. Nothing in this section is required — skip it entirely and you
still have a working search engine. It is here because pairing the two lets you ask
questions neither can answer alone.

### What each half is good at

`paper` is very good at *finding*, and cannot *read*:

| ask this of `paper` | ask this of a model |
|---|---|
| which of my papers mention conflict adaptation? | what do these six papers agree on? |
| what else is in this neighbourhood? | which of them contradict each other? |
| what is this paper's abstract? | draft a related-work paragraph from these |
| where is the PDF? | which should I read first, and why? |

The pattern is always the same: **`paper` finds the papers, the model reads what you give
it.** A model asked "what does the literature say about X" will invent plausible
citations; the same model, handed the actual results of `paper search`, is working from
your shelf.

### The easiest way: copy and paste

No installation, nothing to configure, works with any assistant you already use in a
browser — Claude, ChatGPT, or anything else.

```sh
paper search "task switching costs" -n 10
```

Select the output, copy it, paste it into the chat, and type your real question above it:
*"These are papers from my library on task switching. What is the common finding, and
where do they disagree?"*

For a serious question, paste abstracts rather than the one-line snippets — `paper show 1`,
`paper show 2` and so on give you those.

### If you use Claude Code

```sh
paper skill
```

This writes a skill file into `.claude/skills/papers/` that teaches Claude Code to drive
`paper` itself: expand your query into the vocabulary the literature actually uses, use
`like` for the second hop, read before asserting. Then you can just ask it "what do I
have on predictive coding?" and it runs the searches for you. Put the file in
`~/.claude/skills/papers/SKILL.md` instead to have it in every folder.

**Does it actually read the paper, or just the abstract?** This is the thing worth
understanding, because it decides how much you can trust the answer.

`paper` alone can never tell an assistant what a paper *argues*. No command prints the
body text — the most you get is a snippet of about 120 characters from `paper search`, or
the abstract from `paper show`. The full text is in the index, which is how search works,
but nothing surfaces it. So an answer built only from `paper` output is an answer built
from the abstract at best, and that is exactly where a model will fill the gaps with
something plausible.

What closes that gap is that Claude Code can open the PDF itself, using the path from
`paper where <N> --full`. The skill file tells it to: *"A hit is a candidate, not
evidence… Read the PDF itself for anything more specific."* Without the skill installed,
nothing gives it that instruction.

Two habits make this checkable:

- **Ask for it when it matters** — *"read the PDF, then tell me what it argues about X."*
- **Ask it to quote the passage.** It cannot quote what it has not read, so this is the
  fastest way to tell an actual reading from a plausible summary. You can also watch for
  the file being opened in the transcript.

Reading costs time and context, so this works for one paper or a handful, not for thirty.
For a question spanning your whole library, expect an answer built from titles and
abstracts — useful as a map of what to read next, not as evidence.

### On the command line, with a separate tool

This is where `--json` earns its place. Every query command accepts it, printing results
as structured data instead of a pretty list — ugly for you, easy for another program.

The `|` between two commands is a **pipe**: it feeds whatever the left command prints
into the right one as input.

**Important: the programs on the right of the pipe are not part of `paper`.** They are
separate tools you install yourself, and the examples below do nothing until you do.

**`jq`** reads JSON. It is already on macOS, and is `apt install jq` on Linux. Useful for
pulling a plain list out of a search:

```sh
paper search "predictive coding" -n 30 --json | jq -r '.results[].title'
```

That prints one title per line, ready to paste into a document. (`-r` means plain text;
`.results[].title` means "for every item in `results`, give me its `title`".)

**`llm`** ([llm.datasette.io](https://llm.datasette.io)) sends text to a model from the
terminal. It works with **closed, hosted models** — Claude, GPT and others, which need an
API key and are billed per use — and, through plugins, with **open-source models running
locally on your own machine**, which are free and stay offline. Once installed:

```sh
paper search "task switching costs" -n 10 --json | llm "summarise the common finding"
```

If you have not installed it, that line simply reports `command not found: llm`. That is
expected, not a broken setup.

### What it costs

`paper` itself is free and always will be — no account, no key, no metering. This section
is only about the assistant you pair it with.

**The question that decides everything: subscription or pay-per-use?** On a Claude or
ChatGPT subscription there is no per-request charge — reading papers uses up your monthly
allowance rather than money, and none of the numbers below apply to you. Per-token pricing
only matters if you are using an API key, which is the `llm` route above and some editor
extensions.

If you are paying per token, the useful thing to know is not the exact price but **the
ratio**: a paper's abstract is tiny, and a whole PDF is not.

| what you hand the model | rough size |
|---|---|
| 20 abstracts (`paper show`) | a few thousand tokens — fractions of a cent |
| 20 full PDFs | roughly a million tokens — a few dollars |

That is a difference of several hundred times, for a question you can often answer from
the abstracts. So the habit worth forming is **triage first**: search, skim the abstracts,
then open in full only the two or three papers that actually matter. That is also just
better research practice.

Two details behind the numbers. A PDF costs more than its word count suggests, because
each page is charged as text *and* as an image. And in a long conversation the papers you
have loaded are re-sent with every follow-up question — assistants reuse (cache) that
content at a large discount, but a long session over many loaded papers still costs
noticeably more than the first read.

Those figures are an estimate as of August 2026, based on a ten-page paper and current
Claude pricing; they are meant for scale, not budgeting. Check
[the pricing page](https://platform.claude.com/docs/en/pricing) for real numbers, since
rates change.

### What actually leaves your computer

`paper` itself uploads nothing, ever. But **you** can, and it is worth being deliberate
about it:

- Copy-paste into a browser assistant, or piping to a **hosted** model, sends that text
  to that company. From `paper search --json` that is: titles, authors, years, DOIs, a
  short snippet of about 120 characters from each hit, and the file's full path — which
  contains your username and how your library is organised. It is **not** the papers
  themselves; the body text never appears in the output. `paper show --json` adds the
  abstract. The plain, non-JSON output shows less: title, folder and snippet only.
- Piping to a **local open-source** model sends nothing anywhere. Slower and usually less
  capable, but nothing leaves the machine — worth knowing if your library includes
  unpublished or confidential material.

One habit worth keeping either way: a model working from titles and snippets is
guessing about everything it has not seen. Open the PDF before you cite a claim.

## Troubleshooting

**`paper: command not found`** (or `'paper' is not recognized` on Windows) — the tool is
installed but your terminal cannot see it. Either the install folder is not on your
`PATH`, or you installed into a virtual environment and are calling plain `paper`. Use
the full path (`~/.paperlib-env/bin/paper`, or `...\Scripts\paper.exe`) to confirm it
works, then add that folder to your `PATH`. This is the single most common first
stumble, and it is a setup issue, not a broken install.

**`no papers library found`** — you are not inside a library and no default is recorded.
This is the "wrong folder" error: run `pwd` to see where you actually are. Then `cd` into
your papers folder, pass `--library PATH`, or run `paper init --default` once so it stops
mattering.

**`unrecognized arguments: --library`** — `--library`, `--ocr-lang`, `--no-ocr` and
`--no-color` are global flags, so they go *before* the subcommand:

```sh
paper --library ~/papers search cognitive      # correct
paper search --library ~/papers cognitive      # error
```

Per-command flags like `--json`, `-n` and `--brief` go after it, as normal.

**A scanned paper is not searchable** — check `paper doctor` for an OCR backend. If you
installed one after indexing, run `paper index --rebuild`.

**Search finds nothing for a term you are sure you have** — it matches words, not
meaning. Try the author's phrasing, or search something adjacent and use `paper like`.

**`fts5 MISSING`** — your Python's SQLite lacks the extension search needs. Install a
normal Python build and reinstall.

## Command summary

| | |
|---|---|
| `paper init` | make the current folder a library |
| `paper search "<query>"` | full-text search |
| `paper title "<query>"` | filenames only |
| `paper like <N \| title \| "free text">` | nearest neighbours |
| `paper show <N \| title>` | metadata and abstract |
| `paper open <N \| title>` · `paper where <N \| title>` | open the PDF · print its folder |
| `paper stats` | coverage, duplicates, blind spots |
| `paper map` · `paper topics` | folder tree · visual topic map |
| `paper index` | force a full check (rarely needed) |
| `paper doctor` | what is installed, what is missing |
| `paper skill` | install the Claude Code skill |
