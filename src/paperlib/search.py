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


def fts_query(q, op=" ", literal=False):
    """op=' ' -> implicit AND (precise); op=' OR ' -> recall.

    Plain words are quoted so hyphens and punctuation cannot be read as operators.
    A query that already uses FTS5 syntax is passed through untouched — unless
    literal=True, which quotes every word regardless. That is the retry path for text
    that only looks like syntax: an all-caps title containing AND/OR/NOT, or a title
    with a stray double quote. Quoting makes those ordinary search terms.
    """
    if not literal and OPS.search(q):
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


def words(s):
    return [t for t in re.split(r"\W+", (s or "").lower()) if t]


def title_score(qtokens, title):
    """How well a filename matches what was typed. 0 means not at all.

    `paper title` cannot use BM25 for this: bm25() normalises by the length of the
    whole row, and weighting `body` 0.0 removes its contribution but not its drag on
    that normaliser — so a long PDF is penalised even when its title matches exactly.
    FTS gathers the candidates; the filename itself does the ranking.
    """
    tt = words(title)
    if not tt or not qtokens:
        return 0.0
    have = set(tt)
    hit = sum(1 for t in qtokens if t in have)
    if not hit:
        return 0.0
    recall = hit / len(qtokens)      # how much of the query the title contains
    precision = hit / len(have)      # how much of the title is the query
    return recall * (0.5 + 0.5 * precision)   # recall leads, precision ties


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
    except sqlite3.OperationalError:
        # None, not [] — the caller has to tell "FTS5 refused to parse this" apart
        # from "parsed fine, matched nothing" so it can retry the first as plain words.
        return None


def run(con, q, cols, limit, folder=None, year=None, sort_year=False):
    """Papers matching every term rank first; then fill with partial matches."""
    literal = False
    rows = _query(con, fts_query(q), cols, limit, folder, year, sort_year)
    if rows is None:
        # Looked like FTS5 syntax but would not parse — almost always ordinary text
        # in capitals, or a quote in a title. Retry with every word quoted.
        literal = True
        rows = _query(con, fts_query(q, literal=True), cols, limit,
                      folder, year, sort_year)
    if rows is None:
        print("bad query: could not be parsed as a search", file=sys.stderr)
        return []
    if len(rows) < limit and (literal or not OPS.search(q)) and len(q.split()) > 1:
        seen = {r["path"] for r in rows}
        more = _query(con, fts_query(q, " OR ", literal=literal), cols,
                      limit * 3, folder, year, sort_year) or []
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
            r = con.execute("SELECT * FROM docs WHERE path=?",
                            (paths[i],)).fetchone()
            if r is None:
                # The paper moved between the search and now, so the remembered
                # path no longer exists. The filename is the stable identifier —
                # it is the paper's title and it travels with the file.
                stem = os.path.splitext(os.path.basename(paths[i]))[0]
                r = con.execute("SELECT * FROM docs WHERE title=?",
                                (stem,)).fetchone()
            if r is not None:
                return r, None
            print("result #%s is no longer in the library (deleted or renamed "
                  "since the search)" % s, file=sys.stderr)
            return None, None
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
