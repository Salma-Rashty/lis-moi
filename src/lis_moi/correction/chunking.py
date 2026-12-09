"""Split text into model-sized chunks aligned on paragraphs / dialogue turns, and stitch
the corrected chunks back together.

Each chunk carries a little *overlap* (the end of the previous chunk) so the model sees
the context, e.g. that it starts in the middle of a dialogue. After correction, the part
of the output that corresponds to the overlap is cut away by aligning input and output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz.distance import Levenshtein

from ..dialogue import split_sentences

MAX_CHARS = 1100  # new text per chunk (≈ 300–350 tokens of French)
OVERLAP_CHARS = 220  # context carried over from the previous chunk


@dataclass
class Chunk:
    index: int
    ov_start: int  # start of the overlap (== start for the first chunk)
    start: int  # start of the new text this chunk is responsible for
    end: int
    para_break_before: bool  # True if a blank line separates it from the previous chunk

    def model_input(self, text: str) -> str:
        return text[self.ov_start : self.end]

    @property
    def overlap_len(self) -> int:
        return self.start - self.ov_start


def _units(text: str, max_chars: int) -> list[tuple[int, int]]:
    """Paragraphs; paragraphs that are too long are split into lines, then sentences."""
    units: list[tuple[int, int]] = []
    for para in re.finditer(r"\S(?:.|\n(?!\s*\n))*", text):
        ps, pe = para.start(), para.end()
        if pe - ps <= max_chars:
            units.append((ps, pe))
            continue
        for line in re.finditer(r"[^\n]+", text[ps:pe]):
            ls, le = ps + line.start(), ps + line.end()
            if le - ls <= max_chars:
                units.append((ls, le))
            else:
                units.extend(_sentence_units(text, ls, le, max_chars))
    return units


def _sentence_units(text: str, s: int, e: int, max_chars: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    cur_s = None
    cur_e = s
    for ss, se in split_sentences(text, s, e):
        if cur_s is None:
            cur_s = ss
        elif se - cur_s > max_chars:
            out.append((cur_s, cur_e))
            cur_s = ss
        cur_e = se
    if cur_s is not None:
        out.append((cur_s, cur_e))
    return out


def make_chunks(text: str, max_chars: int = MAX_CHARS, overlap: int = OVERLAP_CHARS) -> list[Chunk]:
    units = _units(text, max_chars)
    chunks: list[Chunk] = []
    group: list[tuple[int, int]] = []

    def flush() -> None:
        if not group:
            return
        start, end = group[0][0], group[-1][1]
        if chunks:
            prev = chunks[-1]
            ov_start = _overlap_start(text, max(prev.start, start - overlap), start)
            between = text[prev.end : start]
            para = "\n\n" in between or bool(re.search(r"\n\s*\n", between))
        else:
            ov_start, para = start, False
        chunks.append(Chunk(len(chunks), ov_start, start, end, para))

    for u in units:
        if group and u[1] - group[0][0] > max_chars:
            flush()
            group = []
        group.append(u)
    flush()
    return chunks


def _overlap_start(text: str, lo: int, start: int) -> int:
    """First sentence/line boundary at or after lo (so the overlap starts cleanly)."""
    if lo >= start:
        return start
    window = text[lo:start]
    m = re.search(r"(?:\n|[.!?…»]\s)", window)
    if not m:
        return start  # no clean boundary: no overlap
    pos = lo + m.end()
    while pos < start and text[pos].isspace():
        pos += 1
    return pos if pos < start else start


# ---------------------------------------------------------------- stitching


def map_offset(src: str, dst: str, pos: int) -> int:
    """Position in dst that corresponds to position pos in src (character alignment)."""
    if pos <= 0:
        return 0
    if pos >= len(src):
        return len(dst)
    for op in Levenshtein.opcodes(src, dst):
        if op.src_start <= pos < op.src_end or (op.src_start == op.src_end == pos):
            if op.tag == "equal":
                return op.dest_start + (pos - op.src_start)
            if op.tag == "replace":
                span = max(1, op.src_end - op.src_start)
                return op.dest_start + round((pos - op.src_start) * (op.dest_end - op.dest_start) / span)
            return op.dest_start  # insert/delete
    return len(dst)


def cut_overlap(src: str, dst: str, overlap_len: int) -> str:
    """Drop the beginning of dst that corresponds to the first overlap_len chars of src."""
    if overlap_len <= 0:
        return dst
    guess = map_offset(src, dst, overlap_len)
    # Snap to a nearby line break, else a sentence end, else a space.
    best = None
    for pattern in (r"\n+", r"(?<=[.!?…»])\s+", r"\s+"):
        for m in re.finditer(pattern, dst[max(0, guess - 60) : guess + 60]):
            cut = max(0, guess - 60) + m.end()
            if best is None or abs(cut - guess) < abs(best - guess):
                best = cut
        if best is not None:
            break
    return dst[best if best is not None else guess :].lstrip()


def stitch(pieces: list[str], chunks: list[Chunk]) -> str:
    out = ""
    for piece, ch in zip(pieces, chunks):
        piece = piece.strip()
        if not piece:
            continue
        if out:
            out += "\n\n" if ch.para_break_before else "\n"
        out += piece
    return out
