
import pydicom
from pathlib import Path
from collections import Counter

base = Path("data/raw/COVID-CT-MD/extracted")

categories = [
    "COVID-19 Cases",
    "Cap Cases",
    "Normal Cases"
]

for category in categories:
    root = base / category
    settings = Counter()
    total_slices = 0
    errors = []

    files = list(root.rglob("*.dcm"))

    print(f"\nChecking {category}...")

    for file in files:
        try:
            d = pydicom.dcmread(
                file,
                stop_before_pixels=True
            )

            key = (
                str(d.get("Modality")),
                str(d.get("RescaleSlope")),
                str(d.get("RescaleIntercept")),
                str(d.get("WindowCenter")),
                str(d.get("WindowWidth"))
            )

            settings[key] += 1
            total_slices += 1

        except Exception as e:
            errors.append(str(file))

    print("Total slices:", total_slices)
    print("Different settings:", len(settings))

    for setting, count in settings.items():
        print("Slices:", count, "| Settings:", setting)

    print("Errors:", len(errors))

    if errors:
        print("First 5 errors:", errors[:5])

print("\nValidation completed.")
