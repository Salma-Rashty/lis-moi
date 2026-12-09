"""TTS engines (Kokoro and Piper) behind one voice registry.

All voices return mono float32 audio at the catalog sample rate (24 kHz).
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import paths
from .audio import resample


class VoiceError(RuntimeError):
    """A voice could not be loaded or used (message is user-facing French)."""


@dataclass(frozen=True)
class VoiceInfo:
    id: str
    label: str
    engine: str  # "kokoro" | "piper"
    voice: str | None = None  # kokoro voice name
    lang: str = "fr-fr"
    model: str | None = None  # piper model name
    speaker: str | None = None  # piper multi-speaker name


PREVIEW_TEXT = "Bonjour ! Voici ma voix. J'espère qu'elle vous plaira pour écouter vos textes."


class VoiceRegistry:
    def __init__(self, models_dir: Path | None = None, catalog: Path | None = None):
        self.models_dir = Path(models_dir or paths.models_dir())
        data = json.loads(Path(catalog or paths.catalog_path()).read_text(encoding="utf-8"))
        self.sample_rate: int = int(data["sample_rate"])
        self._kokoro_cfg = data["kokoro"]
        self.defaults = data.get("defaults", {})
        all_voices = [
            VoiceInfo(**{k: v for k, v in item.items() if k in VoiceInfo.__dataclass_fields__})
            for item in data["voices"]
        ]
        self.voices = [v for v in all_voices if self._files_present(v)]
        self.missing = [v for v in all_voices if v not in self.voices]
        self._kokoro = None
        self._piper: dict[str, object] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------ catalog

    def _files_present(self, v: VoiceInfo) -> bool:
        if v.engine == "kokoro":
            names = [self._kokoro_cfg["model"], self._kokoro_cfg["voices"]]
        elif v.engine == "piper":
            names = [f"{v.model}.onnx", f"{v.model}.onnx.json"]
        else:
            return False
        return all((self.models_dir / n).exists() for n in names)

    def get(self, voice_id: str) -> VoiceInfo:
        for v in self.voices:
            if v.id == voice_id:
                return v
        raise VoiceError(f"La voix « {voice_id} » n'est pas disponible.")

    def ids(self) -> list[str]:
        return [v.id for v in self.voices]

    def default_narrator(self) -> str | None:
        d = self.defaults.get("narrator")
        return d if d in self.ids() else (self.ids()[0] if self.voices else None)

    def default_for_speaker(self, index: int) -> str | None:
        order = [v for v in self.defaults.get("dialogue", []) if v in self.ids()] or self.ids()
        return order[index % len(order)] if order else None

    # ------------------------------------------------------------ engines

    def _get_kokoro(self):
        if self._kokoro is None:
            from kokoro_onnx import Kokoro

            try:
                self._kokoro = Kokoro(
                    str(self.models_dir / self._kokoro_cfg["model"]),
                    str(self.models_dir / self._kokoro_cfg["voices"]),
                )
            except Exception as e:  # noqa: BLE001
                raise VoiceError(f"Impossible de charger la voix Kokoro : {e}") from e
        return self._kokoro

    def _get_piper(self, model: str):
        if model not in self._piper:
            from piper_tts import PiperVoice

            try:
                self._piper[model] = PiperVoice.load(str(self.models_dir / f"{model}.onnx"))
            except Exception as e:  # noqa: BLE001
                raise VoiceError(f"Impossible de charger la voix Piper {model} : {e}") from e
        return self._piper[model]

    def preload(self, voice_ids: list[str] | None = None) -> None:
        for vid in voice_ids or self.ids():
            v = self.get(vid)
            with self._lock:
                if v.engine == "kokoro":
                    self._get_kokoro()
                else:
                    self._get_piper(v.model)

    # ------------------------------------------------------------ synthesis

    def synthesize(self, voice_id: str, text: str, speed: float = 1.0) -> np.ndarray:
        """Speak one sentence. Returns float32 mono audio at self.sample_rate."""
        text = text.strip()
        if not re.search(r"\w", text):
            return np.zeros(0, dtype=np.float32)
        v = self.get(voice_id)
        speed = float(min(1.5, max(0.7, speed)))
        with self._lock:
            if v.engine == "kokoro":
                audio, sr = self._kokoro_synth(v, text, speed)
            else:
                audio, sr = self._piper_synth(v, text, speed)
        return resample(audio, sr, self.sample_rate)

    def _kokoro_synth(self, v: VoiceInfo, text: str, speed: float) -> tuple[np.ndarray, int]:
        k = self._get_kokoro()
        try:
            return k.create(text, voice=v.voice, speed=speed, lang=v.lang)
        except ValueError as e:
            if "Nothing to synthesize" in str(e):
                return np.zeros(0, dtype=np.float32), self.sample_rate
            raise

    def _piper_synth(self, v: VoiceInfo, text: str, speed: float) -> tuple[np.ndarray, int]:
        from piper_tts import SynthesisConfig

        pv = self._get_piper(v.model)
        cfg = pv.config
        speaker_id = None
        if v.speaker is not None:
            speaker_id = (getattr(cfg, "speaker_id_map", None) or {}).get(v.speaker)
            if speaker_id is None:
                raise VoiceError(f"Locuteur « {v.speaker} » introuvable dans {v.model}.")
        base = getattr(cfg, "length_scale", None) or 1.0
        syn = SynthesisConfig(speaker_id=speaker_id, length_scale=base / speed)
        chunks = list(pv.synthesize(text, syn_config=syn))
        if not chunks:
            return np.zeros(0, dtype=np.float32), cfg.sample_rate
        audio = np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32)
        return audio, chunks[0].sample_rate
