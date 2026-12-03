"""Self-test of the trained model on YOUR machine (needs PyTorch + timm installed).

    python backend/check_model.py [optional_image.png]

What it verifies
  1. the checkpoint loads into EfficientNet-B0 and its class order matches the application,
  2. the NumPy preprocessing used by the web app equals torchvision's Resize+ToTensor+Normalize
     (only if torchvision is installed),
  3. inference returns 5 probabilities summing to 1,
  4. five class-specific Grad-CAM maps (7x7) are produced and are not identical to each other.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np                      # noqa: E402
from PIL import Image                   # noqa: E402

import config                           # noqa: E402
from services.engine import EngineUnavailable, TorchEngine  # noqa: E402
from services.preprocessing import clahe_rgb, to_model_input  # noqa: E402


def main() -> int:
    ok = True
    try:
        engine = TorchEngine(config.MODEL_PATH, config.CLASSES)
    except EngineUnavailable as exc:
        print("FAIL  model could not be loaded:\n", exc)
        return 1
    print(f"PASS  checkpoint loaded: {engine.model_path.name} on {engine.device}; classes = {config.CLASSES}")

    if len(sys.argv) > 1:
        img = Image.open(sys.argv[1]).convert("RGB")
        print("      using image:", sys.argv[1])
    else:
        rng = np.random.default_rng(0)
        img = Image.fromarray(rng.normal(110, 40, (300, 300, 3)).clip(0, 255).astype(np.uint8))
        print("      using a synthetic noise image (pass a real CT image path for a meaningful result)")
    processed = clahe_rgb(img)
    x = to_model_input(processed)

    try:
        from torchvision import transforms
        ref = transforms.Compose([transforms.Resize((224, 224)), transforms.ToTensor(),
                                  transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])(processed).numpy()[None]
        diff = float(np.abs(ref - x).max())
        good = diff < 1e-4
        ok &= good
        print(("PASS" if good else "FAIL") + f"  preprocessing matches torchvision (max abs diff {diff:.2e})")
    except ImportError:
        print("SKIP  torchvision not installed - preprocessing equivalence not checked")

    probs, cams = engine.analyze(x)
    good = probs.shape == (5,) and abs(float(probs.sum()) - 1.0) < 1e-4
    ok &= good
    print(("PASS" if good else "FAIL") + "  probabilities: " + ", ".join(f"{c} {p * 100:.2f}%" for c, p in zip(config.CLASSES, probs)))

    shapes = {c: tuple(m.shape) for c, m in cams.items()}
    good = len(cams) == 5 and all(s == (7, 7) for s in shapes.values())
    ok &= good
    print(("PASS" if good else "FAIL") + f"  five Grad-CAM maps with shape {set(shapes.values())}")
    distinct = len({m.round(5).tobytes() for m in cams.values()}) == 5
    ok &= distinct
    print(("PASS" if distinct else "FAIL") + "  the five class maps are different from each other")
    print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
