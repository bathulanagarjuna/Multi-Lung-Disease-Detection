import pandas as pd

df = pd.read_csv("data/metadata.csv")

print("Shape:", df.shape)

print("\nColumns:")
print(df.columns.tolist())

print("\nFirst 5 rows:")
print(df.head().to_string(index=False))

print("\nDuplicate patient IDs:")
print(df["patient_id"].duplicated().sum())

print("\nClass counts:")
print(df["label"].value_counts())

print("\nAll patient folders exist:")
from pathlib import Path

print(
    df["patient_folder"].apply(
        lambda x: Path(x).exists()
    ).all()
)