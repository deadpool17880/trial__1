"""Audio inference for Mission 02 using librosa features.

YAMNet / BirdNET are optional backends (tensorflow). When unavailable, a
lightweight librosa-feature classifier (MFCC + spectral) is used. Latency and
confidence thresholds are reported by the test harness.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    import librosa

    LIBROSA_OK = True
except Exception:
    LIBROSA_OK = False


CLASSES = ["animal_call", "chainsaw", "gunshot", "background"]


def load_audio(path: str, sr: int = 22050) -> Tuple[np.ndarray, int]:
    if not LIBROSA_OK:
        raise RuntimeError("librosa not installed")
    # soundfile first: it never touches the audioread path that imports aifc.
    import soundfile

    y, native = soundfile.read(path, dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if native != sr:
        y = librosa.resample(y, orig_sr=native, target_sr=sr)
    return y, sr


def features(y: np.ndarray, sr: int) -> np.ndarray:
    if not LIBROSA_OK:
        raise RuntimeError("librosa not installed")
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    mfcc_mean = mfcc.mean(axis=1)
    spec_centroid = librosa.feature.spectral_centroid(y=y, sr=sr).mean()
    zcr = librosa.feature.zero_crossing_rate(y).mean()
    rms = librosa.feature.rms(y=y).mean()
    rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr).mean()
    return np.concatenate([mfcc_mean, [spec_centroid, zcr, rms, rolloff]])


def backend_error() -> Optional[str]:
    """Why audio features cannot run here, or None.

    librosa imports lazily, so ``import librosa`` can succeed while its first use
    fails (for example on Python 3.13, which removed ``aifc``).
    """
    if not LIBROSA_OK:
        return "librosa missing"
    try:
        features(np.zeros(2048, dtype=np.float32), 22050)
    except ImportError as error:
        return f"audio backend unavailable: {error}"
    return None


def classify_array(y: np.ndarray, sr: int = 22050, threshold: float = 0.5) -> Dict[str, Any]:
    """Heuristic classifier returning label + confidence + latency_ms."""
    t0 = time.perf_counter()
    reason = backend_error()
    if reason:
        return {"label": "unknown", "confidence": 0.0, "latency_ms": 0.0, "reason": reason}
    f = features(y, sr)
    # Heuristic scoring based on spectral features (deterministic, no training).
    zcr = float(f[-3])
    rms = float(f[-2])
    centroid = float(f[-4])
    scores = {c: 0.25 for c in CLASSES}
    # Gunshot: high ZCR, sharp transient, high centroid
    if zcr > 0.15 and centroid > 3000:
        scores["gunshot"] += 0.5
    # Chainsaw: sustained mid centroid, moderate ZCR, high RMS
    if 1500 < centroid < 4000 and rms > 0.05 and zcr < 0.12:
        scores["chainsaw"] += 0.45
    # Animal call: lower centroid, tonal (low ZCR)
    if centroid < 2500 and zcr < 0.08:
        scores["animal_call"] += 0.4
    total = sum(scores.values())
    probs = {k: v / total for k, v in scores.items()}
    label = max(probs, key=probs.get)
    conf = probs[label]
    if conf < threshold:
        label = "background"
    latency = (time.perf_counter() - t0) * 1000.0
    return {"label": label, "confidence": round(float(conf), 4), "latency_ms": round(latency, 3), "probabilities": probs}


def classify_file(path: str, sr: int = 22050, threshold: float = 0.5) -> Dict[str, Any]:
    y, sr = load_audio(path, sr=sr)
    return classify_array(y, sr=sr, threshold=threshold)


def yamnet_available() -> bool:
    try:
        import tensorflow  # noqa: F401
        import tensorflow_hub  # noqa: F401

        return True
    except Exception:
        return False


def birdnet_available() -> bool:
    try:
        import birdnetlib  # noqa: F401

        return True
    except Exception:
        return False
