"""PyTorch inference + class-specific Grad-CAM for the trained EfficientNet-B0.

This is the ONLY module that imports torch/timm. It is a direct port of the logic in the
original app.py (/predict and /explain), merged so that ONE forward pass yields:
  * the softmax probabilities, and
  * a Grad-CAM map for each of the five classes (gradient of that class's logit w.r.t. the
    `conv_head` feature maps - the same target layer the original app used).

Nothing here is random or hard-coded; if the model cannot be loaded the application reports
that clearly and refuses to produce predictions.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


class EngineUnavailable(RuntimeError):
    """Raised when the model/PyTorch cannot be loaded. The message is shown to the user."""


class TorchEngine:
    name = "EfficientNet-B0"
    is_stub = False

    def __init__(self, model_path: Path, classes: List[str]):
        try:
            import torch
            import timm
        except ImportError as exc:  # pragma: no cover - depends on the user's machine
            raise EngineUnavailable(
                f"PyTorch / timm are not installed ({exc}). Run start_project.bat or "
                "'pip install -r backend/requirements.txt'."
            )
        self.torch = torch
        self.classes = list(classes)
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise EngineUnavailable(
                f"Model checkpoint not found: {self.model_path}. "
                "Place best_model.pth in the 'models' folder or set MODEL_PATH in .env."
            )
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        try:
            checkpoint = torch.load(self.model_path, map_location=self.device, weights_only=True)
        except Exception as exc:
            raise EngineUnavailable(f"Could not read checkpoint {self.model_path.name}: {exc}")

        ckpt_classes = list(checkpoint.get("classes", self.classes))
        if ckpt_classes != self.classes:
            raise EngineUnavailable(
                "Checkpoint class order does not match the application.\n"
                f"  checkpoint : {ckpt_classes}\n  application: {self.classes}"
            )
        model = timm.create_model("efficientnet_b0", pretrained=False, num_classes=len(self.classes))
        try:
            model.load_state_dict(checkpoint["model_state"])
        except Exception as exc:
            raise EngineUnavailable(f"Checkpoint weights do not match EfficientNet-B0 (5 classes): {exc}")
        self.model = model.to(self.device).eval()
        self._lock = threading.Lock()
        self.torch_version = torch.__version__

    # ------------------------------------------------------------------ info
    def info(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "checkpoint": self.model_path.name,
            "device": str(self.device),
            "torch": self.torch_version,
            "stub": False,
        }

    # -------------------------------------------------------------- analysis
    def analyze(self, x: np.ndarray) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
        """x: float32 array (1,3,224,224). Returns (probabilities[5], {class: raw 7x7 CAM})."""
        torch = self.torch
        tensor = torch.from_numpy(x).to(self.device)
        captured = {}
        handle = self.model.conv_head.register_forward_hook(
            lambda _module, _inputs, output: captured.__setitem__("features", output)
        )
        try:
            with self._lock, torch.enable_grad():
                self.model.zero_grad(set_to_none=True)
                logits = self.model(tensor)
                probs = torch.softmax(logits, dim=1)[0]
                features = captured.get("features")
                if features is None:
                    raise RuntimeError("Could not capture EfficientNet feature maps.")
                cams: Dict[str, np.ndarray] = {}
                last = len(self.classes) - 1
                for index, name in enumerate(self.classes):
                    grads = torch.autograd.grad(
                        outputs=logits[0, index], inputs=features,
                        retain_graph=index < last, create_graph=False,
                    )[0]
                    weights = grads.mean(dim=(2, 3), keepdim=True)            # channel weights
                    cam = torch.relu((weights * features).sum(dim=1))[0]      # (H', W') = 7x7
                    cams[name] = cam.detach().cpu().numpy().astype(np.float32)
                probabilities = probs.detach().cpu().numpy().astype(np.float64)
        finally:
            handle.remove()
        return probabilities, cams
