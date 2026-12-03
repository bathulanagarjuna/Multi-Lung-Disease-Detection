"""Automated backend tests (stub engine: see stub_engine.py).  Run:  python backend/tests/test_backend.py"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="lung_test_")
os.environ["DATA_DIR"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np                      # noqa: E402
from PIL import Image                   # noqa: E402

import config                           # noqa: E402
from app import create_app              # noqa: E402
from services import db                 # noqa: E402
from services.gradcam import normalise_cams  # noqa: E402
from services.preprocessing import clahe_rgb, to_model_input, IMAGENET_MEAN, IMAGENET_STD  # noqa: E402
from stub_engine import StubEngine      # noqa: E402


def png_bytes(w=300, h=260, seed=1, fmt="PNG"):
    rng = np.random.default_rng(seed)
    base = (rng.normal(110, 35, (h, w))).clip(0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(base).save(buf, format=fmt)
    return buf.getvalue()


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(engine=StubEngine())
        cls.c = cls.app.test_client()

    def upload(self, data=None, name="scan.png", patient="P-001", client=None):
        data = data if data is not None else png_bytes()
        return (client or self.c).post("/api/analyze", data={"ct_image": (io.BytesIO(data), name), "patient_id": patient},
                                       content_type="multipart/form-data")

    # ---------------------------------------------------------------- preprocessing / gradcam math
    def test_preprocessing_shape_and_normalisation(self):
        img = Image.fromarray(np.full((300, 260, 3), 128, np.uint8))
        x = to_model_input(img)
        self.assertEqual(x.shape, (1, 3, 224, 224))
        self.assertEqual(x.dtype, np.float32)
        expected = (128 / 255.0 - IMAGENET_MEAN[:, 0, 0]) / IMAGENET_STD[:, 0, 0]
        np.testing.assert_allclose(x[0, :, 10, 10], expected, rtol=1e-5)

    def test_clahe_changes_low_contrast_image(self):
        rng = np.random.default_rng(0)
        arr = (rng.normal(120, 4, (128, 128, 3))).clip(0, 255).astype(np.uint8)
        out = np.array(clahe_rgb(Image.fromarray(arr)))
        self.assertGreater(out.std(), arr.std() * 1.5)

    def test_gradcam_scaling_modes(self):
        raw = {"A": np.array([[0, 2.0]], np.float32), "B": np.array([[0, 0.2]], np.float32)}
        per = normalise_cams(raw, "per_class")
        sh = normalise_cams(raw, "shared")
        self.assertAlmostEqual(float(per["B"].max()), 1.0)
        self.assertAlmostEqual(float(sh["B"].max()), 0.1, places=5)
        self.assertAlmostEqual(float(sh["A"].max()), 1.0)
        zero = normalise_cams({"Z": np.zeros((2, 2), np.float32)}, "per_class")["Z"]
        self.assertEqual(float(zero.max()), 0.0)

    # ---------------------------------------------------------------- health
    def test_health(self):
        j = self.c.get("/api/health").get_json()
        self.assertTrue(j["model_loaded"])
        self.assertEqual(j["classes"], config.CLASSES)
        self.assertEqual(j["supported_formats"], ["JPEG", "JPG", "PNG"])

    def test_analyze_without_model_returns_503(self):
        a = create_app(engine=None, load_engine=False)
        r = self.upload(client=a.test_client())
        self.assertEqual(r.status_code, 503)
        self.assertIn("not loaded", r.get_json()["error"])
        self.assertFalse(a.test_client().get("/api/health").get_json()["model_loaded"])

    # ---------------------------------------------------------------- analysis flow
    def test_analyze_flow_and_probabilities(self):
        r = self.upload(png_bytes(seed=7), "chest.png", "PT-7")
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        j = r.get_json()
        self.assertEqual(set(j["probabilities"]), set(config.CLASSES))
        self.assertAlmostEqual(sum(j["probabilities"].values()), 100.0, delta=0.1)
        self.assertEqual(j["predicted_class"], max(j["probabilities"], key=j["probabilities"].get))
        self.assertEqual(j["confidence"], j["probabilities"][j["predicted_class"]])
        self.assertEqual(j["patient_id"], "PT-7")
        for kind in ("original", "processed", "thumb"):
            self.assertEqual(self.c.get(j["urls"][kind]).status_code, 200)

    def test_jpeg_upload(self):
        r = self.upload(png_bytes(fmt="JPEG"), "x.jpg")
        self.assertEqual(r.status_code, 201)

    def test_five_distinct_class_specific_heatmaps(self):
        j = self.upload(png_bytes(seed=11)).get_json()
        imgs = {}
        for cls, slug in config.CLASS_SLUGS.items():
            r = self.c.get(f"{j['urls']['gradcam']}{slug}?kind=heatmap")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.mimetype, "image/png")
            imgs[cls] = np.array(Image.open(io.BytesIO(r.data)))
        names = list(imgs)
        for i in range(len(names)):
            for k in range(i + 1, len(names)):
                self.assertFalse(np.array_equal(imgs[names[i]], imgs[names[k]]), (names[i], names[k]))
        ov = self.c.get(f"{j['urls']['gradcam']}normal?kind=overlay&opacity=0.7&scaling=shared&download=1")
        self.assertEqual(ov.status_code, 200)
        self.assertIn("attachment", ov.headers["Content-Disposition"])
        self.assertEqual(self.c.get(f"{j['urls']['gradcam']}nope").status_code, 404)

    def test_gradcam_post_endpoint(self):
        j = self.upload(png_bytes(seed=12)).get_json()
        r = self.c.post("/api/gradcam", json={"record_id": j["id"], "class_name": "Pneumonia"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["class_score"], j["probabilities"]["Pneumonia"])
        self.assertEqual(self.c.post("/api/gradcam", json={"record_id": j["id"], "class_name": "Flu"}).status_code, 400)
        self.assertEqual(self.c.post("/api/gradcam", json={"record_id": 99999, "class_name": "Normal"}).status_code, 404)

    # ---------------------------------------------------------------- validation
    def test_validation_errors(self):
        self.assertEqual(self.upload(name="scan.gif").status_code, 400)
        self.assertEqual(self.upload(name="scan.dcm").status_code, 400)
        self.assertEqual(self.upload(b"not an image at all", "a.png").status_code, 400)
        self.assertEqual(self.upload(b"", "a.png").status_code, 400)
        self.assertEqual(self.upload(png_bytes(16, 16), "tiny.png").status_code, 400)
        self.assertEqual(self.upload(patient="<script>").status_code, 400)
        r = self.c.post("/api/analyze", data={}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)
        # a truncated PNG
        self.assertEqual(self.upload(png_bytes()[:80], "cut.png").status_code, 400)
        # PNG data disguised with a .jpg name is still a valid image -> accepted by content, not name
        self.assertEqual(self.upload(png_bytes(), "disguised.jpg").status_code, 201)

    def test_too_large(self):
        big = b"\x00" * ((config.MAX_UPLOAD_MB + 2) * 1024 * 1024)
        r = self.upload(big, "huge.png")
        self.assertEqual(r.status_code, 413)
        self.assertIn("smaller than", r.get_json()["error"])

    # ---------------------------------------------------------------- history / persistence
    def test_history_search_filter_delete_and_persistence(self):
        db.clear_all()
        ids = []
        for i, pid in enumerate(["ALPHA-1", "BETA-2", "ALPHA-3"]):
            ids.append(self.upload(png_bytes(seed=100 + i), f"s{i}.png", pid).get_json())
        lst = self.c.get("/api/predictions").get_json()
        self.assertEqual(lst["total"], 3)
        self.assertEqual(self.c.get("/api/predictions?search=ALPHA").get_json()["total"], 2)
        self.assertEqual(self.c.get("/api/predictions?search=s1.png").get_json()["total"], 1)
        some = ids[0]["predicted_class"]
        by_cls = self.c.get(f"/api/predictions?disease={some}").get_json()
        self.assertTrue(all(it["predicted_class"] == some for it in by_cls["items"]))
        self.assertEqual(self.c.get("/api/predictions?from=2999-01-01T00:00:00Z").get_json()["total"], 0)
        self.assertEqual(self.c.get("/api/predictions?to=2000-01-01T00:00:00Z").get_json()["total"], 0)
        self.assertEqual(self.c.get("/api/predictions?from=2000-01-01T00:00:00Z&to=2999-01-01T00:00:00Z").get_json()["total"], 3)
        st = self.c.get("/api/stats").get_json()
        self.assertEqual(st["total"], 3)
        self.assertEqual(st["normal"] + st["abnormal"], 3)
        self.assertEqual(st["supported_classes"], 5)
        # persistence: a brand-new app instance sees the same rows (SQLite on disk)
        again = create_app(engine=StubEngine()).test_client().get("/api/predictions").get_json()
        self.assertEqual(again["total"], 3)
        # patch + delete
        rid = ids[1]["id"]
        self.assertEqual(self.c.patch(f"/api/predictions/{rid}", json={"patient_id": "NEW-9"}).get_json()["patient_id"], "NEW-9")
        self.assertEqual(self.c.delete(f"/api/predictions/{rid}").status_code, 200)
        self.assertEqual(self.c.get(f"/api/predictions/{rid}").status_code, 404)
        self.assertFalse((config.RECORDS_DIR / str(rid)).exists())
        self.assertEqual(self.c.delete(f"/api/predictions/{rid}").status_code, 404)
        self.assertEqual(self.c.delete("/api/predictions").status_code, 400)        # needs confirm
        self.assertEqual(self.c.delete("/api/predictions?confirm=yes").get_json()["deleted"], 2)
        self.assertEqual(self.c.get("/api/stats").get_json()["total"], 0)

    # ---------------------------------------------------------------- PDF
    def test_pdf_report_contains_real_data(self):
        from pypdf import PdfReader
        j = self.upload(png_bytes(seed=21), "report_me.png", "PDF-PT-21").get_json()
        r = self.c.get(j["urls"]["report"] + "?download=1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertTrue(r.data.startswith(b"%PDF"))
        self.assertIn("attachment", r.headers["Content-Disposition"])
        text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages)
        for needle in ["MULTI-LUNG DISEASE DETECTION", "PDF-PT-21", j["predicted_class"], f'{j["confidence"]:.2f}%',
                       "EfficientNet-B0", "Medical disclaimer", "TEST STUB ENGINE", "Grad-CAM"]:
            self.assertIn(needle, text, needle)
        for cls, val in j["probabilities"].items():
            self.assertIn(f"{val:.2f}%", text)
        self.assertEqual(self.c.get("/api/predictions/424242/report.pdf").status_code, 404)
        # report preferences respected
        self.c.put("/api/settings", json={"report_include_patient_id": False, "report_include_all_heatmaps": False,
                                          "report_institution": "Test Hospital"})
        text2 = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(self.c.get(j["urls"]["report"]).data)).pages)
        self.assertNotIn("PDF-PT-21", text2)
        self.assertIn("Test Hospital", text2)
        self.assertNotIn("Class-specific Grad-CAM heatmaps", text2)
        self.c.post("/api/settings/reset")

    # ---------------------------------------------------------------- settings
    def test_settings(self):
        self.assertEqual(self.c.get("/api/settings").get_json(), config.DEFAULT_SETTINGS)
        r = self.c.put("/api/settings", json={"theme": "light", "heatmap_opacity": 60, "heatmap_scaling": "shared"})
        self.assertEqual(r.get_json()["theme"], "light")
        self.assertEqual(create_app(engine=StubEngine()).test_client().get("/api/settings").get_json()["heatmap_opacity"], 60)
        for bad in ({"theme": "neon"}, {"heatmap_opacity": 101}, {"heatmap_opacity": "5"}, {"nope": 1},
                    {"default_brightness": 10}, {"report_institution": "x" * 500}, {"report_include_patient_id": "yes"}):
            self.assertEqual(self.c.put("/api/settings", json=bad).status_code, 400, bad)
        self.assertEqual(self.c.post("/api/settings/reset").get_json(), config.DEFAULT_SETTINGS)

    def test_figures_and_root(self):
        self.assertEqual(self.c.get("/api/figures/confusion").status_code, 200)
        self.assertEqual(self.c.get("/api/figures/..%2Fapp.py").status_code, 404)
        self.assertEqual(self.c.get("/api/figures/nope").status_code, 404)
        root = self.c.get("/")
        self.assertEqual(root.status_code, 200)
        self.assertIn(b"Multi-Lung", root.data)
        for asset in ("css/app.css", "js/core.js", "js/main.js"):
            self.assertEqual(self.c.get("/assets/" + asset).status_code, 200, asset)

    def test_model_info_and_frontend_root(self):
        card = self.c.get("/api/model-info").get_json()["card"]
        self.assertAlmostEqual(card["test_metrics"]["Accuracy"], 0.8197, places=3)
        self.assertEqual(card["classes"], config.CLASSES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
