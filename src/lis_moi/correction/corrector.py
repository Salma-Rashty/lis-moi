"""Run an engine over a whole text: chunk → correct → render → guard → stitch."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from ..cleaning import clean_text
from . import guard
from .chunking import Chunk, cut_overlap, make_chunks, stitch
from .engines import Engine
from .render import render


@dataclass
class ChunkReport:
    index: int
    original: str  # the chunk's own text (without overlap), rule-based cleaned
    corrected: str  # what was kept in the final text for this chunk
    accepted: bool
    similarity: float
    reason: str = ""
    seconds: float = 0.0


@dataclass
class CorrectionResult:
    text: str
    engine: str
    chunks: list[ChunkReport] = field(default_factory=list)
    seconds: float = 0.0
    cancelled: bool = False

    @property
    def rejected(self) -> list[ChunkReport]:
        return [c for c in self.chunks if not c.accepted]


def fallback(text: str) -> str:
    """Rule-based cleaning of a piece of text (used when a chunk is rejected)."""
    return clean_text(text)


class Corrector:
    """`engine` corrects every chunk. `backup` (optional, created lazily by a factory) gets a
    chance on chunks the guard rejected, before falling back to the original text."""

    def __init__(
        self,
        engine: Engine,
        min_similarity: float = guard.MIN_SIMILARITY,
        max_chars: int | None = None,
        backup: Callable[[], Engine] | None = None,
    ):
        self.engine = engine
        self.min_similarity = min_similarity
        self.max_chars = max_chars
        self._backup_factory = backup
        self._backup: Engine | None = None
        self.backup_used = 0

    def correct(
        self,
        text: str,
        progress: Callable[[int, int], None] | None = None,
        stop: threading.Event | None = None,
    ) -> CorrectionResult:
        t0 = time.time()
        kw = {"max_chars": self.max_chars} if self.max_chars else {}
        chunks = make_chunks(text, **kw)
        pieces: list[str] = []
        reports: list[ChunkReport] = []
        cancelled = False
        for ch in chunks:
            if stop is not None and stop.is_set():
                cancelled = True
                # keep the rest unchanged
                pieces.append(fallback(text[ch.start : ch.end]))
                reports.append(ChunkReport(ch.index, pieces[-1], pieces[-1], False, 1.0, "annulé"))
                continue
            pieces.append(self._one(text, ch, reports))
            if progress:
                progress(ch.index + 1, len(chunks))
        return CorrectionResult(stitch(pieces, chunks), self.engine.label, reports, time.time() - t0, cancelled)

    def _attempt(self, engine: Engine, ch: Chunk, text: str, retry: bool) -> tuple[str, guard.GuardResult]:
        original = text[ch.start : ch.end]
        model_in = ch.model_input(text)
        try:
            corrected_full = render(engine.correct(model_in, retry=retry), source=model_in)
        except Exception as e:  # noqa: BLE001 - any engine failure keeps the original
            return "", guard.GuardResult(False, 0.0, 0, 0, f"erreur : {e}")
        corrected = cut_overlap(model_in, corrected_full, ch.overlap_len)
        return corrected, guard.check(original, corrected, self.min_similarity)

    def _get_backup(self) -> Engine | None:
        if self._backup is None and self._backup_factory is not None:
            try:
                self._backup = self._backup_factory()
            except Exception:  # noqa: BLE001
                self._backup_factory = None
        return self._backup

    def _one(self, text: str, ch: Chunk, reports: list[ChunkReport]) -> str:
        original = text[ch.start : ch.end]
        t = time.time()
        # main engine, then once more with a firmer instruction, then the backup engine
        attempts = [(self.engine, False), (self.engine, True), ("backup", False)]
        corrected, g, first_reason = "", None, ""
        for engine, retry in attempts:
            if engine == "backup":
                engine = self._get_backup()
                if engine is None:
                    break
            corrected, g = self._attempt(engine, ch, text, retry)
            first_reason = first_reason or g.reason
            if g.ok:
                if engine is self._backup:
                    self.backup_used += 1
                break
        if g is None or not g.ok:
            kept = fallback(original)
            reason = first_reason if g is None or not g.reason else g.reason
            reports.append(ChunkReport(ch.index, kept, kept, False, g.similarity if g else 0.0, reason, time.time() - t))
            return kept
        reports.append(ChunkReport(ch.index, fallback(original), corrected, True, g.similarity, "", time.time() - t))
        return corrected

    def close(self) -> None:
        for e in (self.engine, self._backup):
            if e is not None:
                e.close()
