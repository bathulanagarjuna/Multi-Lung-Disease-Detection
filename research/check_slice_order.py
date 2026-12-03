import numpy as np
import pydicom
from pathlib import Path

base = Path("data/raw/COVID-CT-MD/extracted")

patient_folder = base / "COVID-19 Cases" / "P001"

files = list(patient_folder.rglob("*.dcm"))

slices = []

for file in files:
    ds = pydicom.dcmread(file, stop_before_pixels=True)

    slices.append({
        "file": file.name,
        "instance": getattr(ds, "InstanceNumber", None),
        "location": getattr(ds, "SliceLocation", None),
        "position": getattr(ds, "ImagePositionPatient", None)
    })

slices.sort(key=lambda x: x["instance"] or 0)

print("Total DICOM slices:", len(slices))
print("\nFIRST 10 SLICES")

for item in slices[:10]:
    print(item)

print("\nLAST 10 SLICES")

for item in slices[-10:]:
    print(item)