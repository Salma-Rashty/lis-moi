"""Safety checks: reject a corrected chunk that changed too much or lost words."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz.distance import Levenshtein

# Tuned on samples/noisy (see scripts/eval_correction.py): genuine OCR/typography fixes and
# dialogue re-formatting stay above ~0.9; paraphrases, summaries and translations fall below 0.8.
MIN_SIMILARITY = 0.85
MAX_WORD_DRIFT = 0.08  # relative difference in word count
MIN_WORD_SLACK = 2  # always allow this many words of difference (labels, split words)

_FORMAT_CHARS = re.compile(r"[\s—–\-«»\"':;,.!?…()]+")


def content_key(text: str) -> str:
    """What must not change: letters and digits, case-insensitive, in order.

    Whitespace, dashes, guillemets and punctuation are formatting: the corrector is allowed
    to change them (dialogue normalization, French typography)."""
    t = unicodedata.normalize("NFC", text).lower()
    return _FORMAT_CHARS.sub("", t)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text)


def _fold(word: str) -> str:
    w = unicodedata.normalize("NFD", word.lower())
    w = "".join(c for c in w if not unicodedata.combining(c))
    # common OCR confusions (applied to both sides, so collisions are harmless)
    return w.translate(str.maketrans({"0": "o", "1": "l", "|": "l", "i": "l"})).replace("rn", "m")


def novel_words(original: str, corrected: str) -> list[str]:
    """Words of `corrected` that are not an OCR-scale edit of some word of `original`.

    A corrected word may differ from an original word by accents, case, l/I/1, 0/o, rn/m
    and one or two more characters; it may also be two original words glued together or
    a piece of a split one. Anything else is a new word (rewriting)."""
    orig = [_fold(w) for w in words(original)]
    pool = set(orig)
    joined = {a + b for a, b in zip(orig, orig[1:])}
    out = []
    for w in words(corrected):
        f = _fold(w)
        if f in pool or f in joined or (len(f) >= 4 and any(f in o for o in pool)):
            continue
        if len(f) <= 3:
            out.append(w)  # short words must match exactly (after folding)
            continue
        tol = 1 if len(f) <= 5 else 2
        if any(abs(len(o) - len(f)) <= tol and Levenshtein.distance(o, f, score_cutoff=tol) <= tol for o in pool):
            continue
        out.append(w)
    return out


def similarity(a: str, b: str) -> float:
    ka, kb = content_key(a), content_key(b)
    if not ka and not kb:
        return 1.0
    return 1.0 - Levenshtein.normalized_distance(ka, kb)


@dataclass
class GuardResult:
    ok: bool
    similarity: float
    words_in: int
    words_out: int
    reason: str = ""


def check(original: str, corrected: str, min_similarity: float = MIN_SIMILARITY) -> GuardResult:
    sim = similarity(original, corrected)
    wi, wo = len(words(original)), len(words(corrected))
    if not corrected.strip() and original.strip():
        return GuardResult(False, sim, wi, wo, "texte vide")
    if abs(wi - wo) > max(MIN_WORD_SLACK, MAX_WORD_DRIFT * wi):
        return GuardResult(False, sim, wi, wo, f"nombre de mots modifié ({wi} → {wo})")
    if sim < min_similarity:
        return GuardResult(False, sim, wi, wo, f"trop de changements (similarité {sim:.0%})")
    new = novel_words(original, corrected)
    if new:
        return GuardResult(False, sim, wi, wo, "mots ajoutés ou remplacés : " + ", ".join(new[:5]))
    lost = novel_words(corrected, original)
    if lost:
        return GuardResult(False, sim, wi, wo, "mots supprimés : " + ", ".join(lost[:5]))
    return GuardResult(True, sim, wi, wo)
