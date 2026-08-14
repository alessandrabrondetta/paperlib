"""The `paper` command.

    paper init                  make the current folder a library
    paper search "query"        full-text BM25 search
    paper title "query"         search filenames (= paper titles) only
    paper like <n|path|query>   papers similar to a paper or a description
    paper show|open|where <n>   act on a result from the last search
    paper stats                 index health, coverage, blind spots
    paper map                   regenerate _LIBRARY-MAP.md from disk
    paper topics                open the visual topic map
    paper index                 force a full check (rarely needed)
    paper doctor                what is installed and what is missing
    paper skill                 install the Claude Code skill for this library

Add --json to any query command to get machine-readable output.
"""

import argparse
import os
import subprocess
import sys

from . import report, similar
from .config import Library, find_library, write_config
from .db import connect
from .extract import md5_hasher
from .index import auto, refresh, walk
from .search import (SEARCH_WEIGHTS, TITLE_WEIGHTS, remember, resolve, run,
                     title_score, words)

__version__ = "0.1.0"


def _lib(args, required=True):
    root = find_library(getattr(args, "library", None), required=required)
    return Library(root) if root else None


def _ocr_langs(args):
    if getattr(args, "no_ocr", False):
        return None
    return tuple(x.strip() for x in (args.ocr_lang or "en").split(",") if x.strip())


# --------------------------------------------------------------- setup

def cmd_init(args):
    root = os.path.abspath(os.path.expanduser(args.path or os.getcwd()))
    if not os.path.isdir(root):
        sys.exit("not a folder: %s" % root)

    lib = Library(root)
    existed = os.path.isdir(lib.home)
    lib.ensure_home()
    print("library: %s" % root)
    print("index:   %s%s" % (lib.home, "  (already there)" if existed else "  (created)"))

    if args.default:
        print("default: %s" % write_config(root))

    n = sum(1 for _ in walk(lib))
    print("found:   %d PDF%s" % (n, "" if n == 1 else "s"))
    if not n:
        print("\nDrop some PDFs in and run `paper index`.")
        return 0

    if args.no_index:
        print("\nRun `paper index` when you are ready.")
        return 0

    print()
    con = connect(lib)
    refresh(lib, con, ocr_langs=_ocr_langs(args))
    similar.fit(lib, con)
    print("\nready. Try:  paper search \"<a topic you have papers on>\"")
    return 0


def cmd_index(args):
    lib = _lib(args)
    con = connect(lib)
    refresh(lib, con, rebuild=args.rebuild, ocr_langs=_ocr_langs(args))
    similar.fit(lib, con, rebuild=args.rebuild)
    print("index ready ->", lib.db)


# --------------------------------------------------------------- queries

def cmd_search(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)
    q = " ".join(args.query)
    rows = run(con, q, SEARCH_WEIGHTS, args.n, args.folder, args.since, args.recent)
    remember(lib, rows)
    report.results(lib, rows, q, args.brief, args.json)


def cmd_title(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)
    q = " ".join(args.query)
    # FTS only gathers candidates here — it tokenises and folds diacritics — and the
    # filename does the ranking. See search.title_score for why not BM25. Over-fetch,
    # because the row we want can sit well down the BM25 order.
    rows = run(con, q, TITLE_WEIGHTS, max(args.n * 12, 150),
               args.folder, args.since, args.recent)
    qt = words(q)
    scored = [(r, title_score(qt, r["title"])) for r in rows]
    scored = [(r, s) for r, s in scored if s > 0]  # a query word is in the filename
    if args.recent:
        scored.sort(key=lambda rs: (rs[0]["year"] or "", rs[1]), reverse=True)
    else:
        scored.sort(key=lambda rs: rs[1], reverse=True)
    rows = [r for r, _ in scored[:args.n]]
    remember(lib, rows)  # the re-ranked list, so `show 2` means what was printed as 2
    report.results(lib, rows, q, True, args.json)


def cmd_like(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)
    row, text = resolve(lib, con, args.target)
    if row is None and not text:
        return 1
    rows = similar.neighbours(lib, con, row, text, args.n)
    remember(lib, rows)
    label = row["title"] if row is not None else repr(text)
    report.results(lib, rows, label, False, args.json,
                   header="more like: %s" % label)


def cmd_show(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)
    row, _ = resolve(lib, con, args.target)
    if row is None:
        print("not found", file=sys.stderr)
        return 1
    report.detail(lib, row, args.json)


def cmd_where(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)
    row, _ = resolve(lib, con, args.target)
    if row is None:
        print("not found", file=sys.stderr)
        return 1
    if args.json:
        report.emit_json({"folder": row["folder"], "path": row["path"],
                          "abs_path": lib.abs(row["path"]),
                          "dir": os.path.dirname(lib.abs(row["path"]))})
        return
    print(report.safe(lib.abs(row["path"])) if args.full
          else report.folder_label(row["folder"]))


def cmd_open(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)
    row, _ = resolve(lib, con, args.target)
    if row is None:
        print("not found", file=sys.stderr)
        return 1
    path = lib.abs(row["path"])
    if sys.platform == "darwin":
        subprocess.run(["open", path])
    elif os.name == "nt":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.run(["xdg-open", path])
    print(report.safe(row["path"]))


def cmd_stats(args):
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    # stats reports coverage counts, so a stale index defeats the point of the command
    report.stats(lib, auto(lib, args), args.json)


# --------------------------------------------------------------- maps

def cmd_map(args):
    from .librarymap import write_map
    lib = _lib(args)
    total, nfold, what = write_map(lib)
    print("%s %s: %d papers, %d folders"
          % (os.path.basename(lib.map_md), what, total, nfold))


STALE_MAP = ("the topic map is a snapshot, and papers have moved, been added or been "
             "removed since it was drawn — some of its 'Open the PDF' links will no "
             "longer resolve.\n  redraw it with `paper topics --rebuild`")


def _library_sig(con):
    """A fingerprint of every indexed path.

    Deliberately not mtime or paper count: moving a paper changes neither, and a move
    is precisely what breaks the map's file:// links.
    """
    h = md5_hasher()
    for row in con.execute("SELECT path FROM docs ORDER BY path"):
        h.update(row["path"].encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _read_topic_sig(lib):
    """The signature of the last drawn map, or None if there isn't one yet."""
    try:
        with open(lib.topic_sig, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def _write_topic_sig(lib, con):
    try:
        with open(lib.topic_sig, "w", encoding="utf-8") as f:
            f.write(_library_sig(con) + "\n")
    except OSError:
        pass  # losing the signature costs a warning, never the map itself


def cmd_topics(args):
    from . import topics
    lib = _lib(args)
    args.ocr_langs = _ocr_langs(args)
    con = auto(lib, args)  # compare against the library as it is now, not as indexed
    if args.rebuild or not os.path.exists(lib.topic_html):
        print("drawing the map (this takes about a minute)…", flush=True)
        rc = topics.build(lib, con)
        if rc:
            return rc
        _write_topic_sig(lib, con)
    else:
        # No signature means a map drawn before this check existed. Stay quiet rather
        # than cry wolf on upgrade; the next --rebuild records one.
        was = _read_topic_sig(lib)
        if was is not None and was != _library_sig(con):
            print(report.c(STALE_MAP, report.YELLOW), file=sys.stderr)
    topics.open_in_browser(lib.topic_html)
    print(lib.topic_html)


# --------------------------------------------------------------- meta

def cmd_doctor(args):
    from . import ocr as ocr_mod
    ok = "ok"
    print("paperlib %s" % __version__)
    print("python   %s" % sys.version.split()[0])

    import sqlite3
    con = sqlite3.connect(":memory:")
    try:
        con.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        print("fts5     %s" % ok)
    except sqlite3.OperationalError:
        print("fts5     MISSING — search will not work (see the README)")
        ok = "missing"

    try:
        __import__("pymupdf")
        print("%-8s ok" % "pymupdf")
    except ImportError:
        try:
            __import__("fitz")
            print("%-8s ok (old `fitz` name)" % "pymupdf")
        except ImportError:
            print("%-8s MISSING" % "pymupdf")

    for mod, label in (("sklearn", "scikit-learn"), ("scipy", "scipy"),
                       ("numpy", "numpy")):
        try:
            __import__(mod)
            print("%-8s ok" % label)
        except ImportError:
            print("%-8s MISSING" % label)

    name = ocr_mod.backend_name()
    if name:
        print("ocr      %s" % name)
    else:
        print("ocr      none — scanned PDFs will be indexed by title only")
        if sys.platform == "darwin":
            print('           pip install "paperlib[ocr-macos]"   (best on macOS)')
        print("           or install tesseract and it will be picked up")

    lib = _lib(args, required=False)
    if lib:
        print("library  %s" % lib.root)
        if os.path.exists(lib.db):
            c = connect(lib).execute("SELECT COUNT(*) c FROM docs").fetchone()["c"]
            print("indexed  %d papers (%.0f MB)"
                  % (c, os.path.getsize(lib.db) / 1e6))
        else:
            print("indexed  not yet — run `paper index`")
    else:
        print("library  none found here (run `paper init` in a folder of PDFs)")
    return 0


SKILL_DEST = os.path.join(".claude", "skills", "papers", "SKILL.md")


def cmd_skill(args):
    from importlib.resources import files
    lib = _lib(args)
    text = files("paperlib.templates").joinpath("SKILL.md").read_text(encoding="utf-8")
    text = text.replace("__LIBPATH__", lib.root)

    dest = args.dest or os.path.join(lib.root, SKILL_DEST)
    if os.path.exists(dest) and not args.force:
        sys.exit("%s already exists (use --force to overwrite)" % dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote %s" % dest)
    print("\nClaude Code will pick it up in that folder. For every folder instead,\n"
          "put it in ~/.claude/skills/papers/SKILL.md.")
    return 0


# --------------------------------------------------------------- parser

def build_parser():
    p = argparse.ArgumentParser(
        prog="paper", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version="paperlib " + __version__)
    p.add_argument("--library", metavar="PATH",
                   help="the library to use (default: the .papers/ folder above cwd, "
                        "or $PAPER_LIBRARY)")
    p.add_argument("--no-color", action="store_true", help="never emit ANSI colour")
    p.add_argument("--ocr-lang", metavar="CODES", default="en",
                   help="languages for OCR of scanned PDFs, e.g. en,it (default: en)")
    p.add_argument("--no-ocr", action="store_true", help="never OCR scanned PDFs")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help=None, **kw):
        s = sub.add_parser(name, help=help, **kw)
        s.set_defaults(func=fn)
        return s

    i = add("init", cmd_init, "make a folder of PDFs into a library")
    i.add_argument("path", nargs="?", help="the folder (default: here)")
    i.add_argument("--no-index", action="store_true",
                   help="just create .papers/, do not index yet")
    i.add_argument("--default", action="store_true",
                   help="also record it as your default library")

    x = add("index", cmd_index, "build or refresh the index")
    x.add_argument("--rebuild", action="store_true",
                   help="re-extract every PDF from scratch")

    for name, fn, hlp in (("search", cmd_search, "full-text search"),
                          ("title", cmd_title, "filename/title search")):
        s = add(name, fn, hlp)
        s.add_argument("query", nargs="+")
        s.add_argument("-n", type=int, default=12, help="how many results")
        s.add_argument("--folder", help="restrict to folders matching this")
        s.add_argument("--since", type=int, help="only papers from this year on")
        s.add_argument("--recent", action="store_true", help="sort by year")
        s.add_argument("--brief", action="store_true", help="no snippets")
        s.add_argument("--json", action="store_true", help="machine-readable output")
        s.add_argument("--no-refresh", action="store_true",
                       help="skip the automatic index refresh")

    li = add("like", cmd_like, "papers similar to a paper or a description")
    li.add_argument("target", nargs="+", help="a result number, a path, or free text")
    li.add_argument("-n", type=int, default=10)
    li.add_argument("--json", action="store_true")
    li.add_argument("--no-refresh", action="store_true")

    for name, fn, hlp in (("show", cmd_show, "metadata and abstract"),
                          ("open", cmd_open, "open the PDF"),
                          ("where", cmd_where, "which folder it lives in")):
        s = add(name, fn, hlp)
        s.add_argument("target", nargs="+")
        s.add_argument("--no-refresh", action="store_true",
                       help="skip the automatic index refresh")
        if name != "open":
            s.add_argument("--json", action="store_true")
        if name == "where":
            s.add_argument("--full", action="store_true", help="print the full path")

    st = add("stats", cmd_stats, "coverage, duplicates, blind spots")
    st.add_argument("--json", action="store_true")
    st.add_argument("--no-refresh", action="store_true",
                    help="skip the automatic index refresh")

    add("map", cmd_map, "regenerate _LIBRARY-MAP.md from disk")

    t = add("topics", cmd_topics, "open the visual topic map in a browser")
    t.add_argument("--rebuild", action="store_true",
                   help="redraw it from the index first")
    t.add_argument("--no-refresh", action="store_true",
                   help="skip the automatic index refresh")

    add("doctor", cmd_doctor, "what is installed and what is missing")

    sk = add("skill", cmd_skill, "install the Claude Code skill for this library")
    sk.add_argument("--dest", help="where to write it (default: <library>/" + SKILL_DEST + ")")
    sk.add_argument("--force", action="store_true")

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.no_color or getattr(args, "json", False):
        report.set_color(False)
    try:
        sys.exit(args.func(args) or 0)
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:  # `paper search ... | head`
        try:
            sys.stdout.close()
        finally:
            os._exit(0)


if __name__ == "__main__":
    main()
