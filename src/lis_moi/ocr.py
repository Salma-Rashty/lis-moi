"""OCR with Apple's Vision framework (on-device, offline), French + English, accurate mode."""

from __future__ import annotations

import io
import math
from pathlib import Path

# Vision misses lines of small text: images smaller than this (longest side, pixels) are
# enlarged first, up to 4 times. A 236 × 347 phone screenshot loses whole lines otherwise.
MIN_SIDE = 1200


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

    if path is not None:
        enlarged = _enlarge(path)
        if enlarged is not None:
            path, data = None, enlarged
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
        lines.append((cands[0].string(), box.origin.y, box.size.height, box.origin.x, box.size.width))
    return _lines_to_text(_attach_names(lines))


def _enlarge(path: Path) -> bytes | None:
    """PNG bytes of a small image enlarged for OCR, or None (big enough, or not readable by PIL)."""
    try:
        from PIL import Image

        with Image.open(path) as img:
            side = max(img.size)
            if side >= MIN_SIDE:
                return None
            f = min(4, math.ceil(MIN_SIDE / side))
            big = img.convert("RGB").resize((img.width * f, img.height * f), Image.LANCZOS)
    except Exception:  # noqa: BLE001 - HEIC without a plugin, odd formats: OCR the file as is
        return None
    buf = io.BytesIO()
    big.save(buf, format="PNG")
    return buf.getvalue()


Box = tuple[str, float, float, float, float]  # text, y, height, x, width (normalized, origin bottom-left)


def _attach_names(boxes: list[Box]) -> list[Box]:
    """Put a short box from the left of the page (a speaker's name in its own column) in front
    of the text box on the same row: Vision often reads the two columns separately, and the
    name would end up on its own line, or far from its reply."""
    out = list(boxes)
    gone: set[int] = set()
    for i, (text, y, h, x, w) in enumerate(boxes):
        if len(text.split()) > 3 or len(text) > 25 or text.rstrip()[-1:] in ".!?…,;" or x + w > 0.4:
            continue
        best = None
        for j, (_, y2, h2, x2, _) in enumerate(boxes):
            if j == i or j in gone or x2 < x + w - 0.01:
                continue
            overlap = min(y + h, y2 + h2) - max(y, y2)
            if overlap >= 0.5 * min(h, h2) and (best is None or x2 < boxes[best][3]):
                best = j
        if best is not None:
            t2, y2, h2, x2, w2 = out[best]
            out[best] = (f"{text} {t2}", min(y, y2), max(y + h, y2 + h2) - min(y, y2), x, x2 + w2 - x)
            gone.add(i)
    return [b for k, b in enumerate(out) if k not in gone]


def _lines_to_text(lines: list[Box]) -> str:
    """Join OCR lines; a vertical gap larger than ~1.4 line heights starts a new paragraph."""
    if not lines:
        return ""
    out = [lines[0][0]]
    for prev, cur in zip(lines, lines[1:]):
        _, py, ph, _, _ = prev
        text, cy, ch, _, _ = cur
        gap = py - (cy + ch)  # space between previous line's bottom and this line's top
        h = max(ph, ch, 1e-6)
        out.append(("\n\n" if gap > 0.9 * h else "\n") + text)
    return "".join(out)
