"""REST API used by the frontend."""
from __future__ import annotations

import re
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, request, send_file

from config import (PROJECT_DIR, ALLOWED_EXTENSIONS, CLASSES, CLASS_SLUGS, DEFAULT_SETTINGS, MAX_UPLOAD_MB, RECORDS_DIR,
                    SLUG_TO_CLASS)
from services import db
from services.analysis import load_model_card, render_gradcam, run_analysis
from services.preprocessing import ImageError
from services.report import build_report

api = Blueprint("api", __name__, url_prefix="/api")
PATIENT_RE = re.compile(r"^[\w\-. /]{0,64}$")


def err(message: str, status: int = 400):
    return jsonify({"error": message}), status


def _engine():
    return current_app.config.get("ENGINE")


def _record_json(rec: dict) -> dict:
    rid = rec["id"]
    base = f"/api/predictions/{rid}"
    rec = dict(rec)
    rec["is_abnormal"] = rec["predicted_class"] != "Normal"
    rec["urls"] = {
        "original": f"{base}/image/original",
        "processed": f"{base}/image/processed",
        "thumb": f"{base}/image/thumb",
        "gradcam": f"{base}/gradcam/",          # + <slug>?kind=overlay|heatmap&opacity=0.45&scaling=per_class
        "report": f"{base}/report.pdf",
    }
    rec["slugs"] = CLASS_SLUGS
    return rec


# ----------------------------------------------------------------------------- health / info
@api.get("/health")
def health():
    engine = _engine()
    try:
        db.stats()
        db_ok = True
    except Exception:
        db_ok = False
    return jsonify({
        "status": "ok" if (engine and db_ok) else "degraded",
        "model_loaded": engine is not None,
        "engine": engine.info() if engine else None,
        "model_error": current_app.config.get("ENGINE_ERROR"),
        "database_ok": db_ok,
        "classes": CLASSES,
        "supported_formats": sorted(e.lstrip(".").upper() for e in ALLOWED_EXTENSIONS),
        "max_upload_mb": MAX_UPLOAD_MB,
    })


@api.get("/model-info")
def model_info():
    engine = _engine()
    return jsonify({"engine": engine.info() if engine else None, "card": load_model_card()})


@api.get("/stats")
def stats():
    return jsonify(db.stats())


# ----------------------------------------------------------------------------- analysis
@api.post("/analyze")
def analyze():
    engine = _engine()
    if engine is None:
        return err("The AI model is not loaded: " + (current_app.config.get("ENGINE_ERROR") or "unknown error"), 503)
    file = request.files.get("ct_image")
    if file is None or not file.filename:
        return err("Please select a CT image first.")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return err("Unsupported file type. Please upload a PNG, JPG or JPEG image.")
    patient_id = (request.form.get("patient_id") or "").strip()
    if not PATIENT_RE.match(patient_id):
        return err("Patient ID may contain letters, digits, spaces and - _ . / only (max 64 characters).")
    data = file.read()
    if not data:
        return err("The selected file is empty.")
    try:
        record_id = run_analysis(engine, data, Path(file.filename).name[:200], patient_id)
    except ImageError as exc:
        return err(str(exc))
    except Exception as exc:  # model / runtime failure: never pretend it succeeded
        current_app.logger.exception("Analysis failed")
        return err(f"Analysis failed: {exc}", 500)
    return jsonify(_record_json(db.get_prediction(record_id))), 201


@api.post("/gradcam")
def gradcam_endpoint():
    """Explicit Grad-CAM endpoint: returns the stored class score + image URLs for one class."""
    body = request.get_json(silent=True) or {}
    class_name = body.get("class_name")
    try:
        rid = int(body.get("record_id"))
    except (TypeError, ValueError):
        return err("record_id is required.")
    rec = db.get_prediction(rid)
    if rec is None:
        return err("Record not found.", 404)
    if class_name not in CLASSES:
        return err("Please select a valid disease class.")
    slug = CLASS_SLUGS[class_name]
    base = f"/api/predictions/{rid}/gradcam/{slug}"
    return jsonify({
        "record_id": rid, "class_name": class_name, "class_score": rec["probabilities"][class_name],
        "overlay_url": f"{base}?kind=overlay", "heatmap_url": f"{base}?kind=heatmap",
        "message": "Grad-CAM visualization of model attention. Highlighted regions are not confirmed disease locations.",
    })


# ----------------------------------------------------------------------------- history
@api.get("/predictions")
def list_predictions():
    q = request.args
    try:
        limit = min(max(int(q.get("limit", 200)), 1), 500)
        offset = max(int(q.get("offset", 0)), 0)
    except ValueError:
        return err("Invalid paging parameters.")
    res = db.list_predictions(search=q.get("search", "")[:100], disease=q.get("disease", ""),
                              date_from=q.get("from", ""), date_to=q.get("to", ""), limit=limit, offset=offset)
    res["items"] = [_record_json(r) for r in res["items"]]
    return jsonify(res)


@api.get("/predictions/<int:rid>")
def get_prediction(rid):
    rec = db.get_prediction(rid)
    return jsonify(_record_json(rec)) if rec else err("Record not found.", 404)


@api.patch("/predictions/<int:rid>")
def patch_prediction(rid):
    body = request.get_json(silent=True) or {}
    patient_id = str(body.get("patient_id", "")).strip()
    if not PATIENT_RE.match(patient_id):
        return err("Patient ID may contain letters, digits, spaces and - _ . / only (max 64 characters).")
    if not db.update_patient_id(rid, patient_id):
        return err("Record not found.", 404)
    return jsonify(_record_json(db.get_prediction(rid)))


@api.delete("/predictions/<int:rid>")
def delete_prediction(rid):
    return jsonify({"deleted": rid}) if db.delete_prediction(rid) else err("Record not found.", 404)


@api.delete("/predictions")
def clear_history():
    if request.args.get("confirm") != "yes":
        return err("Confirmation required.")
    return jsonify({"deleted": db.clear_all()})


# ----------------------------------------------------------------------------- images
@api.get("/predictions/<int:rid>/image/<kind>")
def record_image(rid, kind):
    names = {"original": "original.png", "processed": "processed.png", "thumb": "thumb.jpg"}
    if kind not in names:
        return err("Unknown image type.", 404)
    path = RECORDS_DIR / str(rid) / names[kind]
    if not path.is_file():
        return err("Image not found.", 404)
    return send_file(path, max_age=3600)


@api.get("/predictions/<int:rid>/gradcam/<slug>")
def gradcam_image(rid, slug):
    class_name = SLUG_TO_CLASS.get(slug)
    if class_name is None:
        return err("Unknown disease class.", 404)
    kind = request.args.get("kind", "overlay")
    if kind not in ("overlay", "heatmap"):
        return err("kind must be 'overlay' or 'heatmap'.")
    try:
        opacity = min(max(float(request.args.get("opacity", "0.45")), 0.0), 1.0)
    except ValueError:
        return err("Invalid opacity.")
    scaling = request.args.get("scaling", "per_class")
    try:
        data, mime = render_gradcam(rid, class_name, kind, opacity, scaling)
    except LookupError as exc:
        return err(str(exc), 404)
    resp = Response(data, mimetype=mime)
    if request.args.get("download"):
        ext = "png" if kind == "heatmap" else "jpg"
        resp.headers["Content-Disposition"] = f'attachment; filename="gradcam_{rid}_{slug}_{kind}.{ext}"'
    resp.headers["Cache-Control"] = "private, max-age=600"
    return resp


# ----------------------------------------------------------------------------- reports
@api.get("/predictions/<int:rid>/report.pdf")
def report_pdf(rid):
    rec = db.get_prediction(rid)
    if rec is None:
        return err("Record not found.", 404)
    try:
        pdf = build_report(rec, db.get_settings())
    except Exception as exc:
        current_app.logger.exception("Report generation failed")
        return err(f"Report generation failed: {exc}", 500)
    resp = Response(pdf, mimetype="application/pdf")
    disp = "attachment" if request.args.get("download") else "inline"
    resp.headers["Content-Disposition"] = f'{disp}; filename="lung_report_{rid}.pdf"'
    return resp


# ----------------------------------------------------------------------------- settings
def _validate_settings(body: dict):
    out = {}
    for key, value in body.items():
        if key not in DEFAULT_SETTINGS:
            return None, f"Unknown setting: {key}"
        if key == "theme" and value not in ("midnight", "carbon", "light"):
            return None, "Invalid theme."
        if key == "heatmap_scaling" and value not in ("per_class", "shared"):
            return None, "Invalid heatmap scaling."
        if key == "heatmap_opacity":
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
                return None, "Heatmap opacity must be 0-100."
        if key in ("default_brightness", "default_contrast"):
            if not isinstance(value, int) or isinstance(value, bool) or not 50 <= value <= 150:
                return None, "Brightness / contrast must be 50-150."
        if key == "report_institution":
            if not isinstance(value, str) or len(value) > 120:
                return None, "Institution name must be text up to 120 characters."
            value = value.strip()
        if key in ("report_include_all_heatmaps", "report_include_patient_id") and not isinstance(value, bool):
            return None, f"{key} must be true or false."
        out[key] = value
    return out, None


@api.get("/settings")
def get_settings():
    return jsonify(db.get_settings())


@api.put("/settings")
def put_settings():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("Settings must be a JSON object.")
    clean, problem = _validate_settings(body)
    if problem:
        return err(problem)
    return jsonify(db.save_settings(clean))


@api.post("/settings/reset")
def reset_settings():
    return jsonify(db.reset_settings())


# ----------------------------------------------------------------------------- project figures (About page)
FIGURES = {
    "dataset": "fig1_dataset_preparation.png", "clahe": "fig2_clahe.png", "architecture": "fig4_efficientnet_architecture.png",
    "gradcam": "fig6_gradcam.png", "loss": "fig8_training_validation_loss.png", "confusion": "fig9_confusion_matrix.png",
}


@api.get("/figures/<name>")
def figure(name):
    """Serves the project's own training/evaluation figures (fixed whitelist, read-only)."""
    filename = FIGURES.get(name)
    path = PROJECT_DIR / "research" / "results_five_class" / (filename or "")
    if not filename or not path.is_file():
        return err("Figure not found.", 404)
    return send_file(path, max_age=86400)
