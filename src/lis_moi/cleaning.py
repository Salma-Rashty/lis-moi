"""Clean French text (often extracted from PDFs or OCR) before it is shown and spoken."""

from __future__ import annotations

import re
import statistics
import unicodedata
from collections import Counter

# Characters that start a dialogue line in French typography.
DASHES = "—–-"
DIALOGUE_LINE_RE = re.compile(r"^\s*[—–]\s*|^\s*-\s+")
# "Marie : Bonjour" / "MARIE: Bonjour" / "Jean-Pierre : …" / "Personne 2 : …"
SPEAKER_LINE_RE = re.compile(
    r"^\s*(?P<name>[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’.\-]*(?:\s[A-ZÀ-ÖØ-Þ][\wÀ-ÖØ-öø-ÿ'’.\-]*){0,2}(?:\s\d{1,2})?)"
    r"\s?:\s*(?P<text>\S.*)$"
)

# Words that legitimately follow a hyphen at a line break ("peut-|être", "dit-|il").
_KEEP_HYPHEN_AFTER = {
    "être", "là", "ci", "même", "mêmes", "il", "ils", "elle", "elles", "on", "je", "tu",
    "nous", "vous", "t", "moi", "toi", "lui", "leur", "y", "en", "le", "la", "les",
}

_TERMINAL = ".!?…»:;\"”)"

_PAGE_NUMBER_RE = re.compile(
    r"^\s*(?:[-–—]\s*)?(?:page\s+|p\.\s*)?\d{1,4}(?:\s*(?:/|sur|of)\s*\d{1,4})?(?:\s*[-–—])?\s*$",
    re.IGNORECASE,
)


def normalize_chars(text: str) -> str:
    """Unify spaces, quotes, apostrophes, ligatures and line endings."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Ligatures and other compatibility characters (ﬁ, ﬂ, ﬀ…) but keep « » and accents.
    text = "".join(unicodedata.normalize("NFKC", c) if c in "ﬀﬁﬂﬃﬄﬅﬆ" else c for c in text)
    text = unicodedata.normalize("NFC", text)
    text = text.replace("­", "")  # soft hyphen
    text = re.sub(r"[     \t]", " ", text)  # nbsp, thin spaces, tabs
    text = re.sub(r"[​‌‍﻿]", "", text)  # zero-width
    text = text.replace("\f", "\n\n")
    # pdfium marks a hyphen at a line break as \x02; drop it and other control chars.
    text = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[’‘‛`´]", "'", text)
    text = re.sub(r"[“„‟]", "« ", text)
    text = text.replace("”", " »")
    text = text.replace("‹", "« ").replace("›", " »")
    text = text.replace("…", "...")
    # French spacing inside guillemets: exactly one space.
    text = re.sub(r"«\s*", "« ", text)
    text = re.sub(r"\s*»", " »", text)
    # Straight double quotes: pair them into guillemets.
    text = _pair_straight_quotes(text)
    text = re.sub(r" {2,}", " ", text)
    text = re.sub(r" +\n", "\n", text)
    text = re.sub(r"\n +", "\n", text)
    return text


def _pair_straight_quotes(text: str) -> str:
    out, open_ = [], False
    for c in text:
        if c == '"':
            out.append("« " if not open_ else " »")
            open_ = not open_
        else:
            out.append(c)
    if open_:  # unbalanced: give up, keep original
        return text
    return "".join(out)


def is_dialogue_start(line: str) -> bool:
    s = line.lstrip()
    return bool(DIALOGUE_LINE_RE.match(s) or SPEAKER_LINE_RE.match(s) or s.startswith("«"))


def fix_hyphenation(text: str) -> str:
    """Join words split across lines with a hyphen: 'exem-\\nple' -> 'exemple'."""

    def repl(m: re.Match) -> str:
        before, after = m.group(1), m.group(2)
        if after.lower() in _KEEP_HYPHEN_AFTER or after[:1].isupper():
            return f"{before}-{after}"
        return before + after

    return re.sub(r"(\w+)-\n[ ]*(\w+)", repl, text)


def remove_page_artifacts(pages: list[str]) -> list[str]:
    """Drop page numbers and running headers/footers repeated across pages."""
    if not pages:
        return pages

    def key(line: str) -> str:
        return re.sub(r"\d+", "#", line.strip().lower())

    edge_counts: Counter[str] = Counter()
    for p in pages:
        lines = [l for l in p.split("\n") if l.strip()]
        edges = {key(l) for l in lines[:2] + lines[-2:] if len(l.strip()) <= 80}
        edge_counts.update(edges)
    # A short line at the top/bottom of at least half the pages (and 2+ pages) is a running header.
    threshold = max(2, (len(pages) + 1) // 2)
    repeated = {k for k, n in edge_counts.items() if n >= threshold and len(pages) >= 2 and k.strip("# ")}

    cleaned = []
    for p in pages:
        lines = p.split("\n")
        nonblank = [i for i, l in enumerate(lines) if l.strip()]
        edge_idx = set(nonblank[:2] + nonblank[-2:])
        keep = []
        for i, l in enumerate(lines):
            if i in edge_idx and (_PAGE_NUMBER_RE.match(l) or key(l) in repeated):
                continue
            if _PAGE_NUMBER_RE.match(l) and l.strip():
                continue
            keep.append(l)
        cleaned.append("\n".join(keep))
    return cleaned


def join_broken_lines(text: str) -> str:
    """Merge lines that were wrapped inside a paragraph, keeping dialogue lines separate."""
    paragraphs = re.split(r"\n\s*\n", text)
    all_lines = [l for p in paragraphs for l in p.split("\n") if l.strip()]
    lengths = [len(l) for l in all_lines]
    median = statistics.median(lengths) if lengths else 0
    hard_wrapped = len(all_lines) >= 4 and 35 <= median <= 110

    out_pars = []
    for par in paragraphs:
        lines = [l.strip() for l in par.split("\n") if l.strip()]
        if not lines:
            continue
        merged = [lines[0]]
        for nxt in lines[1:]:
            cur = merged[-1]
            if _should_join(cur, nxt, median, hard_wrapped):
                merged[-1] = cur + " " + nxt
            else:
                merged.append(nxt)
        out_pars.append("\n".join(merged))
    return "\n\n".join(out_pars)


def _should_join(cur: str, nxt: str, median: float, hard_wrapped: bool) -> bool:
    if is_dialogue_start(nxt):
        return False
    ends_terminal = cur.rstrip()[-1:] in _TERMINAL
    if not ends_terminal:
        if nxt[:1].islower() or nxt[:1] in ",;)":
            return True
        # A long line without final punctuation was wrapped; a short one is a title.
        return len(cur) >= max(30, 0.6 * median)
    # Sentence ended exactly at the line end: only join in hard-wrapped prose.
    return hard_wrapped and len(cur) >= 0.75 * median and not cur.endswith(":")


def clean_text(text: str, pages: list[str] | None = None, join_lines: bool = True) -> str:
    """Full cleaning pipeline. Pass `pages` (e.g. from a PDF) to strip headers/footers.

    With join_lines=False the original line breaks are kept (input for the AI corrector,
    which rebuilds lines and dialogue turns itself)."""
    if pages is not None:
        pages = [normalize_chars(p) for p in pages]
        text = "\n\n".join(remove_page_artifacts(pages))
    else:
        text = normalize_chars(text)
    text = fix_hyphenation(text)
    if join_lines:
        text = join_broken_lines(text)
    text = re.sub(r"[ ]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
