
import pandas as pd
from pathlib import Path

df = pd.read_csv("data/metadata.csv")

total_slices = 0
counts = []

for _, row in df.iterrows():
    folder = Path(row["patient_folder"])
    dicom_files = list(folder.rglob("*.dcm"))

    count = len(dicom_files)
    total_slices += count

    counts.append({
        "patient_id": row["patient_id"],
        "label": row["label"],
        "slices": count
    })

result = pd.DataFrame(counts)

print("TOTAL PATIENTS:", len(result))
print("TOTAL DICOM SLICES:", total_slices)

print("\nSLICE COUNT STATISTICS:")
print(result["slices"].describe())

print("\nCLASS-WISE SLICE COUNTS:")
print(result.groupby("label")["slices"].agg(["count", "sum", "mean"]))

print("\nPATIENTS WITH FEWEST SLICES:")
print(result.nsmallest(5, "slices").to_string(index=False))

print("\nPATIENTS WITH MOST SLICES:")
print(result.nlargest(5, "slices").to_string(index=False))
