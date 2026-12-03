# Explainable 4-class lung image classification — research starter

This package implements an auditable training/evaluation pipeline using:
- CLAHE preprocessing
- RandAugment (N=2, M=9) on training images only
- EfficientNet-B0 (`timm`)
- weighted cross-entropy
- AdamW + ReduceLROnPlateau
- Grad-CAM
- patient-grouped train/validation/test splits
- metrics, confusion matrix, loss curves and report figures

## Critical dataset limitation

There is **no honest one-click download** for four uniformly labelled, 100%-confirmed classes.
The strongest commonly cited public sources do not form a ready-made homogeneous four-class dataset:
- IQ-OTH/NCCD contains CT slices for normal, benign and malignant categories (not TB or pneumonia).
- LIDC-IDRI contains CT scans and radiologist nodule annotations; a nodule annotation is not the same thing as a confirmed lung-cancer label.
- Shenzhen/Montgomery TB collections are chest X-rays, not CT.
- RSNA Pneumonia is chest X-ray and has radiologist annotations, not the same modality as CT.

Do not merge CT and X-ray into a single image classifier and interpret its score as disease recognition. The model may learn modality/source differences. Do not relabel nodules as cancer, or unlabelled images as normal.

This project therefore **does not silently download, relabel, or claim clinical confirmation**. Obtain datasets under their licenses, curate a documented manifest, then run the audit and training. For a valid four-class model, all four classes must use the same modality and compatible reference standards, with patient-level identifiers. If this cannot be achieved, revise the study design or run separate modality-specific models.

## Dataset layout

Place images under `data/images/` (any subfolders are fine), then create `data/metadata.csv` with columns:

`path,label,patient_id,modality,source,reference_standard`

Example (illustrative paths only; not sample diagnoses):
```
path,label,patient_id,modality,source,reference_standard
images/case001/a.png,Normal,case001,CT,Dataset-A,source-reported
images/case002/b.png,Tuberculosis,case002,CT,Dataset-B,source-reported
```

Allowed labels must be exactly:
- `Lung Cancer`
- `Tuberculosis`
- `Normal`
- `Pneumonia`

`patient_id` is mandatory. Multiple slices/images from one patient must remain in one split. `modality` must be the same across all four classes for this single-model experiment. `reference_standard` should describe the actual source label (e.g. histopathology, radiologist consensus, radiology report); do not claim more than the source establishes.

## Install (Windows PowerShell)

Use Python 3.10 or 3.11 in a virtual environment:
```
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

For CUDA, install the PyTorch build matching your NVIDIA driver from https://pytorch.org/get-started/locally/ before installing the remaining requirements.

## Run

1. Audit the manifest:
```
python src/train.py --audit-only
```
2. Train:
```
python src/train.py --epochs 30 --batch-size 16 --image-size 224
```

If memory is limited, use `--batch-size 8` or `4`. For CPU-only machines use `--batch-size 4`; training may be slow.

Outputs:
- `results/fig1_dataset_preparation.png` through `fig10_classification_report.png`
- `results/performance_metrics.csv`
- `results/classification_report.csv`
- `results/training_history.csv`
- `results/test_predictions.csv`
- `models/best_model.pth`

The test set is used only once for final evaluation. Do not tune model choices against test results. The reported metrics are measurements on this dataset, not proof of clinical readiness or performance on other hospitals.
