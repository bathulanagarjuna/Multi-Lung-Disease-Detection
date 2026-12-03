"""Rendering of Grad-CAM maps (NumPy / OpenCV only).

The raw class-activation maps (ReLU(sum_k alpha_k * A_k), 7x7 for a 224x224 input) are computed
from the real model's feature maps and gradients in engine.py and stored with each record.
This module only turns those raw maps into pictures.

Two scaling modes:
  per_class : each class map is min-max normalised on its own (the original app's behaviour).
              Every class therefore shows a "hot spot", even a class with a tiny probability.
  shared    : all five maps are divided by the single largest value across the five classes,
              so a weakly activated class looks weak next to a strongly activated one.
"""
from __future__ import annotations

from typing import Dict, Sequence, Tuple

import cv2
import numpy as np


def normalise_cams(raw: Dict[str, np.ndarray], mode: str = "per_class") -> Dict[str, np.ndarray]:
    """Return {class: map in [0,1]} (same low resolution as the input maps)."""
    out: Dict[str, np.ndarray] = {}
    if mode == "shared":
        peak = max((float(m.max()) for m in raw.values()), default=0.0)
        for name, m in raw.items():
            out[name] = (m / peak).astype(np.float32) if peak > 0 else np.zeros_like(m, dtype=np.float32)
        return out
    for name, m in raw.items():
        m = m - m.min()
        peak = float(m.max())
        out[name] = (m / peak).astype(np.float32) if peak > 0 else np.zeros_like(m, dtype=np.float32)
    return out


def heatmap_rgb(cam01: np.ndarray, size_wh: Tuple[int, int]) -> np.ndarray:
    """Upsample a [0,1] map to (width, height) and apply the JET colormap -> RGB uint8."""
    w, h = size_wh
    up = cv2.resize(cam01.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    up = np.clip(up, 0.0, 1.0)
    bgr = cv2.applyColorMap(np.uint8(255 * up), cv2.COLORMAP_JET)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def overlay_rgb(original_rgb: np.ndarray, heat_rgb: np.ndarray, opacity: float) -> np.ndarray:
    opacity = float(min(max(opacity, 0.0), 1.0))
    return cv2.addWeighted(original_rgb, 1.0 - opacity, heat_rgb, opacity, 0)


def cams_to_json(raw: Dict[str, np.ndarray]) -> Dict[str, list]:
    return {k: np.asarray(v, dtype=np.float32).round(6).tolist() for k, v in raw.items()}


def cams_from_json(data: Dict[str, Sequence]) -> Dict[str, np.ndarray]:
    return {k: np.asarray(v, dtype=np.float32) for k, v in data.items()}
