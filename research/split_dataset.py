
import pandas as pd
from sklearn.model_selection import train_test_split
from pathlib import Path

df = pd.read_csv("data/processed/metadata.csv")

# One row per patient
patients = df[["patient_id", "label"]].drop_duplicates()

# 70% training, 30% temporary
train_patients, temp_patients = train_test_split(
    patients,
    test_size=0.30,
    random_state=42,
    stratify=patients["label"]
)

# Divide remaining patients equally
val_patients, test_patients = train_test_split(
    temp_patients,
    test_size=0.50,
    random_state=42,
    stratify=temp_patients["label"]
)

train_ids = set(train_patients["patient_id"])
val_ids = set(val_patients["patient_id"])
test_ids = set(test_patients["patient_id"])

df["split"] = df["patient_id"].map(
    lambda x: "train" if x in train_ids
    else "validation" if x in val_ids
    else "test"
)

# Verify no patient overlap
assert train_ids.isdisjoint(val_ids)
assert train_ids.isdisjoint(test_ids)
assert val_ids.isdisjoint(test_ids)

output = Path("data/processed")
df.to_csv(output / "metadata_split.csv", index=False)

print("PATIENT COUNTS")
print("Train:", len(train_ids))
print("Validation:", len(val_ids))
print("Test:", len(test_ids))

print("\nIMAGE COUNTS")
print(df["split"].value_counts())

print("\nCLASS DISTRIBUTION")
print(pd.crosstab(df["split"], df["label"]))

print("\nPatient leakage: NONE")
print("Saved: data/processed/metadata_split.csv")
