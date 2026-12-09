"""OCR with Apple's Vision framework (on-device, offline), French + English, accurate mode."""

from __future__ import annotations

from pathlib import Path


class OCRError(RuntimeError):
    pass


def _handler_for(path: Path | None = None, data: bytes | None = None):
    import Vision
    from Foundation import NSURL, NSData, NSDictionary

    if path is not None:
        url = NSURL.fileURLWithPath_(str(path))
        return Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, NSDictionary.dictionary())
    nsdata = NSData.dataWithBytes_length_(data, len(data))
    return Vision.VNImageRequestHandler.alloc().initWithData_options_(nsdata, NSDictionary.dictionary())


def recognize(path: Path | None = None, data: bytes | None = None) -> str:
    """Return the recognized text, with blank lines between paragraphs."""
    import Vision

    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(["fr-FR", "en-US"])
    request.setUsesLanguageCorrection_(True)

    handler = _handler_for(path, data)
    ok, err = handler.performRequests_error_([request], None)
    if not ok:
        raise OCRError(str(err) if err else "Vision n'a pas pu lire l'image.")

    lines = []
    for obs in request.results() or []:
        cands = obs.topCandidates_(1)
        if not cands:
            continue
        box = obs.boundingBox()  # normalized, origin bottom-left
        lines.append((cands[0].string(), box.origin.y, box.size.height, box.origin.x))
    return _lines_to_text(lines)


def _lines_to_text(lines: list[tuple[str, float, float, float]]) -> str:
    """Join OCR lines; a vertical gap larger than ~1.4 line heights starts a new paragraph."""
    if not lines:
        return ""
    out = [lines[0][0]]
    for prev, cur in zip(lines, lines[1:]):
        _, py, ph, _ = prev
        text, cy, ch, _ = cur
        gap = py - (cy + ch)  # space between previous line's bottom and this line's top
        h = max(ph, ch, 1e-6)
        out.append(("\n\n" if gap > 0.9 * h else "\n") + text)
    return "".join(out)
