
import pandas as pd
import pydicom
from pathlib import Path
from collections import Counter

df = pd.read_csv("data/metadata.csv")

dimensions = Counter()
pixel_spacing = Counter()
errors = 0

for _, row in df.iterrows():
    folder = Path(row["patient_folder"])
    files = list(folder.rglob("*.dcm"))

    if not files:
        continue

    try:
        ds = pydicom.dcmread(files[len(files) // 2])

        dimensions[(ds.Rows, ds.Columns)] += 1

        spacing = tuple(
            round(float(x), 3)
            for x in ds.PixelSpacing
        )
        pixel_spacing[spacing] += 1

    except Exception as e:
        errors += 1
        print("Error:", row["patient_id"], e)

print("IMAGE DIMENSIONS:")
print(dimensions)

print("\nPIXEL SPACING:")
print(pixel_spacing)

print("\nERRORS:", errors)
