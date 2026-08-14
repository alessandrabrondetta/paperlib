"""Rendering results — for a terminal, or as JSON for another program.

Every command that produces output supports --json. That is what makes the tool
LLM-agnostic: `paper search "x" --json | your-llm "summarise these"` works with any
assistant, and nothing here ever calls a model itself.
"""

import json
import os
import re
import sys

from .search import HI, HI_END

BOLD, DIM, YELLOW, RESET = "\x1b[1m", "\x1b[2m", "\x1b[1;33m", "\x1b[0m"

_COLOR = None


def use_color():
    global _COLOR
    if _COLOR is None:
        _COLOR = (sys.stdout.isatty()
                  and not os.environ.get("NO_COLOR")
                  and os.environ.get("TERM") != "dumb")
    return _COLOR


def set_color(on):
    global _COLOR
    _COLOR = on


def c(text, code):
    return "%s%s%s" % (code, text, RESET) if use_color() else text


# Titles come from filenames and the rest comes out of the PDF, so any of it can
# contain ANSI escape sequences that repaint the terminal, clear the screen or hide
# output. Strip control characters at every point where that text reaches stdout.
# \t and \n are left in — the whitespace collapsing below deals with those — and
# \x7f-\x9f covers the C1 controls, which include a single-byte CSI.
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Same, but keeping HI/HI_END (\x02/\x03) so clean_snip can still colour them.
_CTRL_KEEP_HI = re.compile(r"[\x00-\x01\x04-\x08\x0b-\x1f\x7f-\x9f]")


def safe(s):
    """Text from a PDF or a filename, made safe to print to a terminal."""
    return _CTRL.sub("", "" if s is None else str(s))


def clean_snip(s, color=True):
    """Collapse whitespace and turn highlight markers into ANSI, or drop them."""
    s = _CTRL_KEEP_HI.sub("", s or "")
    s = re.sub(r"\s+", " ", s.strip())
    if color and use_color():
        return s.replace(HI, YELLOW).replace(HI_END, RESET)
    return s.replace(HI, "").replace(HI_END, "")


def folder_label(folder):
    """`.` is how a paper loose in the library root is stored; say so in words."""
    return "(library root)" if folder == "." else safe(folder)


def wrap(s, w=92):
    out, line = [], ""
    for word in s.split():
        if len(line) + len(word) + 1 > w:
            out.append(line)
            line = word
        else:
            line = ("%s %s" % (line, word)).strip()
    if line:
        out.append(line)
    return out


FIELDS = ("path", "folder", "title", "authors", "year", "doi", "arxiv",
          "pages", "chars", "ocr")

# What "search cannot see inside this" means, in one place. ocr = 2 is a document
# extract.py judged blank and either failed or declined to OCR; the char floor still
# catches anything indexed before that flag existed. The count and the listing below
# must use the same test, or the tool under-reports its own blind spots.
BLIND = "(ocr = 2 OR (chars < 500 AND ocr <> 1))"


# `path` and `abs_path` are deliberately left byte-exact below: they have to keep
# resolving on disk, so quoting them is the caller's problem. Everything else is
# display text, and `--json | jq -r` puts it straight back on a terminal.
RAW_FIELDS = ("path",)


def _safe_field(k, v):
    """Sanitise display strings only — ints and NULLs keep their JSON type."""
    return safe(v) if isinstance(v, str) and k not in RAW_FIELDS else v


def as_dict(lib, row, n=None):
    d = {k: _safe_field(k, row[k]) for k in FIELDS}
    d["abs_path"] = lib.abs(row["path"])
    if n is not None:
        d["n"] = n
    snip = clean_snip(_get(row, "snip"), color=False) or \
        clean_snip(_get(row, "asnip"), color=False)
    if snip:
        d["snippet"] = snip
    score = _get(row, "score")
    if score is not None:
        d["similarity"] = round(float(score), 4)
    return d


def _get(row, key):
    try:
        return row[key]
    except (IndexError, KeyError):
        return None


def emit_json(payload):
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def results(lib, rows, query=None, brief=False, as_json=False, header=None):
    """Print a result list. Callers have already called search.remember()."""
    # `paper like 3` passes the paper's own title as the query and header, so both
    # can carry whatever was in the filename.
    if as_json:
        emit_json({"query": safe(query) if query else query, "count": len(rows),
                   "results": [as_dict(lib, r, i)
                               for i, r in enumerate(rows, 1)]})
        return

    if header:
        print(c(safe(header), DIM))
    if not rows:
        print("no matches" + (" for %r" % query if query else ""))
        return

    for i, r in enumerate(rows, 1):
        yr = " (%s)" % safe(r["year"]) if r["year"] else ""
        print("\n%s%s" % (c("%3d. %s" % (i, safe(r["title"])), BOLD), yr))
        print("     %s" % c(folder_label(r["folder"]), DIM))
        if not brief:
            snip = clean_snip(_get(r, "snip")) or clean_snip(_get(r, "asnip"))
            if snip:
                print("     %s" % snip)
    print("\n%s" % c("%d result(s) · `paper open N` · `paper show N` · `paper like N`"
                     % len(rows), DIM))


def detail(lib, row, as_json=False):
    if as_json:
        d = as_dict(lib, row)
        d["abstract"] = re.sub(r"\s+", " ", safe(row["abstract"])).strip()
        emit_json(d)
        return
    print(c(safe(row["title"]), BOLD))
    for k in ("folder", "year", "authors", "pages", "doi", "arxiv"):
        if row[k]:
            print("  %-8s %s" % (k, folder_label(row[k]) if k == "folder"
                                 else safe(row[k])))
    print("  %-8s %s" % ("file", safe(lib.abs(row["path"]))))
    if row["ocr"] == 1:
        print("  %-8s %s" % ("text", "recovered by OCR — wording may be imperfect"))
    ab = re.sub(r"\s+", " ", safe(row["abstract"])).strip()
    if ab:
        print("\n" + "\n".join(wrap(ab[:1600])))


def stats(lib, con, as_json=False):
    q = lambda sql: con.execute(sql).fetchone()["c"]  # noqa: E731
    n = q("SELECT COUNT(*) c FROM docs")
    noscan = q("SELECT COUNT(*) c FROM docs WHERE " + BLIND)
    ocrd = q("SELECT COUNT(*) c FROM docs WHERE ocr = 1")
    noyear = q("SELECT COUNT(*) c FROM docs WHERE year=''")
    dups = con.execute("SELECT md5, COUNT(*) c, GROUP_CONCAT(path, ' || ') p "
                       "FROM docs GROUP BY md5 HAVING c > 1").fetchall()
    folders = con.execute(
        "SELECT CASE WHEN instr(folder,'/')>0 "
        "THEN substr(folder,1,instr(folder,'/')-1) ELSE folder END t, "
        "COUNT(*) c FROM docs GROUP BY t ORDER BY c DESC").fetchall()
    blind = [r["path"] for r in con.execute(
        "SELECT path FROM docs WHERE " + BLIND + " ORDER BY path")]

    if as_json:
        from . import ocr as ocr_mod
        emit_json({
            "library": lib.root,
            "papers": n, "searchable": n - noscan, "image_only": noscan,
            "ocred": ocrd, "year_detected": n - noyear,
            "ocr_backend": ocr_mod.backend_name(),
            "duplicate_groups": [d["p"].split(" || ") for d in dups],
            "by_folder": {r["t"]: r["c"] for r in folders},
            "no_text_layer": blind,
        })
        return

    print("library             %s" % safe(lib.root))
    print("indexed papers      %d" % n)
    print("searchable text     %d  (%d scanned/image-only)" % (n - noscan, noscan))
    if ocrd:
        print("  ... of which OCR'd %d  (PDFs unmodified)" % ocrd)
    print("year detected       %d" % (n - noyear))
    print("byte-identical dups %d" % len(dups))
    for d in dups:
        for p in d["p"].split(" || "):
            print("   ", safe(p))
    print("\nby top-level folder:")
    for r in folders:
        print("  %5d  %s" % (r["c"], safe(r["t"])))
    if blind:
        from . import ocr as ocr_mod
        print("\nno text layer (search cannot see inside these):")
        for p in blind[:30]:
            print("   ", safe(p))
        if len(blind) > 30:
            print("    … and %d more" % (len(blind) - 30))
        if ocr_mod.backend() is None:
            print(c("\n  no OCR backend installed — see `paper doctor`", DIM))
