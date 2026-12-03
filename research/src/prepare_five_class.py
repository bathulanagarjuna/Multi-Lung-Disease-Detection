from pathlib import Path
import shutil
import numpy as np
import pandas as pd
import cv2
import nibabel as nib
import pydicom

ROOT = Path(".").resolve()
OUT = ROOT / "data" / "processed" / "five_class_images"
META = ROOT / "data" / "processed" / "metadata_split_five_class.csv"
SOURCE_META = Path(r"C:\Users\harsh\Downloads\metadata\metadata.csv")
N_SLICES = 60
SEED = 42

if OUT.exists() or META.exists():
    raise SystemExit(
        "Output already exists. Rename or inspect five_class_images "
        "and metadata_split_five_class.csv before rerunning."
    )

OUT.mkdir(parents=True)

def assign_splits(patient_ids):
    ids = sorted(patient_ids)
    rng = np.random.default_rng(SEED)
    rng.shuffle(ids)
    n = len(ids)
    n_train = int(n * 0.70)
    n_val = max(1, int(n * 0.15))
    result = {}
    for p in ids[:n_train]:
        result[p] = "train"
    for p in ids[n_train:n_train+n_val]:
        result[p] = "validation"
    for p in ids[n_train+n_val:]:
        result[p] = "test"
    return result

def sample_indices(length):
    if length < N_SLICES:
        return np.arange(length)
    return np.unique(
        np.linspace(length * 0.10, length * 0.90, N_SLICES)
        .astype(int)
    )

rows = []

# 1. Reuse existing three-class metadata and images.
old = pd.read_csv(ROOT / "data/processed/metadata_split.csv")
for _, r in old.iterrows():
    rows.append({
        "path": str(Path(r["path"]).resolve()),
        "patient_id": r["patient_id"],
        "label": r["label"],
        "modality": "CT",
        "source": r["source"],
        "reference_standard": r["reference_standard"],
        "dicom_path": r.get("dicom_path", ""),
        "slice_position_z": r.get("slice_position_z", np.nan),
        "instance_number": r.get("instance_number", np.nan),
        "pixel_spacing": r.get("pixel_spacing", ""),
        "split": r["split"]
    })

print("Existing images reused:", len(old))

# 2. Process TB NIfTI scans.
tb_files = sorted(Path("data/raw/TB").rglob("TB_*.nii"))
if len(tb_files) != 10:
    raise RuntimeError(f"Expected 10 TB scans, found {len(tb_files)}")

tb_patients = [p.stem for p in tb_files]
tb_splits = assign_splits(tb_patients)

for file in tb_files:
    patient = file.stem
    volume = nib.as_closest_canonical(nib.load(str(file))).get_fdata()
    if volume.ndim != 3:
        raise RuntimeError(f"Unexpected TB volume shape: {file}")

    patient_dir = OUT / "Tuberculosis" / patient
    patient_dir.mkdir(parents=True)

    for j, idx in enumerate(sample_indices(volume.shape[2]), 1):
        image = volume[:, :, idx]
        lo, hi = np.percentile(image, [1, 99])
        if hi <= lo:
            continue
        image = np.clip((image - lo) / (hi - lo), 0, 1)
        image = (image * 255).astype(np.uint8)
        image = cv2.resize(image, (512, 512))

        target = patient_dir / f"slice_{j:02d}.png"
        if not cv2.imwrite(str(target), image):
            raise RuntimeError(f"Could not save {target}")

        rows.append({
            "path": str(target.resolve()),
            "patient_id": patient,
            "label": "Tuberculosis",
            "modality": "CT",
            "source": "Mycobacterial CT Imaging Dataset",
            "reference_standard": "Dataset-provided TB scan label",
            "dicom_path": "",
            "slice_position_z": int(idx),
            "instance_number": j,
            "pixel_spacing": "",
            "split": tb_splits[patient]
        })

    print("TB processed:", patient)

# 3. Process lung cancer DICOM series.
lc_meta = pd.read_csv(SOURCE_META)
lc_meta = lc_meta[
    (lc_meta["Modality"] == "CT") &
    (lc_meta["completion_status"] == "success")
]
lc_patients = sorted(lc_meta["PatientID"].unique())
lc_splits = assign_splits(lc_patients)

if len(lc_patients) != 61:
    raise RuntimeError(f"Expected 61 cancer patients, found {len(lc_patients)}")

for patient in lc_patients:
    folder = Path("data/raw/LungCT-Diagnosis") / patient
    files = list(folder.rglob("*.dcm"))
    if not files:
        raise RuntimeError(f"No DICOM files for {patient}")

    slices = []
    for f in files:
        ds = pydicom.dcmread(str(f))
        if getattr(ds, "Modality", "") != "CT":
            continue
        if not hasattr(ds, "PixelData"):
            continue
        z = float(ds.ImagePositionPatient[2]) if hasattr(ds, "ImagePositionPatient") else float(getattr(ds, "InstanceNumber", 0))
        slices.append((z, int(getattr(ds, "InstanceNumber", 0)), f))

    slices.sort(key=lambda x: (x[0], x[1]))
    if len(slices) < N_SLICES:
        raise RuntimeError(f"Too few CT slices for {patient}: {len(slices)}")

    patient_dir = OUT / "LungCancer" / patient
    patient_dir.mkdir(parents=True)

    for j, pos in enumerate(sample_indices(len(slices)), 1):
        z, instance, f = slices[pos]
        ds = pydicom.dcmread(str(f))
        image = ds.pixel_array.astype(np.float32)
        image = image * float(getattr(ds, "RescaleSlope", 1))
        image += float(getattr(ds, "RescaleIntercept", 0))

        # Consistent lung window: center -600, width 1200.
        image = np.clip(image, -1200, 0)
        image = ((image + 1200) / 1200 * 255).astype(np.uint8)
        image = cv2.resize(image, (512, 512))

        target = patient_dir / f"slice_{j:02d}.png"
        if not cv2.imwrite(str(target), image):
            raise RuntimeError(f"Could not save {target}")

        rows.append({
            "path": str(target.resolve()),
            "patient_id": "LC_" + patient,
            "label": "Lung Cancer",
            "modality": "CT",
            "source": "TCIA LungCT-Diagnosis",
            "reference_standard": "TCIA collection diagnosis",
            "dicom_path": str(f.resolve()),
            "slice_position_z": z,
            "instance_number": instance,
            "pixel_spacing": str(getattr(ds, "PixelSpacing", "")),
            "split": lc_splits[patient]
        })

    print("Lung cancer processed:", patient)

# 4. Save and validate the new manifest.
result = pd.DataFrame(rows)
result.to_csv(META, index=False)

print("\nCLASS COUNTS")
print(result.groupby("label").agg(
    images=("path", "count"),
    patients=("patient_id", "nunique")
))

print("\nSPLIT COUNTS")
print(result.groupby(["label", "split"]).size())

print("\nPATIENT LEAKAGE CHECK")
for patient, group in result.groupby("patient_id"):
    if group["split"].nunique() != 1:
        raise RuntimeError(f"Patient leakage detected: {patient}")

print("\nTOTAL IMAGES:", len(result))
print("MANIFEST:", META)
print("IMAGE DIRECTORY:", OUT)
print("\nPREPROCESSING COMPLETE")
