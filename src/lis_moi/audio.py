"""Audio helpers: resampling, joining with pauses, WAV writing and M4A export."""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np
import soxr

AFCONVERT = "/usr/bin/afconvert"


def to_mono_float(audio: np.ndarray) -> np.ndarray:
    a = np.asarray(audio)
    if a.dtype == np.int16:
        a = a.astype(np.float32) / 32768.0
    a = a.astype(np.float32, copy=False)
    if a.ndim == 2:
        a = a.mean(axis=1)
    return a


def resample(audio: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    a = to_mono_float(audio)
    if sr_in == sr_out or a.size == 0:
        return a
    return soxr.resample(a, sr_in, sr_out, quality="HQ").astype(np.float32)


def silence(seconds: float, sr: int) -> np.ndarray:
    return np.zeros(max(0, int(round(seconds * sr))), dtype=np.float32)


def join(chunks: list[tuple[np.ndarray, int]], sr: int, gaps: list[float] | None = None) -> np.ndarray:
    """Resample every (audio, sample_rate) chunk to `sr` and concatenate with silent gaps.

    gaps[i] is the pause in seconds inserted after chunk i (default 0)."""
    parts: list[np.ndarray] = []
    for i, (a, chunk_sr) in enumerate(chunks):
        parts.append(resample(a, chunk_sr, sr))
        if gaps and i < len(gaps) and gaps[i] > 0:
            parts.append(silence(gaps[i], sr))
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(parts).astype(np.float32)


def float_to_int16(audio: np.ndarray) -> np.ndarray:
    return (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")


class WavWriter:
    """Stream mono 16-bit audio to a WAV file, chunk by chunk (for long documents)."""

    def __init__(self, path: str | Path, sr: int):
        self._w = wave.open(str(path), "wb")
        self._w.setnchannels(1)
        self._w.setsampwidth(2)
        self._w.setframerate(sr)
        self.frames = 0

    def write(self, audio: np.ndarray) -> None:
        data = float_to_int16(audio)
        self._w.writeframes(data.tobytes())
        self.frames += len(data)

    def close(self) -> None:
        self._w.close()

    def __enter__(self) -> "WavWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def write_wav(path: str | Path, audio: np.ndarray, sr: int) -> None:
    with WavWriter(path, sr) as w:
        w.write(audio)


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        if w.getnchannels() > 1:
            data = data.reshape(-1, w.getnchannels())
    return to_mono_float(data), sr


def wav_to_m4a(wav_path: str | Path, m4a_path: str | Path, bitrate: int = 64000) -> None:
    """Convert with macOS's built-in afconvert (AAC in an .m4a container)."""
    result = subprocess.run(
        [AFCONVERT, "-f", "m4af", "-d", "aac", "-b", str(bitrate), str(wav_path), str(m4a_path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"afconvert a échoué : {result.stderr.strip() or result.returncode}")
