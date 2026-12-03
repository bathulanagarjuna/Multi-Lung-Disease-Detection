# Multi-Lung Disease Detection — AI-Powered CT Scan Analysis

A research prototype web application that classifies a **single 2D lung CT image** (PNG / JPG / JPEG) into five classes —
**COVID-19, Normal, Pneumonia, Tuberculosis, Lung Cancer** — with your trained **EfficientNet-B0** model, and explains every class
score with **class-specific Grad-CAM** heatmaps.

> **Not a medical device.** The model has not been clinically validated. Do not use it for diagnosis or treatment decisions.

## Quick start (Windows)

1. Install **Python 3.9 – 3.12** from <https://www.python.org/downloads/> (tick **“Add python.exe to PATH”**). Node.js is *not* needed.
2. Double-click **`start_project.bat`** (or run it from PowerShell / the VS Code terminal).
   * First run: creates `.venv`, installs the packages (PyTorch is large — several minutes), then starts the server.
   * The browser opens at <http://127.0.0.1:5000>. Keep the window open; press **Ctrl+C** to stop.
3. Self-check the trained model (recommended once):
   ```powershell
   .venv\Scripts\python.exe backend\check_model.py path\to\any_ct_image.png
   ```

### Manual commands (PowerShell)

```powershell
cd Multi_Lung_Disease_Detection
python -m venv .venv
.venv\Scripts\Activate.ps1          # if scripts are blocked:  Set-ExecutionPolicy -Scope Process Bypass
pip install -r backend\requirements.txt
python backend\app.py               # then open http://127.0.0.1:5000
```

## Model

* Used: `models/best_model.pth` — a copy of your original `models_five_class/best_model.pth` (byte-identical, original untouched).
* Why: it is a five-class checkpoint and scored better on the project’s test split than the v2 checkpoint (accuracy 81.97 % vs 79.78 %, macro F1 0.837 vs 0.810; the difference is small);
  `models/best_model.pth` in your original repo is a 3-class model. All three share EfficientNet-B0 and the class order
  `COVID-19, Normal, Pneumonia, Tuberculosis, Lung Cancer` (kept unchanged; the checkpoint’s stored class list is verified at start-up).
* To try `models_five_class_v2`, copy that file into `models/` and set `MODEL_PATH=models/<file>.pth` in `.env` (see `.env.example`).
* If the model cannot be loaded the site still opens, a red banner explains why, and **analysis is disabled** — it never fabricates results.

## What the application does

| Page | Function |
|---|---|
| Dashboard | Scan input & recent-scan browser, prediction + probability bars, summary, five Grad-CAM cards, doughnut chart, 3D lung, key insights. Header statistics are computed from the database. |
| New CT Scan Analysis | Drag & drop / browse, format + size validation, preview, remove, upload progress, analyze with loading animation, error messages, optional patient ID. |
| CT Scan Viewer | Zoom, pan, brightness, contrast, full screen; open several PNG/JPG files as a *viewing* series with slice slider. Axial/Coronal/Sagittal stay disabled (need a CT volume). |
| AI Prediction Results | Prediction, confidence, all five probabilities, timestamp, image, chart, insights. |
| Grad-CAM Visualization | Disease selector, original-vs-Grad-CAM, opacity slider, larger view, heatmap/overlay download. |
| Prediction History | SQLite-backed list with search, disease filter, date range, details, delete with confirmation. |
| Medical Reports | PDF report (image, prediction, 5 probabilities, Grad-CAM, model info, disclaimer). |
| About Project / Settings | Project facts read from your own result files; theme, display defaults, heatmap opacity & scaling, report preferences, clear history. |

### Grad-CAM details
One forward pass gives the softmax probabilities; then, for **each** of the five classes, the gradient of that class’s logit with respect to
the `conv_head` feature maps is back-propagated (same target layer as your original app). The raw 7×7 maps are stored and rendered on demand
(JET colormap, bilinear upsample). Two display scalings (Settings): *per class* (each map stretched to its own maximum — the original
behaviour; every class shows a hot spot) and *shared* (one scale for all five maps, so weakly-activated classes look weak).
Overlays are drawn on the **original uploaded image**; the model itself sees the CLAHE-processed image, as in training.

## Project structure

```
backend/        Flask app (app.py), routes/api.py, services/{engine,preprocessing,gradcam,analysis,db,report}.py,
                check_model.py, check_env.py, requirements.txt, data/ (SQLite DB + stored images, created at run time), tests/
frontend/       index.html + assets/{css,js}  (plain HTML/CSS/JavaScript served by Flask; no build step)
models/         best_model.pth
research/       your original training scripts, result CSVs/figures, dataset notes, helper scripts, original UI (legacy_ui/)
start_project.bat   .env.example   README.md   .gitignore
```

## REST API

`GET /api/health` · `GET /api/stats` · `GET /api/model-info` · `POST /api/analyze` (multipart `ct_image`, optional `patient_id`) ·
`POST /api/gradcam` · `GET /api/predictions/<id>/gradcam/<slug>?kind=overlay|heatmap&opacity=0.45&scaling=per_class|shared` ·
`GET|PATCH|DELETE /api/predictions[/<id>]` · `DELETE /api/predictions?confirm=yes` · `GET /api/predictions/<id>/report.pdf` ·
`GET|PUT /api/settings` · `POST /api/settings/reset`

## Tests

```powershell
python backend\tests\test_backend.py                  # 16 backend tests (stub engine, see below)
python backend\check_model.py [image]                 # REAL model check - run this on your machine
```
`backend/tests/stub_engine.py` is a **test-only stand-in** for the neural network so the rest of the stack can be tested without PyTorch.
It is never used by `app.py`; if it is ever active the UI shows a red “TEST STUB ENGINE” banner and PDFs carry a warning.
`backend/tests/ui_test.py` is a Playwright browser test (`pip install playwright && playwright install chromium`; start
`python backend\tests\run_test_server.py 5055` first).

## Known limitations

* 2D single-image classifier. **DICOM / NIfTI are not supported**, and there is no real 3D volume analysis or Axial/Coronal/Sagittal reconstruction.
* The 3D lung is a generic **illustration**, not the patient’s anatomy. It needs Three.js (CDN on first use, or `frontend/assets/vendor/three.min.js`, see the README there).
* Tuberculosis and Lung Cancer each come from one dataset/conversion pipeline different from the other classes, so their near-perfect test scores may reflect source differences; test set is small (see About page). No external validation.
* Grad-CAM shows model attention, not confirmed lesions.
* Uploaded images larger than 2048 px on the long side are down-scaled for storage and display.
* Single-user local application: no authentication by design; do not expose it to a network with real patient data.
