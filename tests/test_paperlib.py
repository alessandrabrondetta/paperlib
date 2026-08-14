"""Regression tests.

Every test here is a bug that actually happened, frozen so it cannot come back. Most of
the tricky logic in this package is pure functions over strings, which need no PDFs and
no library — that is why the bulk of this file runs in milliseconds. The handful of tests
that need an index build one from synthetic rows rather than real PDFs, so PyMuPDF is not
a test dependency.

    pip install -e ".[dev]"
    pytest
"""

import json

import pytest

from paperlib.config import Library
from paperlib.db import connect, upsert
from paperlib.extract import (MIN_CHARS_PER_PAGE, NO_TEXT, OCR_MAX_PAGES,
                              find_abstract, find_year, md5_hasher)
from paperlib.report import BLIND, clean_snip, safe
from paperlib.search import (HI, HI_END, fts_query, remember, resolve, title_score,
                             words)
from paperlib.similar import declutter
from paperlib.topics import JUNK


# --------------------------------------------------------------------------- fixtures

BODY = ("We measured switch costs across four sessions in ninety adults. " * 20)


def _row(path, title, body=BODY, **kw):
    r = dict(path=path, folder=path.rsplit("/", 1)[0] if "/" in path else ".",
             title=title, meta_title="", authors="", year="2021", doi="", arxiv="",
             pages=10, chars=len(body), size=1000, mtime=1.0, md5="x",
             abstract="An abstract.", body=body, ocr=0)
    r.update(kw)
    return r


@pytest.fixture
def lib(tmp_path):
    """A library with three indexed papers and no PDFs on disk."""
    library = Library(str(tmp_path))
    con = connect(library)
    for r in (_row("Alpha/Task switching and cognitive control.pdf",
                   "Task switching and cognitive control"),
              _row("Alpha/Working memory span limits.pdf", "Working memory span limits"),
              _row("Beta/Dopamine and reward learning.pdf", "Dopamine and reward learning")):
        upsert(con, r)
    con.commit()
    return library, con


# ------------------------------------------------- `title` ranking (was: BM25 skew)

def test_exact_title_beats_a_partial_match():
    q = words("cognitive control and task switching")
    assert (title_score(q, "Cognitive control and task switching")
            > title_score(q, "Task switching in bilinguals"))


def test_a_perfect_match_scores_one_regardless_of_paper_length():
    """The old BM25 path was skewed by body length; scoring the filename cannot be."""
    q = words("dopamine reward prediction error")
    assert title_score(q, "Dopamine reward prediction error") == 1.0


def test_no_shared_word_scores_zero():
    assert title_score(words("quantum chromodynamics"), "Working memory span") == 0.0


# ------------------------------------------------ query parsing (was: all-caps crash)

def test_capitalised_prose_is_not_treated_as_fts5_syntax():
    q = "FAILING TO FALSIFY- EVALUATING AND MITIGATING CONFIRMATION BIAS"
    assert fts_query(q) == q                       # looks like syntax on the first pass
    assert '"AND"' in fts_query(q, literal=True)   # the retry quotes every word


def test_a_title_containing_a_quote_still_returns_results(lib):
    """A stray quote used to be read as FTS5 syntax and error the whole query."""
    from paperlib.search import SEARCH_WEIGHTS, run
    _, con = lib
    assert run(con, 'LLMs Can Get "Brain Rot"!', SEARCH_WEIGHTS, 5) == []  # no crash


def test_deliberate_fts5_syntax_is_left_alone():
    for q in ('dopamine NOT reward', '"cognitive stability"', 'flexib*'):
        assert fts_query(q) == q


# ------------------------------------------- similarity vectors (was: page furniture)

def test_repeated_lines_are_dropped_before_vectorising():
    body = "\n".join(["bioRxiv preprint doi 10.1101 this version posted"] * 8
                     + ["a real sentence about memory consolidation"])
    out = declutter(body)
    assert "bioRxiv" not in out
    assert "memory consolidation" in out


def test_a_paper_without_furniture_is_untouched():
    body = "\n".join("Unique sentence number %d about cognition." % i for i in range(30))
    assert declutter(body) == body


def test_a_short_repeated_line_is_not_mistaken_for_furniture():
    body = "\n".join(["ok"] * 10 + ["a genuine sentence"])
    assert "ok" in declutter(body)          # below REPEAT_MINLEN


# ------------------------------------------------------------- cluster label filtering

def test_citation_and_venue_debris_is_rejected():
    for bad in ("al 2025", "wang et", "pnas", "isbn", "1998", "10 1073", "si appendix"):
        assert JUNK.search(bad), bad


def test_real_topic_words_survive_the_filter():
    for good in ("cognitive science", "algorithm", "nature", "allocation", "contentious"):
        assert not JUNK.search(good), good


# ------------------------------------------------------ output safety (terminal escapes)

def test_control_characters_are_stripped_before_printing():
    assert "\x1b" not in safe("Paper \x1b[2J\x1b[31mFAKE\x07 title")
    assert "\x9b" not in safe("C1 control \x9bA here")


def test_stripping_preserves_search_highlighting():
    from paperlib import report
    report.set_color(False)
    assert clean_snip("the %scognitive%s control" % (HI, HI_END)) == "the cognitive control"


def test_an_escape_next_to_a_highlight_marker_cannot_smuggle_through():
    from paperlib import report
    report.set_color(True)
    assert "\x1b[31m" not in clean_snip("%s\x1b[31mred%s" % (HI, HI_END))


# ------------------------------------------------------------- extraction heuristics

def test_year_prefers_a_cued_publication_year_over_a_download_stamp():
    assert find_year("Received 2019. Downloaded 2024 from the archive.", {}) == "2019"


def test_abstract_stops_at_the_introduction():
    text = ("Abstract We measured switch costs in ninety adults across four sessions "
            "and found that preparation reduced but did not eliminate them. "
            "Introduction Prior work has...")
    assert "Prior work" not in find_abstract(text)


def test_a_too_short_abstract_falls_back_to_page_one():
    """A stray 'Abstract' must not yield a three-word abstract."""
    assert "Introduction" in find_abstract("Abstract Too short. Introduction Real text.")


def test_md5_is_stable_and_flagged_non_security():
    import hashlib
    h = md5_hasher(); h.update(b"hello")
    assert h.hexdigest() == hashlib.md5(b"hello").hexdigest()


# --------------------------------------------- result numbers (was: broke after a move)

def test_a_result_number_resolves_to_its_paper(lib):
    library, con = lib
    rows = con.execute("SELECT * FROM docs ORDER BY id").fetchall()
    remember(library, rows)
    got, text = resolve(library, con, ["1"])
    assert text is None and got["path"] == rows[0]["path"]


def test_a_moved_paper_is_still_found_by_its_filename(lib):
    """The remembered path is stale after a move; the filename travels with the file."""
    library, con = lib
    rows = con.execute("SELECT * FROM docs ORDER BY id").fetchall()
    remember(library, rows)
    con.execute("UPDATE docs SET path=?, folder='Beta' WHERE id=?",
                ("Beta/" + rows[0]["path"].split("/")[-1], rows[0]["id"]))
    con.commit()
    got, _ = resolve(library, con, ["1"])
    assert got is not None and got["folder"] == "Beta"


def test_a_deleted_paper_reports_rather_than_silently_succeeding(lib):
    library, con = lib
    with open(library.last, "w", encoding="utf-8") as f:
        json.dump(["Ghost/Never existed.pdf"], f)
    got, text = resolve(library, con, ["1"])
    assert got is None and text is None


def test_a_title_fragment_resolves_without_searching_first(lib):
    library, con = lib
    got, _ = resolve(library, con, ["switching", "and", "cognitive"])
    assert got is not None and got["title"].startswith("Task switching")


# ------------------------------------------------------- blind spots (was: under-reported)

def test_stats_counts_a_declined_scan_as_unsearchable(lib):
    """ocr = 2 means extract judged it blank and failed or declined to OCR it."""
    library, con = lib
    upsert(con, _row("Beta/A scanned book.pdf", "A scanned book",
                     body="1 2 3", chars=600, pages=400, ocr=2))
    con.commit()
    n = con.execute("SELECT COUNT(*) c FROM docs WHERE " + BLIND).fetchone()["c"]
    assert n == 1


def test_scan_thresholds_are_ordered_sensibly():
    assert NO_TEXT > 0 and MIN_CHARS_PER_PAGE > 0 and OCR_MAX_PAGES > 0
    # a 400-page book emitting only page numbers must fall under the density rule
    assert (400 * 2) / 400 < MIN_CHARS_PER_PAGE


# ------------------------------------------------------------- topic map staleness

def test_the_path_signature_changes_when_a_paper_moves(lib):
    """Not mtime or count — a move changes neither, and a move breaks the map's links."""
    from paperlib.cli import _library_sig
    library, con = lib
    before = _library_sig(con)
    con.execute("UPDATE docs SET path='Gamma/Moved.pdf' WHERE id=1")
    con.commit()
    assert _library_sig(con) != before


def test_the_signature_is_stable_when_nothing_changes(lib):
    from paperlib.cli import _library_sig
    _, con = lib
    assert _library_sig(con) == _library_sig(con)
