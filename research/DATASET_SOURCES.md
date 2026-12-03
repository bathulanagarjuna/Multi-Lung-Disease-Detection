# Dataset sources and what their labels mean

These are starting points for data acquisition, not a guarantee that they form a valid four-class cohort.

1. **IQ-OTH/NCCD lung cancer CT dataset** — Mendeley Data:
   https://data.mendeley.com/datasets/bhmdr45bh2/3
   The dataset description reports 1,190 CT slices from 110 cases: normal, benign and malignant. Preserve patient-level grouping. Use the malignant category only according to the dataset's documented diagnosis metadata. Benign is not a fifth target class and must not be relabelled as cancer.

2. **LIDC-IDRI** — The Cancer Imaging Archive:
   https://www.cancerimagingarchive.net/collection/lidc-idri/
   CT scans plus annotations from four thoracic radiologists. A nodule annotation does not by itself establish lung cancer. Access is through TCIA/NBIA tools and the collection is large (roughly 125 GB).

3. **Shenzhen and Montgomery County TB chest X-ray datasets** — U.S. National Library of Medicine:
   https://lhncbc.nlm.nih.gov/LHC-publications/pubs/TuberculosisChestXrayImageDataSets.html
   These are X-ray datasets, not CT datasets. Do not mix them into a CT-only model.

4. **RSNA Pneumonia Detection Challenge**:
   https://www.kaggle.com/c/rsna-pneumonia-detection-challenge
   Chest X-ray with radiologist annotations. Kaggle account/API access and acceptance of dataset terms may be required. This is not CT.

## Important

Before training, document the label source and reference standard for each patient. For cancer, histopathology is a stronger reference standard than a radiologist's suspicion or a nodule annotation. For TB and pneumonia, distinguish microbiological confirmation from radiological suspicion. "Normal" must mean a documented negative/normal reference, not simply absence of a positive label.
