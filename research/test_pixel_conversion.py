
import pydicom
import numpy as np
from pathlib import Path
from PIL import Image

base = Path("data/raw/COVID-CT-MD/extracted")

categories = [
    "COVID-19 Cases",
    "Cap Cases",
    "Normal Cases"
]

def apply_lung_window(hu, center=-600, width=1200):
    low = center - width / 2
    high = center + width / 2

    image = np.clip(hu, low, high)
    image = (image - low) / width * 255

    return image.astype(np.uint8)


output = Path("data/test_conversion/middle_slices")
output.mkdir(parents=True, exist_ok=True)

for category in categories:
    root = base / category
    patient = next(p for p in root.iterdir() if p.is_dir())

    files = list(patient.rglob("*.dcm"))

    slices = []

    for file in files:
        d = pydicom.dcmread(file, stop_before_pixels=True)
        instance = int(d.get("InstanceNumber", 0))
        slices.append((instance, file))

    slices.sort(key=lambda x: x[0])

    instance, selected_file = slices[len(slices) // 2]

    d = pydicom.dcmread(selected_file)

    pixels = d.pixel_array.astype(np.float32)

    slope = float(d.get("RescaleSlope", 1))
    intercept = float(d.get("RescaleIntercept", 0))

    hu = pixels * slope + intercept

    result = apply_lung_window(hu)

    image_path = output / f"{category.replace(' ', '_')}.png"
    Image.fromarray(result).save(image_path)

    print("\nCategory:", category)
    print("Patient:", patient.name)
    print("Total slices:", len(slices))
    print("Selected instance:", instance)
    print("Photometric interpretation:", d.get("PhotometricInterpretation"))
    print("Saved:", image_path)

print("\nMiddle-slice test completed.")
