"""Image validation + the exact preprocessing used during training (NumPy / OpenCV / PIL only).

Training/inference pipeline (identical to the original app.py):
    RGB -> CLAHE on LAB L-channel (clip 2.0, 8x8) -> Resize(224,224, bilinear)
        -> /255 -> ImageNet mean/std normalisation -> CHW float32
"""
from __future__ import annotations

import io
from typing import Tuple

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from config import INPUT_SIZE, MAX_STORED_SIDE, MIN_IMAGE_SIDE

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(3, 1, 1)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(3, 1, 1)


class ImageError(ValueError):
    """Raised for user-correctable image problems (shown to the user as-is)."""


def load_image(data: bytes) -> Image.Image:
    """Decode + sanity-check an uploaded image. Returns an RGB PIL image."""
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()                       # detects truncated / corrupt files
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageError("The file could not be read as a valid PNG or JPG image.")
    if img.format not in ("PNG", "JPEG"):
        raise ImageError("Only PNG and JPG/JPEG images are supported.")
    if min(img.size) < MIN_IMAGE_SIDE:
        raise ImageError(f"Image is too small (minimum {MIN_IMAGE_SIDE}x{MIN_IMAGE_SIDE} pixels).")
    img = img.convert("RGB")
    longest = max(img.size)
    if longest > MAX_STORED_SIDE:
        scale = MAX_STORED_SIDE / longest
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    return img


def clahe_rgb(img: Image.Image) -> Image.Image:
    """Same CLAHE as training: LAB L-channel, clipLimit=2.0, tileGridSize=(8,8)."""
    arr = np.array(img.convert("RGB"))
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    return Image.fromarray(cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB))


def to_model_input(processed: Image.Image) -> np.ndarray:
    """CLAHE-processed RGB image -> float32 array shaped (1, 3, 224, 224).

    Equivalent to torchvision Resize((224,224)) + ToTensor + Normalize on a PIL image.
    """
    resized = processed.resize((INPUT_SIZE, INPUT_SIZE), Image.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32).transpose(2, 0, 1) / 255.0
    arr = (arr - IMAGENET_MEAN) / IMAGENET_STD
    return np.ascontiguousarray(arr[None], dtype=np.float32)


def prepare(data: bytes) -> Tuple[Image.Image, Image.Image, np.ndarray]:
    """bytes -> (original RGB, CLAHE-processed RGB, model input array)."""
    original = load_image(data)
    processed = clahe_rgb(original)
    return original, processed, to_model_input(processed)
