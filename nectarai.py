"""Dots viewport models. Only pixels go in, only descriptive scores come out."""
from functools import lru_cache
from pathlib import Path
import time
from zipfile import BadZipFile

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
PROJECTOR = np.random.default_rng(1520).normal(0, .27, (264, 96)).astype("f")


@lru_cache(maxsize=3)
def _load(name):
    size = 520 if name == "row_spatial" else 96
    with np.load(ROOT / f"viewport_{name}_v1.npz", allow_pickle=False) as data:
        center = data["mean" if size == 520 else "center"]
        weights = center, data["scale"], data["w"], data["b"]
    if (any(x.shape != (size,) for x in weights[:3]) or weights[3].shape != ()
            or not all(np.isfinite(x).all() for x in weights) or np.any(weights[1] <= 0)):
        raise ValueError("Повреждены веса NectarAI")
    return weights


def _predict(name, features):
    mean, scale, w, bias = _load(name)
    z = np.clip((features - mean) / scale, -4, 4) @ w + bias
    return float(1 / (1 + np.exp(-np.clip(z, -30, 30))))


def _viewport_features(world):
    h, w = world.shape[:2]
    crop = world[round(h*.05):round(h*.90), round(w*.15):round(w*.85)]
    image = cv2.resize(crop, (64, 40), interpolation=cv2.INTER_AREA)
    colors = cv2.resize(image, (10, 6), interpolation=cv2.INTER_AREA).astype("f").ravel() / 255
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    cells = []
    for y in (0, 20):
        for left, right in ((0, 21), (21, 42), (42, 64)):
            hue, sat, val = cv2.split(hsv[y:y+20, left:right])
            mask = (sat >= 55) & (val >= 40)
            cells.extend(np.bincount(hue[mask] // 15, minlength=12) / hue.size)
            cells.extend((np.mean(val < 50), np.mean(sat < 45)))
    base = np.r_[colors, np.array(cells, dtype="f")]
    return np.tanh((base - .35) @ PROJECTOR)


def _row_features(world):
    # The spatial classifier was trained with this exact 4 x 5 grid.
    roi = cv2.resize(world, (192, 115), interpolation=cv2.INTER_AREA)[8:108,16:176]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype("f") / 255
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3, scale=.25)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3, scale=.25)
    amplitude, angle = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    orientation = (angle * (9./180)).astype("i") % 9
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    output = []
    for y in range(0, 100, 25):
        for x in range(0, 160, 32):
            cell = np.s_[y:y+25, x:x+32]
            h, s, v = cv2.split(hsv[cell])
            a = amplitude[cell]
            hog = np.bincount(orientation[cell].ravel(), weights=np.minimum(a, .4).ravel(), minlength=9)
            output.extend(np.sqrt(hog / (hog.sum() + .5)))
            colorful = (s >= 65) & (v >= 48)
            palette = np.bincount(h[colorful] // 15, minlength=12) / a.size
            output.extend(np.sqrt(palette))
            output.extend([np.mean((s < 50) & (v > 202)),
                           np.mean((h >= 16) & (h <= 39) & (s > 90) & (v > 120)),
                           np.mean(v < 58), np.std(v) / 255, np.mean(a > .10)])
    return np.asarray(output, dtype="f")


def score(frame):
    if not isinstance(frame, np.ndarray) or frame.dtype != np.uint8:
        raise ValueError("Ожидается кадр BGR")
    if frame.shape == (1040, 1280, 3):
        world = frame[155:920]
    elif frame.shape == (383, 640, 3):
        world = frame
    else:
        raise ValueError("Неизвестный формат игрового кадра")
    features = _viewport_features(world)
    return dict(pine=_predict("pine", features), row=_predict("row_spatial", _row_features(world)),
                occlusion=_predict("occlusion", features))


def describe(values):
    return (f"Оценки NectarAI • Pine {values['pine']:.2f}  ·  ряд {values['row']:.2f}"
            f"  ·  перекрытие {values['occlusion']:.2f}")


class Observer:
    """Bound CPU use and memory. Never capture frames or decide where to move."""
    def __init__(self, report):
        self.report = report
        self.stage = None
        self.next_sample = 0
        self.disabled = False

    def observe(self, frame, stage, attempt=None):
        now = time.monotonic()
        changed = stage != self.stage
        if self.disabled or (not changed and now < self.next_sample):
            return
        try:
            values = {k: round(v, 5) for k, v in score(frame).items()}
        except (ValueError, KeyError, OSError, EOFError, BadZipFile, cv2.error):
            self.disabled = True
            self.report("NectarAI • оценки недоступны. Проверьте формат кадра и файлы модели.")
            return
        self.next_sample = now + 2
        self.stage = stage
        if attempt is not None:
            attempt.setdefault("nectarai", {})[stage] = values
        if changed and stage in ("Посадка", "Поиск улья", "Возврат"):
            self.report(describe(values))
