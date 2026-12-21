"""Opt-in, local, score-only observer. Never imports capture or steering code."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

import scene

_HERE = Path(__file__).resolve().parent
_FRAME_SHAPE = (1040, 1280, 3)
_CLASSES = ("pine", "road", "hive", "tree")
_STAGES = frozenset({
    "pre_fire", "early_flight", "landing", "field_exit",
    "return_approach", "return_recovery", "hive_prompt", "conversion_end",
})
_MAX_RECORDS = 64
_MAX_WEIGHT_BYTES = 512 * 1024
_KEYS = ("mean", "scale", "w", "b", "v", "c")


@dataclass(frozen=True)
class _Weights:
    arrays: tuple
    digest: str


def _load(path, shapes):
    # Hash the exact same bytes used for inference, even if someone later
    # replaces the file. No pickle or user input is accepted.
    with path.open("rb") as f:
        raw = f.read(_MAX_WEIGHT_BYTES + 1)
    if len(raw) > _MAX_WEIGHT_BYTES:
        raise ValueError("Shadow model file exceeds size limit")
    with np.load(BytesIO(raw), allow_pickle=False) as model:
        arrays = tuple(model[key] for key in _KEYS)
    for array, shape in zip(arrays, shapes, strict=True):
        if (array.shape != shape or array.dtype != np.float32
                or not np.isfinite(array).all()):
            raise ValueError("Unexpected shadow model weights")
        array.setflags(write=False)
    if (arrays[1] <= 0).any():
        raise ValueError("Unexpected shadow model feature scale")
    return _Weights(arrays, sha256(raw).hexdigest())


def _candidate_features(bgr, deployed_features):
    # Match train_eval.features without calling its training module or
    # changing OpenCV/BLAS global settings in the observer's caller.
    small = cv2.resize(bgr, (96, 78), interpolation=cv2.INTER_AREA)[17:63, 12:84]
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    cells = []
    for row in np.array_split(hsv, 2, axis=0):
        for cell in np.array_split(row, 3, axis=1):
            h, s, v = cv2.split(cell)
            usable = (s > 55) & (v > 40)
            cells.extend(np.bincount((h[usable] // 15).ravel(), minlength=12) / h.size)
            cells.extend([float((v < 50).mean()), float((s < 45).mean())])
    return np.r_[deployed_features, np.array(cells, dtype="f")]


class ShadowScorer:
    """Observe existing full BGR frames; never capture, steer, or write by default.

    Construct once outside the capture loop. Call observe only on selected
    phases, not each video frame. A busy observer drops concurrent calls.
    The caller owns the frame and must not mutate it during the synchronous call.
    The JSON includes scores, not action recommendations or image-derived data
    other than these scores. Retain it only for an authorized private run.
    """

    def __init__(self, *, max_records=32):
        if type(max_records) is not int or not 1 <= max_records <= _MAX_RECORDS:
            raise ValueError("max_records must be an integer from 1 through 64")
        self._deployed = _load(_HERE.parents[1] / "pine_net.npz",
                              ((180,), (180,), (180, 48), (48,), (48, 4), (4,)))
        self._candidate = _load(_HERE / "candidate_binary_pine.npz",
                                ((264,), (264,), (264, 32), (32,), (32, 1), (1,)))
        self._limit = max_records
        self._records = []
        self._invalid_or_failed = 0
        self._at_capacity = False
        self._lock = Lock()

    def observe(self, bgr, *, stage, elapsed_s):
        """Record scores only; return None for both recorded and skipped samples."""
        if not self._lock.acquire(blocking=False):
            return
        try:
            if len(self._records) >= self._limit:
                self._at_capacity = True
                return
            # Reject cropped, resized, malformed, cross-process, or tagged
            # user frames by contract; the caller verifies capture provenance.
            if (not isinstance(bgr, np.ndarray) or bgr.shape != _FRAME_SHAPE
                    or bgr.dtype != np.uint8
                    or type(stage) is not str or stage not in _STAGES
                    or type(elapsed_s) not in (float, int)
                    or not 0 <= elapsed_s <= 86_400):
                self._invalid_or_failed = min(self._invalid_or_failed + 1, 9999)
                return
            try:
                rgb = scene.features(bgr)
                mean, scale, w, b, v, c = self._deployed.arrays
                logits = np.tanh(((rgb - mean) / scale) @ w + b) @ v + c
                p = np.exp(logits - logits.max())
                top = int(p.argmax())
                total = p.sum()
                deployed_top = float(p[top] / total)
                deployed_pine = float(p[0] / total)

                feat = _candidate_features(bgr, rgb)
                mean, scale, w, b, v, c = self._candidate.arrays
                x = ((feat - mean) / scale).clip(-5, 5)
                z = (np.tanh(x @ w + b) @ v + c).item()
                candidate_pine = float(1 / (1 + np.exp(-np.clip(z, -30, 30))))
                if not all(isfinite(a) for a in (deployed_top, deployed_pine, candidate_pine)):
                    raise ValueError("Non-finite shadow score")
                self._records.append({
                    "stage": stage, "elapsed_s": round(float(elapsed_s), 3),
                    "deployed_class": _CLASSES[top], "deployed_confidence": round(deployed_top, 7),
                    "deployed_pine_score": round(deployed_pine, 7),
                    "candidate_pine_score": round(candidate_pine, 7),
                })
            except (cv2.error, ValueError, TypeError, OverflowError, FloatingPointError):
                self._invalid_or_failed = min(self._invalid_or_failed + 1, 9999)
        finally:
            self._lock.release()

    def to_json(self):
        """Serialize a snapshot: no paths, scene captures, feature vectors or identifiers."""
        with self._lock:
            return json.dumps({
                "schema": "pine-shadow-scores-v1",
                "deployed_sha256": self._deployed.digest,
                "candidate_sha256": self._candidate.digest,
                "capacity_reached": self._at_capacity,
                "invalid_or_failed": self._invalid_or_failed,
                "records": self._records,
            }, separators=(",", ":"), allow_nan=False)
