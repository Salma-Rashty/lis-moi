import numpy as np
import pytest

from lis_moi.audio import join, read_wav, resample, wav_to_m4a, write_wav


def tone(sr, seconds=1.0, freq=440.0):
    t = np.arange(int(sr * seconds)) / sr
    return (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


@pytest.mark.parametrize("sr_in", [22050, 24000, 44100])
def test_resample_to_24k_keeps_duration_and_pitch(sr_in):
    out = resample(tone(sr_in), sr_in, 24000)
    assert abs(len(out) - 24000) <= 2
    spectrum = np.abs(np.fft.rfft(out))
    peak_hz = np.argmax(spectrum) * 24000 / len(out)
    assert abs(peak_hz - 440) < 3


def test_resample_accepts_int16():
    a = (tone(22050) * 32767).astype(np.int16)
    out = resample(a, 22050, 24000)
    assert out.dtype == np.float32 and np.abs(out).max() <= 0.6


def test_join_mixed_rates_with_gaps():
    chunks = [(tone(24000, 0.5), 24000), (tone(44100, 0.5), 44100), (tone(22050, 0.5), 22050)]
    out = join(chunks, 24000, gaps=[0.25, 0.25, 0.0])
    assert abs(len(out) - int(24000 * 2.0)) <= 3
    # the gap after the first chunk is silent
    assert np.all(out[12000 + 100 : 12000 + 5000] == 0)


def test_join_empty():
    assert join([], 24000).size == 0


def test_wav_roundtrip(tmp_path):
    a = tone(24000, 0.3)
    write_wav(tmp_path / "x.wav", a, 24000)
    b, sr = read_wav(tmp_path / "x.wav")
    assert sr == 24000 and len(b) == len(a)
    assert np.max(np.abs(a - b)) < 1e-3


def test_m4a_export(tmp_path):
    write_wav(tmp_path / "x.wav", tone(24000, 1.0), 24000)
    wav_to_m4a(tmp_path / "x.wav", tmp_path / "x.m4a")
    data = (tmp_path / "x.m4a").read_bytes()
    assert len(data) > 1000 and b"ftyp" in data[:16]
