"""Central configuration. Values can be overridden in a .env file (see .env.example)."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent


def _load_env_file(path: Path) -> None:
    """Tiny .env reader (KEY=VALUE per line). Real environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(PROJECT_DIR / ".env")


def _path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    if not value:
        return default
    p = Path(value)
    return p if p.is_absolute() else (PROJECT_DIR / p).resolve()


# The class order MUST match the order used when the checkpoint was trained.
CLASSES = ["COVID-19", "Normal", "Pneumonia", "Tuberculosis", "Lung Cancer"]
CLASS_SLUGS = {
    "COVID-19": "covid-19",
    "Normal": "normal",
    "Pneumonia": "pneumonia",
    "Tuberculosis": "tuberculosis",
    "Lung Cancer": "lung-cancer",
}
SLUG_TO_CLASS = {v: k for k, v in CLASS_SLUGS.items()}

MODEL_PATH = _path("MODEL_PATH", PROJECT_DIR / "models" / "best_model.pth")
DATA_DIR = _path("DATA_DIR", BACKEND_DIR / "data")
DB_PATH = DATA_DIR / "predictions.db"
RECORDS_DIR = DATA_DIR / "records"
MODEL_CARD_PATH = BACKEND_DIR / "data" / "model_card.json"
FRONTEND_DIR = PROJECT_DIR / "frontend"

INPUT_SIZE = 224
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
MAX_STORED_SIDE = 2048          # larger images are down-scaled for storage / display
MIN_IMAGE_SIDE = 32

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5000"))

ABNORMAL_CLASSES = [c for c in CLASSES if c != "Normal"]

DEFAULT_SETTINGS = {
    "theme": "midnight",             # midnight | carbon | light
    "heatmap_opacity": 45,           # percent, 0-100
    "heatmap_scaling": "per_class",  # per_class | shared
    "default_brightness": 100,       # percent
    "default_contrast": 100,         # percent
    "report_institution": "",
    "report_include_all_heatmaps": True,
    "report_include_patient_id": True,
}

for _d in (DATA_DIR, RECORDS_DIR):
    _d.mkdir(parents=True, exist_ok=True)
