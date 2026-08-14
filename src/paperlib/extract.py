"""Pull text and metadata out of one PDF.

`extract()` runs in a worker process, so it takes everything it needs as arguments
rather than reading module state, and it returns a plain dict.
"""

import hashlib
import os
import re

MAX_CHARS = 400_000
NO_TEXT = 500
MIN_CHARS_PER_PAGE = 100  # a scanned book still emits its page numbers, and over
                          # 500 pages that alone clears NO_TEXT
OCR_MAX_PAGES = 300       # past this it is a book: OCR costs many minutes, and
                          # full-text search of a textbook is rarely what you want.
                          # It stays title-only, and `stats` says so.

ABSTRACT_RE = re.compile(
    r"\bA\s?B\s?S\s?T\s?R\s?A\s?C\s?T\b|\bAbstract\b|\bSummary\b", re.I)
STOP_RE = re.compile(
    r"\b(1\.?\s*Introduction|I\.\s*INTRODUCTION|Introduction|Keywords?|"
    r"KEYWORDS?|Index Terms)\b")
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
MAX_YEAR = 2027  # anything later on page 1 is a grant number or a typo

# a year sitting next to one of these is the publication year, not a download stamp
CUE_RE = re.compile(
    r"(?:©|\(c\)|Copyright|Published|Accepted|Received|Revised|Vol\.?|Volume|"
    r"Proceedings|arXiv:\d{4}\.\d{4,5}v?\d*\s*\[?[^\]]*\]?)[^\n]{0,80}?"
    r"\b(19[5-9]\d|20[0-4]\d)\b|"
    r"\b(19[5-9]\d|20[0-4]\d)\b[^\n]{0,20}?(?:©|\(c\)|Copyright)", re.I)


def find_abstract(head):
    """From the first 'Abstract'-ish marker to Introduction/keywords."""
    m = ABSTRACT_RE.search(head)
    if m:
        tail = head[m.end():m.end() + 3000]
        s = STOP_RE.search(tail)
        abstract = (tail[:s.start()] if s else tail[:1800]).strip()
        if len(abstract) >= 60:
            return abstract
    return head[:1200].strip()


def find_year(head, meta):
    """PDF metadata date, else the most plausible year on page 1."""
    cued = [int(g) for m in CUE_RE.finditer(head[:2500])
            for g in m.groups() if g and int(g) <= MAX_YEAR]
    if cued:
        return str(max(cued))  # (c) / Published / Vol. - the real one
    cand = [int(y) for y in YEAR_RE.findall(head) if int(y) <= MAX_YEAR]
    if cand:
        return str(max(cand))  # fall back to the latest year on page 1
    d = meta.get("creationDate") or meta.get("modDate") or ""
    dm = re.search(r"(19|20)\d{2}", d)
    return dm.group(0) if dm else ""


def md5_hasher():
    """Change detection only — never a security check. Saying so explicitly keeps it
    working on FIPS-mode systems, where a plain hashlib.md5() raises."""
    try:
        return hashlib.md5(usedforsecurity=False)
    except TypeError:  # builds that do not accept the keyword
        return hashlib.md5()


def md5(path):
    h = md5_hasher()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract(job):
    """job = (library_root, relpath, ocr_langs|None). Returns a row dict or an error marker.

    ocr_langs is None to disable OCR entirely.
    """
    root, relpath, ocr_langs = job
    from .pdf import open_pdf

    full = os.path.join(root, relpath)
    try:
        st = os.stat(full)
        doc = open_pdf(full)
        parts, chars = [], 0
        for page in doc:
            t = page.get_text("text")
            parts.append(t)
            chars += len(t)
            if chars > MAX_CHARS:
                break
        body = "\n".join(parts)[:MAX_CHARS]
        meta = doc.metadata or {}
        pages = doc.page_count
        doc.close()

        # Is there a real text layer? An absolute floor is not enough on its own: a
        # scanned 500-page book still emits one page number per page, and that alone
        # clears NO_TEXT while leaving the document effectively empty. Density catches
        # those. `not truncated` is the guard that matters — a genuine book we stopped
        # reading at MAX_CHARS shows a low density purely because we stopped, and
        # without it every long textbook would be queued for OCR it does not need.
        txt = len(body.strip())
        truncated = len(body) >= MAX_CHARS
        blank = txt < NO_TEXT or (not truncated and pages
                                  and txt / pages < MIN_CHARS_PER_PAGE)

        # ocr: 0 = has a text layer, 1 = OCR succeeded, 2 = tried or declined
        ocr = 0
        if blank and ocr_langs:
            from . import ocr as ocr_mod
            if ocr_mod.backend() is not None:
                # 2 before the attempt, so a document we decline to OCR because it is
                # too long still reports as unsearchable instead of silently vanishing
                ocr = 2
                if pages <= OCR_MAX_PAGES:
                    try:
                        text, _score = ocr_mod.ocr_pdf_gated(full, tuple(ocr_langs))
                        if len(text.strip()) >= NO_TEXT:
                            body = text[:MAX_CHARS]
                            ocr = 1
                    except Exception:  # noqa: BLE001 - a failed OCR is not a failed index
                        pass

        head = body[:6000]

        doi = ""
        dm = re.search(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", head)
        if dm:
            doi = dm.group(0).rstrip(".,;")

        arxiv = ""
        am = re.search(r"arXiv:\s?(\d{4}\.\d{4,5}(v\d+)?)", head)
        if am:
            arxiv = am.group(1)

        return dict(
            path=relpath,
            folder=os.path.dirname(relpath) or ".",
            title=os.path.splitext(os.path.basename(relpath))[0],
            meta_title=(meta.get("title") or "").strip()[:400],
            authors=(meta.get("author") or "").strip()[:300],
            year=find_year(head, meta), doi=doi, arxiv=arxiv,
            pages=pages, chars=len(body), ocr=ocr,
            size=st.st_size, mtime=st.st_mtime, md5=md5(full),
            abstract=find_abstract(head), body=body)
    except Exception as e:  # noqa: BLE001
        return dict(path=relpath, error="%s: %s" % (type(e).__name__, e))
