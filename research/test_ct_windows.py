import pydicom
import numpy as np
from pathlib import Path
from PIL import Image

f = Path("data/raw/COVID-CT-MD/extracted/COVID-19 Cases/P001/IM0075.dcm")
d = pydicom.dcmread(f)

hu = d.pixel_array.astype(np.float32)
hu = hu * float(d.RescaleSlope) + float(d.RescaleIntercept)

def apply_window(image, center, width):
    low = center - width / 2
    high = center + width / 2
    image = np.clip(image, low, high)
    image = (image - low) / (high - low) * 255
    return Image.fromarray(image.astype(np.uint8))

out = Path("data/test_conversion")
out.mkdir(exist_ok=True)

apply_window(hu, -600, 1200).save(out / "lung_window.png")
apply_window(hu, 50, 350).save(out / "mediastinal_window.png")

print("Saved lung_window.png")
print("Saved mediastinal_window.png")
print("HU range:", hu.min(), "to", hu.max())
