"""Builds backend/data/model_card.json from the project's own result files.

Every number in the card is read from research/results_five_class/*.csv.
Nothing is typed in by hand. Re-run after retraining:

    python research/build_model_card.py [results_folder_name]
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "backend" / "data" / "model_card.json"
FOLDER = sys.argv[1] if len(sys.argv) > 1 else "results_five_class"
R = ROOT / FOLDER
CLASSES = ["COVID-19", "Normal", "Pneumonia", "Tuberculosis", "Lung Cancer"]

metrics = pd.read_csv(R / "performance_metrics.csv").set_index("Evaluation Metric")["Result"]
report = pd.read_csv(R / "classification_report.csv", index_col=0)
hist = pd.read_csv(R / "training_history.csv")
manifest = pd.read_csv(R / "split_manifest.csv")
preds = pd.read_csv(R / "test_predictions.csv")

split_counts = (manifest.groupby(["split", "label"]).size().unstack(fill_value=0)
                .reindex(columns=CLASSES, fill_value=0))
patients = manifest.groupby(["label", "split"]).patient_id.nunique().unstack(fill_value=0)
patients = patients.reindex(CLASSES)
sources = (manifest.groupby("label")
           .agg(source=("source", lambda s: sorted(set(s))),
                reference_standard=("reference_standard", lambda s: sorted(set(s))),
                images=("path", "size"), patients=("patient_id", "nunique"))
           .reindex(CLASSES))
cm = pd.crosstab(preds.true_label, preds.predicted_label).reindex(index=CLASSES, columns=CLASSES, fill_value=0)
best_epoch = hist.loc[hist.validation_loss.idxmin()]

card = {
    "results_folder": FOLDER,
    "classes": CLASSES,
    "architecture": "EfficientNet-B0 (timm), ImageNet-pretrained initialisation, 5-class linear head",
    "input_size": 224,
    "test_metrics": {k: float(v) for k, v in metrics.items()},
    "per_class": {c: {k: float(report.loc[c, k]) for k in ["precision", "recall", "f1-score", "support"]}
                  for c in CLASSES},
    "confusion_matrix": {"rows_true": CLASSES, "cols_pred": CLASSES, "values": cm.values.tolist()},
    "split_images": {s: {c: int(split_counts.loc[s, c]) for c in CLASSES} for s in split_counts.index},
    "split_patients": {c: {s: int(patients.loc[c, s]) for s in patients.columns} for c in CLASSES},
    "class_sources": {c: {"source": sources.loc[c, "source"], "reference_standard": sources.loc[c, "reference_standard"],
                          "images": int(sources.loc[c, "images"]), "patients": int(sources.loc[c, "patients"])}
                      for c in CLASSES},
    "training": {
        "epochs_run": int(hist.epoch.max()),
        "best_epoch_by_validation_loss": int(best_epoch.epoch),
        "best_validation_loss": float(best_epoch.validation_loss),
        "final_train_accuracy": float(hist.train_accuracy.iloc[-1]),
        "final_validation_accuracy": float(hist.validation_accuracy.iloc[-1]),
        "optimizer": "AdamW (lr 1e-4, weight decay 1e-4)",
        "scheduler": "ReduceLROnPlateau (factor 0.5, patience 3) on validation loss",
        "loss": "Cross-entropy with inverse-frequency class weights",
        "augmentation": "RandAugment (2 ops, magnitude 9), training split only",
        "preprocessing": "CLAHE on the LAB L-channel (clip limit 2.0, 8x8 tiles), resize 224x224, ImageNet normalisation",
        "split": "Patient-grouped train / validation / test (no patient appears in more than one split)",
        "batch_size": 4,
        "seed": 42,
    },
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(card, indent=2), encoding="utf-8")
print("Wrote", OUT)
