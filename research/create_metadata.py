
import pandas as pd
from pathlib import Path

# Dataset location
base = Path("data/raw/COVID-CT-MD/extracted")

# Read original files
clinical = pd.read_csv(
    base / "Clinical-data.csv",
    header=1
)

radiologists = pd.read_csv(
    base / "Radiogists-seperated-labels.csv"
)

# Select patients with unanimous radiologist agreement
label_columns = [
    "Radiologist #1",
    "Radiologist #2",
    "Radiologist #3"
]

radiologists["Agreement"] = (
    radiologists[label_columns].nunique(axis=1) == 1
)

agreed = radiologists[radiologists["Agreement"]].copy()

# Keep the three verified diagnosis categories
agreed = agreed[
    agreed["Radiologist #1"].isin(
        ["COVID", "CAP", "Normal"]
    )
]

# Match patient information
metadata = agreed[["ID", "Radiologist #1"]].copy()

metadata = metadata.rename(
    columns={
        "ID": "patient_id",
        "Radiologist #1": "label"
    }
)

# Convert diagnosis names
metadata["label"] = metadata["label"].replace({
    "COVID": "COVID-19",
    "CAP": "Pneumonia",
    "Normal": "Normal"
})

# Add source and modality
metadata["source"] = "COVID-CT-MD"
metadata["modality"] = "CT"
metadata["reference_standard"] = "Unanimous agreement of 3 radiologists"

# Find patient DICOM folders
def find_patient_folder(patient_id):
    for category in [
        "COVID-19 Cases",
        "Cap Cases",
        "Normal Cases"
    ]:
        folder = base / category / patient_id

        if folder.exists():
            return folder

    return None

metadata["patient_folder"] = metadata["patient_id"].apply(
    find_patient_folder
)

# Check missing folders
missing = metadata["patient_folder"].isna().sum()

if missing > 0:
    print("WARNING: Missing patient folders:", missing)

metadata = metadata.dropna(subset=["patient_folder"])

# Save metadata
output = Path("data/metadata.csv")
output.parent.mkdir(parents=True, exist_ok=True)

metadata.to_csv(output, index=False)

# Display results
print("\nMETADATA CREATED SUCCESSFULLY")
print("Total patients:", len(metadata))

print("\nCLASS COUNTS:")
print(metadata["label"].value_counts())

print("\nMISSING FOLDERS:", missing)
print("\nSaved to:", output)
