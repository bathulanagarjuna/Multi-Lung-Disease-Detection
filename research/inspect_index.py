import pandas as pd
from pathlib import Path

base = Path("data/raw/COVID-CT-MD/extracted")

df = pd.read_csv(
    base / "Radiogists-seperated-labels.csv"
)

columns = [
    "Radiologist #1",
    "Radiologist #2",
    "Radiologist #3"
]

df["Agreement"] = (
    df[columns].nunique(axis=1) == 1
)

print("TOTAL PATIENTS:", len(df))

print("\nAGREEMENT COUNTS:")
print(df["Agreement"].value_counts())

print("\nDISAGREEMENT PATIENTS:")
print(
    df.loc[
        ~df["Agreement"],
        ["ID"] + columns
    ].to_string(index=False)
)

print("\nRADIOLOGIST 1 COUNTS:")
print(df["Radiologist #1"].value_counts())

print("\nInspection completed.")