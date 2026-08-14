"""One place that knows how to import PyMuPDF.

The module was renamed `fitz` -> `pymupdf` in 1.24.3; the old name still works but
prints a deprecation warning on every import, which in a process pool means one line
per worker. Prefer the new name and fall back.
"""


def open_pdf(path):
    try:
        import pymupdf
    except ImportError:  # PyMuPDF < 1.24.3
        import fitz as pymupdf
    return pymupdf.open(path)
