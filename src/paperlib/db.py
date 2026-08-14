"""SQLite schema and connection.

`docs` holds one row per PDF plus a 20k head of the body; `fts` is an FTS5 index
over the full text, which is where BM25 ranking happens.
"""

import sqlite3
import sys

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE, folder TEXT, title TEXT,
  meta_title TEXT, authors TEXT, year TEXT, doi TEXT, arxiv TEXT,
  pages INT, chars INT, size INT, mtime REAL, md5 TEXT,
  abstract TEXT, body TEXT, ocr INT DEFAULT 0);
CREATE INDEX IF NOT EXISTS docs_md5 ON docs(md5);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
  title, authors, abstract, body, docid UNINDEXED,
  tokenize="unicode61 remove_diacritics 2");
"""

NO_FTS5 = """this Python's SQLite was built without the FTS5 extension, which
paperlib needs for search.

  macOS    the python.org installer and Homebrew's python both include it;
           some pyenv builds do not. `brew install python` is the easy fix.
  Linux    install a distro python (python3-full) rather than a minimal build.
"""


def connect(lib):
    lib.ensure_home()
    con = sqlite3.connect(lib.db)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
    except sqlite3.OperationalError as e:
        if "fts5" in str(e).lower():
            sys.exit(NO_FTS5)
        raise
    cols = {r[1] for r in con.execute("PRAGMA table_info(docs)")}
    if "ocr" not in cols:  # migrate an older index in place
        con.execute("ALTER TABLE docs ADD COLUMN ocr INT DEFAULT 0")
        con.commit()
    return con


def upsert(con, r):
    old = con.execute("SELECT id FROM docs WHERE path=?", (r["path"],)).fetchone()
    if old:
        con.execute("DELETE FROM fts WHERE docid=?", (old["id"],))
        con.execute("DELETE FROM docs WHERE id=?", (old["id"],))
    cur = con.execute(
        "INSERT INTO docs(path,folder,title,meta_title,authors,year,doi,arxiv,"
        "pages,chars,size,mtime,md5,abstract,body,ocr) VALUES"
        "(:path,:folder,:title,:meta_title,:authors,:year,:doi,:arxiv,:pages,"
        ":chars,:size,:mtime,:md5,:abstract,:body,:ocr)",
        dict(r, body=r["body"][:20000]))  # full text lives in fts; docs keeps a head
    con.execute(
        "INSERT INTO fts(title,authors,abstract,body,docid) VALUES(?,?,?,?,?)",
        (r["title"] + " " + r["meta_title"], r["authors"],
         r["abstract"], r["body"], cur.lastrowid))
