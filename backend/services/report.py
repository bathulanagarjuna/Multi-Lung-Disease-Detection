"""PDF report generation (ReportLab). Uses only stored, real prediction data."""
from __future__ import annotations

import io
from datetime import datetime
from typing import Dict

from PIL import Image
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image as RLImage, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from config import CLASSES
from services.analysis import load_model_card, render_gradcam, record_dir

NAVY = colors.HexColor("#0b1d4a")
BLUE = colors.HexColor("#1d6fe8")
GREY = colors.HexColor("#5b6478")
LIGHT = colors.HexColor("#eef3fb")
CLASS_COLORS = {
    "Lung Cancer": "#ef3b36", "Pneumonia": "#1e90ff", "Tuberculosis": "#22c55e",
    "COVID-19": "#f59e0b", "Normal": "#8b5cf6",
}
DISPLAY_ORDER = ["Lung Cancer", "Pneumonia", "Tuberculosis", "COVID-19", "Normal"]

DISCLAIMER = ("This report was produced by a research prototype. It is NOT a medical diagnosis and must not be "
              "used for clinical decisions. The model has only been evaluated on one project test split and has "
              "not been clinically validated. Any finding must be reviewed by a qualified medical professional.")
GRADCAM_NOTE = ("Grad-CAM shows which image regions most influenced the model's score for a class. It does not "
                "prove that a disease is present and does not localise a clinically confirmed lesion.")


def _img(data: bytes, max_w: float, max_h: float) -> RLImage:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((900, 900))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88)
    buf.seek(0)
    ratio = min(max_w / im.width, max_h / im.height)
    return RLImage(buf, width=im.width * ratio, height=im.height * ratio)


def _bars(probs: Dict[str, float], width: float = 120 * mm) -> Drawing:
    row_h = 7 * mm
    d = Drawing(width + 45 * mm, row_h * len(DISPLAY_ORDER))
    for i, name in enumerate(DISPLAY_ORDER):
        y = (len(DISPLAY_ORDER) - 1 - i) * row_h
        value = float(probs.get(name, 0.0))
        d.add(String(0, y + 2 * mm, name, fontName="Helvetica", fontSize=9, fillColor=colors.black))
        d.add(Rect(30 * mm, y + 1.5 * mm, width - 30 * mm, 3.6 * mm, fillColor=LIGHT, strokeColor=None))
        d.add(Rect(30 * mm, y + 1.5 * mm, max((width - 30 * mm) * value / 100.0, 0.4), 3.6 * mm,
                   fillColor=colors.HexColor(CLASS_COLORS[name]), strokeColor=None))
        d.add(String(width + 2 * mm, y + 2 * mm, f"{value:.2f}%", fontName="Helvetica-Bold", fontSize=9))
    return d


def build_report(rec: dict, settings: dict) -> bytes:
    rid = rec["id"]
    styles = getSampleStyleSheet()
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=NAVY, fontSize=12, spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("small", parent=body, fontSize=7.5, leading=10, textColor=GREY)
    center = ParagraphStyle("center", parent=small, alignment=TA_CENTER)

    buf = io.BytesIO()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(15 * mm, 9 * mm, "Research prototype - not a medical diagnosis")
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Report #{rid}  |  Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm,
                            bottomMargin=16 * mm, title=f"Multi-Lung Disease Detection report #{rid}",
                            author="Multi-Lung Disease Detection")
    story = []

    title = Table([[Paragraph('<font color="white" size="17"><b>MULTI-LUNG DISEASE DETECTION</b></font><br/>'
                              '<font color="#bcd3ff" size="9">AI-Powered CT Scan Analysis &mdash; Analysis Report</font>',
                              styles["Normal"])]], colWidths=[180 * mm])
    title.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                               ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
    story += [title, Spacer(1, 4 * mm)]

    if rec.get("engine") == "stub":
        story += [Paragraph('<font color="#b91c1c"><b>TEST STUB ENGINE - values below are NOT model predictions.</b></font>', body)]

    created = datetime.strptime(rec["created_at"], "%Y-%m-%dT%H:%M:%SZ").strftime("%d %b %Y, %H:%M:%S UTC")
    meta = [["Report ID", f"#{rid}"], ["Analysis date", created], ["Image file", rec["filename"]],
            ["Image size", f'{rec["width"]} x {rec["height"]} px (2D image)']]
    if settings.get("report_include_patient_id", True):
        meta.insert(1, ["Patient ID", rec["patient_id"] or "Not entered"])
    if settings.get("report_institution"):
        meta.insert(0, ["Institution", settings["report_institution"]])
    t = Table([[Paragraph(f"<b>{k}</b>", body), Paragraph(str(v).replace("&", "&amp;").replace("<", "&lt;"), body)]
               for k, v in meta], colWidths=[35 * mm, 145 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5deee")),
                           ("BACKGROUND", (0, 0), (0, -1), LIGHT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t, Spacer(1, 4 * mm)]

    pred = rec["predicted_class"]
    lab = ParagraphStyle("lab", parent=body, fontSize=9, leading=12, textColor=GREY)
    big = ParagraphStyle("big", parent=body, fontSize=18, leading=24, textColor=colors.HexColor(CLASS_COLORS[pred]),
                         fontName="Helvetica-Bold")
    box = Table([[[Paragraph("Predicted disease (highest model score)", lab), Paragraph(pred, big)],
                  [Paragraph("Confidence", lab), Paragraph(f'{rec["confidence"]:.2f}%', big)]]],
                colWidths=[110 * mm, 70 * mm])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, colors.HexColor(CLASS_COLORS[pred])),
                             ("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("TOPPADDING", (0, 0), (-1, -1), 7),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story += [box, Spacer(1, 3 * mm)]

    original = (record_dir(rid) / "original.png").read_bytes()
    opacity = float(settings.get("heatmap_opacity", 45)) / 100.0
    scaling = settings.get("heatmap_scaling", "per_class")
    overlay, _ = render_gradcam(rid, pred, "overlay", opacity, scaling)
    pair = Table([[_img(original, 84 * mm, 84 * mm), _img(overlay, 84 * mm, 84 * mm)],
                  [Paragraph("Uploaded CT image", center), Paragraph(f"Grad-CAM for predicted class ({pred})", center)]],
                 colWidths=[90 * mm, 90 * mm])
    pair.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, 0), "MIDDLE")]))
    story += [pair]

    story += [Paragraph("Disease probabilities (softmax output of the model)", h2), _bars(rec["probabilities"])]

    if settings.get("report_include_all_heatmaps", True):
        cells, labels = [], []
        for name in DISPLAY_ORDER:
            data, _ = render_gradcam(rid, name, "overlay", opacity, scaling)
            cells.append(_img(data, 33 * mm, 33 * mm))
            labels.append(Paragraph(f'<b>{name}</b><br/>{rec["probabilities"][name]:.2f}%', center))
        grid = Table([cells, labels], colWidths=[36 * mm] * 5)
        grid.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, 0), "MIDDLE")]))
        scale_txt = ("each map normalised on its own" if scaling != "shared"
                     else "all maps share one intensity scale")
        story += [KeepTogether([Paragraph("Class-specific Grad-CAM heatmaps", h2), grid,
                                Paragraph(f"Heatmap opacity {int(opacity * 100)}%; {scale_txt}. " + GRADCAM_NOTE, small)])]
    else:
        story += [Paragraph(GRADCAM_NOTE, small)]

    card = load_model_card()
    m = card.get("test_metrics", {})
    model_rows = [["Architecture", "EfficientNet-B0 (timm), 5-class head, 224 x 224 input"],
                  ["Checkpoint file", rec["model_file"]],
                  ["Class order", ", ".join(CLASSES)],
                  ["Preprocessing", "CLAHE (LAB L-channel, clip 2.0, 8x8) -> resize 224x224 -> ImageNet normalisation"]]
    if m:
        model_rows.append(["Held-out test result (project split)",
                           f'accuracy {m.get("Accuracy", 0) * 100:.2f}%, macro F1 {m.get("Macro F1-Score", 0):.3f}, '
                           f'macro ROC-AUC {m.get("ROC-AUC (macro OVR)", 0):.3f} - not clinical validation'])
    mt = Table([[Paragraph(f"<b>{k}</b>", body), Paragraph(v, body)] for k, v in model_rows], colWidths=[48 * mm, 132 * mm])
    mt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5deee")),
                            ("BACKGROUND", (0, 0), (0, -1), LIGHT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [KeepTogether([Paragraph("Model information", h2), mt])]

    dis = Table([[Paragraph(f"<b>Medical disclaimer.</b> {DISCLAIMER}", body)]], colWidths=[180 * mm])
    dis.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#b91c1c")),
                             ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdf1f1")),
                             ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [Spacer(1, 4 * mm), dis]

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
