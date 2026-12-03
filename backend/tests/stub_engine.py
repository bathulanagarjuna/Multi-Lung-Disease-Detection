"""TEST-ONLY stand-in for TorchEngine.

It lets the automated tests and UI development exercise everything EXCEPT the neural network
(upload, preprocessing, storage, Grad-CAM rendering, history, PDF...) on machines without PyTorch.
Its outputs are NOT predictions. It is never used by backend/app.py, and records created with it
are flagged engine='stub' (the UI shows a red banner, the PDF prints a warning).
"""
import numpy as np

from config import CLASSES


class StubEngine:
    name = "TEST-STUB"
    is_stub = True

    def info(self):
        return {"name": self.name, "checkpoint": "stub.pth", "device": "cpu", "torch": "n/a", "stub": True}

    def analyze(self, x):
        # deterministic pseudo-scores derived from the pixels (so different images differ)
        seed = int(abs(float(x.sum())) * 1000) % (2 ** 32)
        rng = np.random.default_rng(seed)
        logits = rng.normal(size=len(CLASSES)) * 2.0
        e = np.exp(logits - logits.max())
        probs = e / e.sum()
        yy, xx = np.mgrid[0:7, 0:7]
        cams = {}
        for i, c in enumerate(CLASSES):
            cy, cx = 1 + (i * 2) % 5, 1 + (i * 3) % 5
            cams[c] = (np.exp(-((yy - cy) ** 2 + (xx - cx) ** 2) / 3.0) * probs[i]).astype(np.float32)
        return probs, cams
