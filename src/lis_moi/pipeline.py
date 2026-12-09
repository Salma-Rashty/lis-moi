"""Turn editor text into a list of utterances (sentence + voice + pause) and render them."""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

import numpy as np

from .audio import WavWriter, silence, wav_to_m4a
from .dialogue import narrator_segments, parse_dialogue, sentences_for, speakable
from .tts import VoiceRegistry

PAUSE_SENTENCE = 0.18
PAUSE_SPEAKER = 0.35
PAUSE_PARAGRAPH = 0.55

MODE_NARRATOR = "narrator"
MODE_DIALOGUE = "dialogue"


@dataclass
class Utterance:
    start: int  # offsets in the editor text (for highlighting)
    end: int
    text: str  # what the engine speaks
    voice_id: str
    pause_after: float  # seconds of silence after this sentence (at speed 1.0)


def build_utterances(
    text: str,
    mode: str,
    narrator_voice: str,
    speaker_voices: dict[str, str] | None = None,
) -> list[Utterance]:
    parsed = parse_dialogue(text) if mode == MODE_DIALOGUE else narrator_segments(text)
    speaker_voices = speaker_voices or {}
    sentences = sentences_for(text, parsed)
    out: list[Utterance] = []
    for i, s in enumerate(sentences):
        spoken = speakable(text[s.start : s.end])
        if not re.search(r"\w", spoken):
            continue
        if spoken[-1] not in ".!?…;:,":
            spoken += "."  # gives the engines a natural falling intonation
        voice = speaker_voices.get(s.speaker, narrator_voice) if s.speaker else narrator_voice
        pause = PAUSE_SENTENCE
        if i + 1 < len(sentences):
            nxt = sentences[i + 1]
            between = text[s.end : nxt.start]
            if "\n" in between:
                both_narration = s.speaker is None and nxt.speaker is None
                new_paragraph = between.count("\n") > 1 or both_narration
                pause = PAUSE_PARAGRAPH if new_paragraph else PAUSE_SPEAKER
            elif nxt.speaker != s.speaker:
                pause = PAUSE_SPEAKER * 0.6
        out.append(Utterance(s.start, s.end, spoken, voice, pause))
    return out


class AudioCache:
    """Small LRU cache of synthesized sentences, so Save after Play is quick."""

    def __init__(self, max_bytes: int = 300_000_000):
        self._d: OrderedDict[tuple, np.ndarray] = OrderedDict()
        self._bytes = 0
        self._max = max_bytes
        self._lock = threading.Lock()

    def get(self, key: tuple) -> np.ndarray | None:
        with self._lock:
            a = self._d.get(key)
            if a is not None:
                self._d.move_to_end(key)
            return a

    def put(self, key: tuple, audio: np.ndarray) -> None:
        with self._lock:
            if key in self._d:
                return
            self._d[key] = audio
            self._bytes += audio.nbytes
            while self._bytes > self._max and self._d:
                _, old = self._d.popitem(last=False)
                self._bytes -= old.nbytes


class Synthesizer:
    def __init__(self, registry: VoiceRegistry, cache: AudioCache | None = None):
        self.registry = registry
        self.cache = cache or AudioCache()

    @property
    def sample_rate(self) -> int:
        return self.registry.sample_rate

    def speak(self, u: Utterance, speed: float) -> np.ndarray:
        """Audio for one utterance including its trailing pause."""
        key = (u.voice_id, u.text, round(speed, 2))
        audio = self.cache.get(key)
        if audio is None:
            audio = self.registry.synthesize(u.voice_id, u.text, speed)
            self.cache.put(key, audio)
        return np.concatenate([audio, silence(u.pause_after / speed, self.sample_rate)])

    def iter_audio(
        self, utterances: list[Utterance], speed: float, stop: threading.Event | None = None
    ) -> Iterator[tuple[int, np.ndarray]]:
        for i, u in enumerate(utterances):
            if stop is not None and stop.is_set():
                return
            yield i, self.speak(u, speed)

    def render(
        self,
        utterances: list[Utterance],
        speed: float,
        out_path: str | Path,
        progress: Callable[[int, int], None] | None = None,
        stop: threading.Event | None = None,
    ) -> bool:
        """Write the whole text to .wav or .m4a. Returns False if cancelled."""
        out_path = Path(out_path)
        is_m4a = out_path.suffix.lower() == ".m4a"
        wav_path = out_path.with_suffix(".tmp.wav") if is_m4a else out_path
        try:
            with WavWriter(wav_path, self.sample_rate) as w:
                for i, audio in self.iter_audio(utterances, speed, stop):
                    w.write(audio)
                    if progress:
                        progress(i + 1, len(utterances))
            if stop is not None and stop.is_set():
                wav_path.unlink(missing_ok=True)
                return False
            if is_m4a:
                wav_to_m4a(wav_path, out_path)
            return True
        finally:
            if is_m4a:
                wav_path.unlink(missing_ok=True)
