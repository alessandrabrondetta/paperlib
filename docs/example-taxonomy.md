# An example taxonomy

`paperlib` does not care how you organise your folders. It indexes whatever tree it
finds, `--folder` filters on it, and `paper map` describes it back to you. Nothing in
the tool assumes a particular structure, and it will never move or rename a file.

That said, "how should I lay this out?" is the first question everyone asks. Here is one
arrangement that has held up across a few thousand papers. Take it or ignore it.

## The rules that matter

**Organise by research topic, not by author, year or venue.** You remember papers by
what they are about. Author folders fragment a topic across twenty directories; year
folders are only useful for the one search you can already do with `--since`.

**Every paper lives in exactly one folder — the most specific one that fits.** Copies in
two places drift. If a paper genuinely straddles two topics, put it in the one you would
look in first and let `paper like` find it from the other.

**Filenames are the paper's full title.** No acronyms, no truncation, no `smith2019.pdf`.
This is the single highest-leverage habit: search weights the title 12× precisely because
in a well-kept library the filename *is* the title. Replace a `:` in a title with ` - `.

**Have an inbox.** A `Z.To Screen/` folder for things you have downloaded but not yet
triaged. The `Z.` prefix sorts it to the bottom. Without one, unsorted PDFs end up in the
root or, worse, get filed wrongly and forgotten.

## A shape that works

```
Papers/
├── <Main topic 1>/            the core of your research; subdivide freely
│   ├── Review-Overview/       reviews and surveys, kept separate from primary work
│   ├── <Subtopic>/
│   └── <Subtopic>/
├── <Main topic 2>/
├── <Adjacent field>/          things you read into, not out of
├── Methods/                   statistics, modelling, tools
├── Meta-Science/              replication, measurement, philosophy of science
├── My papers-works/           your own output only — never a topical destination
├── Z.To Screen/               inbox: downloaded, not yet triaged
└── Z.Duplicates/              staging before deleting anything
```

Three to six top-level research folders is about right. Beyond that you stop remembering
which is which, and the folder stops doing the work you made it for.

## Depth

Subdivide a folder when it passes roughly 40 papers and you can see a real split inside
it. Not before — a folder with three papers in it costs more to remember than it saves.
`paper stats` prints per-folder counts, which is the easiest way to spot the ones that
have grown past the point of usefulness.

## Letting the tool tell you where things go

Once you have a hundred or so papers filed, you no longer need to decide by hand:

```sh
paper like "<title and abstract of the new paper>"
```

The folder of the top few neighbours is almost always the right destination.

`paper topics` goes further — it lays the whole library out on a plane by vocabulary and
flags papers whose nearest neighbours nearly all live in a *different* top-level folder.
Those flags are usually either a misfile or a sign that two of your folders are really
one topic.

## Writing it down

`paper map` maintains `_LIBRARY-MAP.md` in your library root: a counts table and the
folder tree, regenerated from disk. Everything else in that file is yours and is
preserved across runs — use it to record what each folder is *for* and where new papers
should go. That note to yourself is what stops a taxonomy decaying six months later.
