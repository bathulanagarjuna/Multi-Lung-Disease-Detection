
from pathlib import Path

import numpy as np
import pandas as pd
import pydicom
from PIL import Image
from tqdm import tqdm

# Project paths
PROJECT_DIR = Path.cwd()
INPUT_CSV = PROJECT_DIR / "data" / "metadata.csv"
OUTPUT_DIR = PROJECT_DIR / "data" / "processed" / "images"
OUTPUT_CSV = PROJECT_DIR / "data" / "processed" / "metadata.csv"

# Conversion settings
SLICES_PER_PATIENT = 12
WINDOW_CENTER = -600
WINDOW_WIDTH = 1200

def get_slice_position(ds):
    """Get physical slice position, with InstanceNumber fallback."""
    try:
        return float(ds.ImagePositionPatient[2])
    except (AttributeError, IndexError, TypeError, ValueError):
        return float(getattr(ds, "InstanceNumber", 0))


def convert_to_lung_window(ds):
    """Convert DICOM pixels to an 8-bit lung-window PNG."""
    pixels = ds.pixel_array.astype(np.float32)

    slope = float(getattr(ds, "RescaleSlope", 1))
    intercept = float(getattr(ds, "RescaleIntercept", 0))
    hu = pixels * slope + intercept

    low = WINDOW_CENTER - WINDOW_WIDTH / 2
    high = WINDOW_CENTER + WINDOW_WIDTH / 2

    image = np.clip(hu, low, high)
    image = ((image - low) / (high - low) * 255).astype(np.uint8)

    return image


def main():
    df = pd.read_csv(INPUT_CSV)

    required = {
        "patient_id", "label", "patient_folder",
        "source", "modality", "reference_standard"
    }
    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"Missing metadata columns: {missing}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    records = []

    for _, patient in tqdm(df.iterrows(), total=len(df),
                           desc="Converting patients"):

        patient_id = str(patient["patient_id"])
        patient_folder = Path(patient["patient_folder"])

        dicom_files = list(patient_folder.rglob("*.dcm"))

        if not dicom_files:
            raise FileNotFoundError(
                f"No DICOM files found for {patient_id}: {patient_folder}"
            )

        # Read headers and sort slices by physical position
        slices = []

        for file in dicom_files:
            ds = pydicom.dcmread(file, stop_before_pixels=True)
            slices.append((get_slice_position(ds), file))

        slices.sort(key=lambda item: item[0])

        # Select 12 evenly spaced slices from the central 20%-80%
        total = len(slices)
        start = int(round((total - 1) * 0.20))
        end = int(round((total - 1) * 0.80))

        indices = np.linspace(
            start, end, SLICES_PER_PATIENT
        ).round().astype(int)

        patient_output = OUTPUT_DIR / patient_id
        patient_output.mkdir(parents=True, exist_ok=True)

        for number, index in enumerate(indices, start=1):
            z_position, dicom_path = slices[index]

            ds = pydicom.dcmread(dicom_path)
            image = convert_to_lung_window(ds)

            image_path = patient_output / f"slice_{number:02d}.png"
            Image.fromarray(image).save(image_path)

            try:
                pixel_spacing = "\\".join(
                    str(x) for x in ds.PixelSpacing
                )
            except (AttributeError, TypeError):
                pixel_spacing = ""

            records.append({
                #"path": str(image_path.relative_to(PROJECT_DIR)),
                "path": str(image_path),
                "patient_id": patient_id,
                "label": patient["label"],
                "modality": patient["modality"],
                "source": patient["source"],
                "reference_standard": patient["reference_standard"],
                #"dicom_path": str(dicom_path.relative_to(PROJECT_DIR)),
                "dicom_path": str(dicom_path),
                "slice_position_z": z_position,
                "instance_number": getattr(ds, "InstanceNumber", ""),
                "pixel_spacing": pixel_spacing
            })

    result = pd.DataFrame(records)
    result.to_csv(OUTPUT_CSV, index=False)

    print("\nCONVERSION COMPLETED")
    print("Patients:", df["patient_id"].nunique())
    print("Images:", len(result))
    print("\nImages per class:")
    print(result.groupby("label")["path"].count())
    print("\nSaved metadata:", OUTPUT_CSV)


if __name__ == "__main__":
    main()
