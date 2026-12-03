"""Orchestrates one analysis: preprocess -> real inference -> store -> render Grad-CAM on demand."""
from __future__ import annotations

import io
import json
from typing import Dict, Tuple

import numpy as np
from PIL import Image

from config import CLASSES, MODEL_CARD_PATH, RECORDS_DIR
from services import db
from services.gradcam import (cams_from_json, cams_to_json, heatmap_rgb, normalise_cams, overlay_rgb)
from services.preprocessing import prepare


def record_dir(record_id: int):
    return RECORDS_DIR / str(int(record_id))


def run_analysis(engine, data: bytes, filename: str, patient_id: str) -> int:
    """Returns the new record id. Raises ImageError for bad images, RuntimeError for model failures."""
    original, processed, model_input = prepare(data)
    probs, cams = engine.analyze(model_input)

    probs = np.asarray(probs, dtype=np.float64)
    if probs.shape != (len(CLASSES),) or not np.all(np.isfinite(probs)):
        raise RuntimeError("The model returned invalid probabilities.")
    if set(cams) != set(CLASSES):
        raise RuntimeError("Grad-CAM did not return a map for every class.")

    scores: Dict[str, float] = {c: round(float(probs[i]) * 100, 2) for i, c in enumerate(CLASSES)}
    best = int(np.argmax(probs))
    info = engine.info()

    record_id = db.insert_prediction(
        patient_id=patient_id, filename=filename, width=original.width, height=original.height,
        predicted_class=CLASSES[best], confidence=scores[CLASSES[best]], probabilities=scores,
        cams=cams_to_json(cams), model_name=str(info["name"]), model_file=str(info["checkpoint"]),
        engine="stub" if info.get("stub") else "torch",
    )
    try:
        folder = record_dir(record_id)
        folder.mkdir(parents=True, exist_ok=True)
        original.save(folder / "original.png")
        processed.save(folder / "processed.png")
        thumb = original.copy()
        thumb.thumbnail((160, 160))
        thumb.save(folder / "thumb.jpg", quality=88)
    except Exception:
        db.delete_prediction(record_id)
        raise
    return record_id


def render_gradcam(record_id: int, class_name: str, kind: str = "overlay", opacity: float = 0.45,
                   scaling: str = "per_class") -> Tuple[bytes, str]:
    """Render a class-specific Grad-CAM picture from the stored raw activation map.

    kind: 'overlay' (heatmap blended onto the ORIGINAL image) or 'heatmap' (colour map alone).
    Returns (bytes, mimetype). Raises LookupError if the record/image does not exist.
    """
    rec = db.get_prediction(record_id, with_cams=True)
    if rec is None:
        raise LookupError("Record not found.")
    if class_name not in CLASSES or class_name not in rec["cams"]:
        raise LookupError("Unknown disease class.")
    path = record_dir(record_id) / "original.png"
    if not path.is_file():
        raise LookupError("Stored image is missing.")
    original = np.array(Image.open(path).convert("RGB"))
    cams = normalise_cams(cams_from_json(rec["cams"]), "shared" if scaling == "shared" else "per_class")
    heat = heatmap_rgb(cams[class_name], (original.shape[1], original.shape[0]))
    buf = io.BytesIO()
    if kind == "heatmap":
        Image.fromarray(heat).save(buf, format="PNG")
        return buf.getvalue(), "image/png"
    Image.fromarray(overlay_rgb(original, heat, opacity)).save(buf, format="JPEG", quality=92)
    return buf.getvalue(), "image/jpeg"


def load_model_card() -> dict:
    try:
        return json.loads(MODEL_CARD_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
