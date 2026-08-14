"""macOS Vision OCR backend. Requires: pip install "paperlib[ocr-macos]"."""

import sys

NAME = "vision"

LANGS = {"en": "en-US", "it": "it-IT", "de": "de-DE", "fr": "fr-FR",
         "es": "es-ES", "pt": "pt-BR", "zh": "zh-Hans", "ja": "ja-JP", "ko": "ko-KR"}


def available():
    if sys.platform != "darwin":
        return False
    try:
        import Quartz  # noqa: F401
        import Vision  # noqa: F401
        from Foundation import NSData  # noqa: F401
    except ImportError:
        return False
    return True


def recognize(png, langs=("en",)):
    import Quartz
    import Vision
    from Foundation import NSData

    src = Quartz.CGImageSourceCreateWithData(
        NSData.dataWithBytes_length_(png, len(png)), None)
    if src is None:
        return ""
    cg = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    if cg is None:
        return ""

    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(1)  # 1 = .accurate
    req.setUsesLanguageCorrection_(True)
    req.setRecognitionLanguages_([LANGS.get(x, x) for x in langs])

    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, _err = handler.performRequests_error_([req], None)
    if not ok:
        return ""

    lines = []
    for o in req.results() or []:
        cand = o.topCandidates_(1)
        if cand:
            box = o.boundingBox()
            # sort by (midY descending, minX ascending) ~= human reading order
            lines.append((-(box.origin.y + box.size.height / 2), box.origin.x,
                          cand[0].string()))
    lines.sort()
    return "\n".join(t for _, _, t in lines)
