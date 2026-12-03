"""Checks that every required Python package can be imported. Exit code 0 = OK, 1 = something is missing."""
import importlib
import sys

REQUIRED = [("flask", "Flask"), ("numpy", "numpy"), ("cv2", "opencv-python"), ("PIL", "Pillow"),
            ("reportlab", "reportlab"), ("torch", "torch"), ("timm", "timm")]
missing = []
for module, package in REQUIRED:
    try:
        importlib.import_module(module)
    except Exception as exc:  # ImportError or a broken binary install
        missing.append(f"{package} ({exc.__class__.__name__}: {exc})")
if missing:
    print("Missing / broken packages:")
    for m in missing:
        print("  -", m)
    sys.exit(1)
print("All required packages are installed.")
