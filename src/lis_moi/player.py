"""Streaming audio playback with sounddevice: sentences are queued while they are synthesized."""

from __future__ import annotations

import threading
from collections import deque

import numpy as np


class PlaybackError(RuntimeError):
    pass


class StreamPlayer:
    """Plays queued (index, audio) chunks; `current_index` tells which one is audible."""

    def __init__(self, sample_rate: int):
        self.sr = sample_rate
        self._queue: deque[tuple[int, np.ndarray]] = deque()
        self._chunk: np.ndarray | None = None
        self._chunk_index = -1
        self._pos = 0
        self._lock = threading.Lock()
        self._input_done = False
        self._done = False
        self.paused = False
        self.buffering = True
        self._stream = None

    # ------------------------------------------------------------ control

    def start(self) -> None:
        import sounddevice as sd

        try:
            self._stream = sd.OutputStream(
                samplerate=self.sr, channels=1, dtype="float32", blocksize=1024, callback=self._callback
            )
            self._stream.start()
        except Exception as e:  # noqa: BLE001
            raise PlaybackError(
                "Impossible d'utiliser la sortie audio. Vérifiez que des haut-parleurs ou un casque "
                f"sont connectés.\nDétail : {e}"
            ) from e

    def feed(self, index: int, audio: np.ndarray) -> None:
        with self._lock:
            self._queue.append((index, np.asarray(audio, dtype=np.float32)))

    def end_of_input(self) -> None:
        with self._lock:
            # A short tail of silence so the device plays the last samples before we stop it.
            last = self._queue[-1][0] if self._queue else self._chunk_index
            self._queue.append((last, np.zeros(int(0.3 * self.sr), dtype=np.float32)))
            self._input_done = True

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def stop(self) -> None:
        s, self._stream = self._stream, None
        if s is not None:
            try:
                s.abort()
                s.close()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._queue.clear()
            self._done = True

    # ------------------------------------------------------------ state

    @property
    def current_index(self) -> int:
        return self._chunk_index

    @property
    def is_done(self) -> bool:
        return self._done

    # ------------------------------------------------------------ audio thread

    def _callback(self, outdata, frames, time_info, status) -> None:  # noqa: ARG002
        out = outdata[:, 0]
        if self.paused:
            out.fill(0)
            return
        filled = 0
        with self._lock:
            while filled < frames:
                if self._chunk is None or self._pos >= len(self._chunk):
                    if not self._queue:
                        self._chunk = None
                        if self._input_done:
                            self._done = True
                        else:
                            self.buffering = True
                        break
                    self._chunk_index, self._chunk = self._queue.popleft()
                    self._pos = 0
                    self.buffering = False
                n = min(frames - filled, len(self._chunk) - self._pos)
                out[filled : filled + n] = self._chunk[self._pos : self._pos + n]
                self._pos += n
                filled += n
        if filled < frames:
            out[filled:] = 0
