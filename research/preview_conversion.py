
import pandas as pd
import numpy as np
import pydicom
from pathlib import Path
from PIL import Image

# Read verified patient metadata
metadata = pd.read_csv("data/metadata.csv")

output_dir = Path("data/preview_conversion")
output_dir.mkdir(parents=True, exist_ok=True)

# Select one patient from each class
selected = (
    metadata.groupby("label", sort=True)
    .first()
    .reset_index()
)

print("Selected patients:")
print(selected[["label", "patient_id"]].to_string(index=False))

def convert_to_lung_window(ds):
    pixels = ds.pixel_array.astype(np.float32)

    slope = float(getattr(ds, "RescaleSlope", 1))
    intercept = float(getattr(ds, "RescaleIntercept", 0))

    # Convert pixel values to Hounsfield Units
    hu = pixels * slope + intercept

    # Fixed lung window
    lower = -1200
    upper = 0

    windowed = np.clip(hu, lower, upper)
    image = ((windowed - lower) / (upper - lower) * 255)

    return image.astype(np.uint8)


for _, patient in selected.iterrows():

    patient_id = patient["patient_id"]
    label = patient["label"]
    folder = Path(patient["patient_folder"])

    dicom_files = list(folder.rglob("*.dcm"))

    slices = []

    for file in dicom_files:
        ds = pydicom.dcmread(file, stop_before_pixels=True)

        position = getattr(ds, "ImagePositionPatient", None)

        if position is not None:
            z_position = float(position[2])
        else:
            z_position = float(
                getattr(ds, "InstanceNumber", 0)
            )

        slices.append((z_position, file))

    # Sort slices by physical position
    slices.sort(key=lambda item: item[0])

    total = len(slices)

    # Candidate slices from central 60% of the scan
    start = int(total * 0.20)
    end = int(total * 0.80)

    candidate_indices = np.linspace(
        start,
        end - 1,
        12,
        dtype=int
    )

    patient_output = output_dir / patient_id
    patient_output.mkdir(parents=True, exist_ok=True)

    for number, index in enumerate(candidate_indices, start=1):

        file = slices[index][1]
        ds = pydicom.dcmread(file)

        image = convert_to_lung_window(ds)

        output_file = patient_output / f"slice_{number:02d}.png"

        Image.fromarray(image).save(output_file)

        print("Saved:", output_file)

print("\nPreview conversion completed.")
print("Output folder:", output_dir)
