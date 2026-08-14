"""Keeping the index in step with the folder.

The index is never explicitly out of date: every search compares the folder against
it first (a walk of ~1000 files costs a few milliseconds) and quietly indexes anything
added, moved, renamed or deleted before answering. Detection is by path + size +
mtime, so edits and moves are caught too, not just new files.
"""

import os
import sys

from . import report
from .db import connect, upsert
from .extract import extract


def walk(lib):
    for root, dirs, files in os.walk(lib.root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.lower().endswith(".pdf") and not f.startswith("."):
                yield os.path.relpath(os.path.join(root, f), lib.root)


def refresh(lib, con, rebuild=False, quiet=False, ocr_langs=("en",), workers=None):
    """Bring the index in line with the folder. Returns (added, removed)."""
    on_disk = set(walk(lib))
    known = {r["path"]: (r["mtime"], r["size"])
             for r in con.execute("SELECT path,mtime,size FROM docs")}

    gone = set(known) - on_disk
    for p in gone:
        rid = con.execute("SELECT id FROM docs WHERE path=?", (p,)).fetchone()[0]
        con.execute("DELETE FROM fts WHERE docid=?", (rid,))
        con.execute("DELETE FROM docs WHERE id=?", (rid,))

    todo = []
    for p in sorted(on_disk):
        if rebuild or p not in known:
            todo.append(p)
        else:
            st = os.stat(lib.abs(p))
            if abs(st.st_mtime - known[p][0]) > 1 or st.st_size != known[p][1]:
                todo.append(p)

    if not quiet:
        print("%d PDFs on disk | %d removed | %d to (re)extract"
              % (len(on_disk), len(gone), len(todo)), flush=True)
    elif todo or gone:
        bits = []
        if todo:
            bits.append("%d new/changed" % len(todo))
        if gone:
            bits.append("%d removed" % len(gone))
        print("\x1b[2mindexing %s…\x1b[0m" % " and ".join(bits),
              file=sys.stderr, flush=True)

    if not todo:
        con.commit()
        if gone or rebuild:
            open(lib.stale, "w").close()
        return 0, len(gone)

    errors = _run_extract(lib, con, todo, quiet, ocr_langs, workers)
    con.commit()

    if errors:
        out = sys.stderr if quiet else sys.stdout
        print("%d file(s) could not be read:" % len(errors), file=out)
        for e in errors[:20]:
            # both the path and the exception text can carry PDF-derived bytes
            print("  ", report.safe(e["path"]), "->", report.safe(e["error"]),
                  file=out)

    open(lib.stale, "w").close()  # `paper like` refits its matrix on next use
    return len(todo), len(gone)


def _run_extract(lib, con, todo, quiet, ocr_langs, workers):
    """Extract in parallel, committing as we go. Falls back to serial on one worker."""
    from concurrent.futures import ProcessPoolExecutor

    jobs = [(lib.root, p, list(ocr_langs) if ocr_langs else None) for p in todo]
    if workers is None:
        workers = max(2, (os.cpu_count() or 4) - 2)

    errors, done = [], 0

    def consume(row):
        if "error" in row:
            errors.append(row)
        else:
            upsert(con, row)

    if workers <= 1:
        results = map(extract, jobs)
        for row in results:
            done += 1
            consume(row)
            if done % 50 == 0:
                con.commit()
                if not quiet:
                    print("  %d/%d" % (done, len(todo)), flush=True)
        return errors

    with ProcessPoolExecutor(max_workers=workers) as ex:
        for row in ex.map(extract, jobs, chunksize=4):
            done += 1
            consume(row)
            if done % 50 == 0:
                con.commit()
                if not quiet:
                    print("  %d/%d" % (done, len(todo)), flush=True)
    return errors


def auto(lib, args):
    """Open the index, self-healing first unless told not to. The check costs ~6 ms."""
    con = connect(lib)
    if not getattr(args, "no_refresh", False) and not os.environ.get("PAPER_NO_AUTOINDEX"):
        refresh(lib, con, quiet=True, ocr_langs=getattr(args, "ocr_langs", ("en",)))
    return con
