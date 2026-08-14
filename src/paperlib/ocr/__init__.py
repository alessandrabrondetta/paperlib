"""OCR for scanned PDFs — optional, and never required.

A PDF with no text layer is invisible to full-text search. If an OCR backend is
available we render its pages and store the recognised text **in the database only** —
the PDF on disk is opened read-only and stays byte-identical.

Backends are tried in order of quality:

    vision     macOS built-in, no system install, excellent    pip install "paperlib[ocr-macos]"
    tesseract  cross-platform, good                            brew/apt install tesseract

With neither installed, scans are simply indexed by title and `paper stats` lists them.
Nothing breaks.

Language codes are short ISO ("en", "it"); each backend maps them to its own spelling.
"""

import re

PROBE_PAGES = 3      # OCR this many pages before committing to the whole document
MIN_WORDLIKE = 0.50  # printed scans score 0.75-0.85; handwriting scores about 0.25
MAX_PAGES = 250
DPI = 220            # enough for 10pt body text without ballooning memory

WORD_RE = re.compile(r"[A-Za-zÀ-ÿ']+")

_BACKEND = "unset"


def backend():
    """The best available backend module, or None. Probed once per process."""
    global _BACKEND
    if _BACKEND == "unset":
        _BACKEND = None
        for name in ("vision", "tesseract"):
            try:
                mod = __import__("paperlib.ocr." + name, fromlist=["available"])
            except Exception:  # noqa: BLE001 - a missing backend is not an error
                continue
            try:
                if mod.available():
                    _BACKEND = mod
                    break
            except Exception:  # noqa: BLE001
                continue
    return _BACKEND


def backend_name():
    b = backend()
    return b.NAME if b else None


def wordlike(text):
    """Fraction of tokens that look like real words. A cheap handwriting detector.

    Handwriting makes OCR engines produce confident nonsense, which would otherwise
    pollute the index with words the document does not contain.
    """
    toks = WORD_RE.findall(text)
    if len(toks) < 20:
        return 0.0
    return sum(1 for w in toks if len(w) >= 3) / len(toks)


def ocr_pdf_gated(path, langs=("en",), dpi=DPI):
    """OCR a few pages first; bail out if the result looks like noise.

    Returns (text, score). text is "" when there is no backend, or when the gate
    rejected the document.
    """
    b = backend()
    if b is None:
        return "", 0.0

    from ..pdf import open_pdf

    doc = open_pdf(path)
    try:
        n = min(doc.page_count, MAX_PAGES)
        probe = []
        for i in range(min(PROBE_PAGES, n)):
            png = doc[i].get_pixmap(dpi=dpi).tobytes("png")
            probe.append(b.recognize(png, langs))

        score = wordlike("\n".join(probe))
        if score < MIN_WORDLIKE:
            return "", score

        rest = []
        for i in range(len(probe), n):
            png = doc[i].get_pixmap(dpi=dpi).tobytes("png")
            rest.append(b.recognize(png, langs))
        return "\n\n".join(probe + rest), score
    finally:
        doc.close()
