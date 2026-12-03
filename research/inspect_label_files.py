
import numpy as np
from pathlib import Path
from collections import Counter

base = Path("data/raw/COVID-CT-MD/extracted")

for name in ["Slice-level-labels.npy", "Lobe-level-labels.npy"]:
    data = np.load(base / name, allow_pickle=True)

    print("\nFILE:", name)
    print("Shape:", data.shape)
    print("Unique values and counts:")

    values, counts = np.unique(data, return_counts=True)

    for value, count in zip(values, counts):
        print(value, ":", count)

    print("Non-zero values:", np.count_nonzero(data))

    if data.ndim == 2:
        print("Non-zero counts per row:")
        print(np.count_nonzero(data, axis=1))
    elif data.ndim == 3:
        print("Non-zero counts per lobe:")
        print(np.count_nonzero(data, axis=(0, 1)))

print("\nInspection completed.")
