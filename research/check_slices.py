import pydicom
from pathlib import Path
from PIL import Image
import numpy as np

root = Path("data/raw/COVID-CT-MD/extracted/COVID-19 Cases")
patient = next(p for p in root.iterdir() if p.is_dir())

files = list(patient.rglob("*.dcm"))
slices = []

for f in files:
    d = pydicom.dcmread(f)
    instance = int(d.get("InstanceNumber", 0))
    slices.append((instance, f, d))

slices.sort(key=lambda x: x[0])

print("Patient:", patient.name)
print("Total slices:", len(slices))

out = Path("data/test_conversion")
out.mkdir(exist_ok=True)

for name, index in [
    ("early", 0),
    ("middle", len(slices)//2),
    ("late", len(slices)-1)
]:
    instance, f, d = slices[index]
    a = d.pixel_array.astype(np.float32)
    a -= a.min()
    a = (a / (a.max() + 1e-8) * 255).astype(np.uint8)
    Image.fromarray(a).save(out / f"{name}.png")
    print(name, "| Instance:", instance, "| File:", f.name)

