"""Offline audio classification smoke tests (synthetic clips)."""

import pytest
pytest.importorskip("soundfile")

import numpy as np
import soundfile as sf
from pathlib import Path
import tempfile

from bonus.mission02.audio import backend_error, classify_array, CLASSES

if backend_error():
    pytest.skip(backend_error(), allow_module_level=True)


def _tone(freq, dur=1.0, sr=22050, amp=0.3):
    t = np.arange(int(dur * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_animal_call_classified():
    y = _tone(700, dur=1.0)
    # add slow AM
    t = np.arange(len(y)) / 22050
    y = (y * (0.5 + 0.5 * np.sin(2 * np.pi * 4 * t))).astype(np.float32)
    res = classify_array(y)
    assert res["label"] in CLASSES
    assert 0.0 <= res["confidence"] <= 1.0
    assert res["latency_ms"] >= 0.0


def test_gunshot_high_zcr():
    sr = 22050
    y = np.zeros(22050, dtype=np.float32)
    y[0:200] = 1.0  # impulse
    y[200:] = np.random.default_rng(0).normal(0, 0.05, len(y) - 200).astype(np.float32)
    res = classify_array(y)
    assert res["label"] in CLASSES
    assert res["latency_ms"] < 1000.0


def test_chainsaw_sustained():
    sr = 22050
    t = np.arange(sr) / sr
    y = (0.4 * np.sign(np.sin(2 * np.pi * 120 * t))).astype(np.float32)
    y += np.random.default_rng(1).normal(0, 0.05, sr).astype(np.float32)
    res = classify_array(y)
    assert res["label"] in CLASSES


def test_thresholding():
    y = np.zeros(22050, dtype=np.float32)
    res = classify_array(y, threshold=0.99)
    assert res["label"] == "background"


def test_file_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "clip.wav"
        y = _tone(500, dur=0.5)
        sf.write(str(p), y, 22050)
        from bonus.mission02.audio import classify_file

        r = classify_file(str(p))
        assert r["label"] in CLASSES
        assert r["latency_ms"] >= 0.0
