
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
    errors = []

    patients = [p for p in root.iterdir() if p.is_dir()]

    for patient in patients:
        files = list(patient.rglob("*.dcm"))

        if not files:
            errors.append(patient.name)
            continue

        try:
            d = pydicom.dcmread(
                files[0],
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

        except Exception as e:
            errors.append(patient.name)

    print("\nCATEGORY:", category)
    print("Total patients:", len(patients))
    print("Patients checked:", sum(settings.values()))
    print("Different CT settings:", len(settings))

    for setting, count in settings.items():
        print("Patients:", count, "| Settings:", setting)

    print("Errors:", errors)
