
import pydicom
from pathlib import Path

base = Path("data/raw/COVID-CT-MD/extracted")

categories = [
    "COVID-19 Cases",
    "Cap Cases",
    "Normal Cases"
]

for category in categories:
    folder = base / category
    file = next(folder.rglob("*.dcm"))

    d = pydicom.dcmread(file, stop_before_pixels=True)

    print("\nCategory:", category)
    print("Patient:", file.parent.name)
    print("Modality:", d.get("Modality"))
    print("Rescale Slope:", d.get("RescaleSlope"))
    print("Rescale Intercept:", d.get("RescaleIntercept"))
    print("Window Center:", d.get("WindowCenter"))
    print("Window Width:", d.get("WindowWidth"))
