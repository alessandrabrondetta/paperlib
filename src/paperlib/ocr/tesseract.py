"""Tesseract OCR backend — the cross-platform fallback.

Needs the `tesseract` binary on PATH:
    macOS    brew install tesseract tesseract-lang
    Debian   apt install tesseract-ocr tesseract-ocr-ita
    Windows  https://github.com/UB-Mannheim/tesseract/wiki
"""

import shutil
import subprocess

NAME = "tesseract"

LANGS = {"en": "eng", "it": "ita", "de": "deu", "fr": "fra",
         "es": "spa", "pt": "por", "zh": "chi_sim", "ja": "jpn", "ko": "kor"}

_INSTALLED = None
_LANGS_CACHE = None


def available():
    global _INSTALLED
    if _INSTALLED is None:
        _INSTALLED = shutil.which("tesseract") is not None
    return _INSTALLED


def _installed_langs():
    """Probed once per process: `recognize` runs per page, and shelling out for the
    language list on every page of a 200-page scan doubles the process count."""
    global _LANGS_CACHE
    if _LANGS_CACHE is None:
        try:
            r = subprocess.run(["tesseract", "--list-langs"],
                               capture_output=True, text=True, timeout=30)
            _LANGS_CACHE = set(r.stdout.split()[1:])
        except Exception:  # noqa: BLE001
            _LANGS_CACHE = set()
    return _LANGS_CACHE


def recognize(png, langs=("en",)):
    want = [LANGS.get(x, x) for x in langs]
    have = _installed_langs()
    if have:
        want = [x for x in want if x in have] or ["eng"]
    try:
        r = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "+".join(want), "--psm", "1"],
            input=png, capture_output=True, timeout=600)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""
