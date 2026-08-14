"""Full-text search over the FTS5 index.

`search` weights title 12x, authors 4x, abstract 3x, body 1x under BM25. Terms are
ANDed first, so papers containing *all* your words come first; the remaining slots
are filled with OR matches, so a long query never comes back empty.
"""

import json
import os
import re
import sqlite3
import sys

# Snippet highlights are marked with control characters here and turned into ANSI
# (or stripped) at render time, so the same row can go to a terminal or to JSON.
HI, HI_END = "\x02", "\x03"

SEARCH_WEIGHTS = "12.0, 4.0, 3.0, 1.0"  # title, authors, abstract, body
TITLE_WEIGHTS = "1.0, 0.0, 0.0, 0.0"

OPS = re.compile(r'["*]|\b(AND|OR|NOT|NEAR)\b')


def fts_query(q, op=" "):
    """op=' ' -> implicit AND (precise); op=' OR ' -> recall.

    Plain words are quoted so hyphens and punctuation cannot be read as operators.
    A query that already uses FTS5 syntax is passed through untouched.
    """
    if OPS.search(q):
        return q
    out = []
    for t in re.split(r"\s+", q.strip()):
        if not t:
            continue
        star = t.endswith("*")
        t = t.strip("*").replace('"', "")
        if t:
            out.append('"%s"%s' % (t, "*" if star else ""))
    return op.join(out)


def _query(con, expr, cols, limit, folder, year, sort_year):
    where, params = ["fts MATCH ?"], [expr]
    if folder:
        where.append("d.folder LIKE ?")
        params.append("%%%s%%" % folder)
    if year:
        where.append("d.year >= ?")
        params.append(str(year))
    order = "d.year DESC, rank" if sort_year else "rank"
    sql = """
      SELECT d.*, bm25(fts,{cols}) AS rank,
             snippet(fts, 3, char(2), char(3), ' … ', 14) AS snip,
             snippet(fts, 2, char(2), char(3), ' … ', 14) AS asnip
      FROM fts JOIN docs d ON d.id = fts.docid
      WHERE {where} ORDER BY {order} LIMIT ?""".format(
        cols=cols, where=" AND ".join(where), order=order)
    params.append(limit)
    try:
        return con.execute(sql, params).fetchall()
    except sqlite3.OperationalError as e:
        print("bad query: %s" % e, file=sys.stderr)
        return []


def run(con, q, cols, limit, folder=None, year=None, sort_year=False):
    """Papers matching every term rank first; then fill with partial matches."""
    rows = _query(con, fts_query(q), cols, limit, folder, year, sort_year)
    if len(rows) < limit and not OPS.search(q) and len(q.split()) > 1:
        seen = {r["path"] for r in rows}
        more = _query(con, fts_query(q, " OR "), cols,
                      limit * 3, folder, year, sort_year)
        for r in more:
            if r["path"] not in seen:
                rows.append(r)
                if len(rows) >= limit:
                    break
    return rows


def remember(lib, rows):
    """Record the result order so `open 3` / `show 3` / `like 3` can refer to it."""
    try:
        with open(lib.last, "w", encoding="utf-8") as f:
            json.dump([r["path"] for r in rows], f)
    except OSError:
        pass


def resolve(lib, con, tokens):
    """A result number, a path fragment, or free text -> (row|None, text|None)."""
    s = " ".join(tokens)
    if s.isdigit() and len(s) <= 3:
        paths = []
        if os.path.exists(lib.last):
            try:
                with open(lib.last, encoding="utf-8") as f:
                    paths = json.load(f)
            except (OSError, ValueError):
                paths = []
        i = int(s) - 1
        if 0 <= i < len(paths):
            return con.execute("SELECT * FROM docs WHERE path=?",
                               (paths[i],)).fetchone(), None
        print("\x1b[33mno result #%s in the last search (%d result(s))\x1b[0m"
              % (s, len(paths)), file=sys.stderr)
        return None, None

    r = con.execute("SELECT * FROM docs WHERE path=? OR title=?", (s, s)).fetchone()
    if r:
        return r, None
    r = con.execute("SELECT * FROM docs WHERE path LIKE ? LIMIT 1",
                    ("%%%s%%" % s,)).fetchone()
    if r:
        return r, None
    return None, s
