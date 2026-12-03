
from pathlib import Path
import uuid

import cv2
import numpy as np
import torch
import torch.nn.functional as F
import timm

from PIL import Image
from flask import Flask, request, jsonify, render_template
from torchvision import transforms
from werkzeug.utils import secure_filename


# Project configuration
BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models_five_class" / "best_model.pth"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

CLASSES = [
    "COVID-19",
    "Normal",
    "Pneumonia",
    "Tuberculosis",
    "Lung Cancer"
]

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024


# Same CLAHE preprocessing used during V1 training
def clahe_rgb(pil_img):
    arr = np.array(pil_img.convert("RGB"))
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)

    cl = cv2.createCLAHE(
        clipLimit=2.0,
        tileGridSize=(8, 8)
    ).apply(l)

    result = cv2.merge((cl, a, b))
    result = cv2.cvtColor(result, cv2.COLOR_LAB2RGB)

    return Image.fromarray(result)


# Same validation preprocessing used during V1 training
preprocess = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        [0.485, 0.456, 0.406],
        [0.229, 0.224, 0.225]
    )
])


# Load trained V1 checkpoint
if not MODEL_PATH.exists():
    raise FileNotFoundError(f"V1 model not found: {MODEL_PATH}")

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE,
    weights_only=False
)

model_classes = checkpoint.get("classes", CLASSES)

if model_classes != CLASSES:
    raise ValueError("Checkpoint class order does not match application classes.")

model = timm.create_model(
    "efficientnet_b0",
    pretrained=False,
    num_classes=len(CLASSES)
).to(DEVICE)

model.load_state_dict(checkpoint["model_state"])
model.eval()

print("V1 model loaded successfully.")
print("Device:", DEVICE)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/predict", methods=["POST"])
def predict():
    if "ct_image" not in request.files:
        return jsonify({"error": "Please upload a CT image."}), 400

    file = request.files["ct_image"]

    if not file.filename:
        return jsonify({"error": "No image selected."}), 400

    extension = Path(file.filename).suffix.lower()

    if extension not in [".png", ".jpg", ".jpeg"]:
        return jsonify({"error": "Only PNG and JPG images are supported."}), 400

    try:
        image = Image.open(file.stream).convert("RGB")
        image = clahe_rgb(image)

        tensor = preprocess(image).unsqueeze(0).to(DEVICE)

        with torch.inference_mode():
            outputs = model(tensor)
            probabilities = torch.softmax(outputs, dim=1)[0]

        predicted_index = int(torch.argmax(probabilities).item())

        scores = {
            CLASSES[i]: round(float(probabilities[i].item()) * 100, 2)
            for i in range(len(CLASSES))
        }

        filename = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4().hex}_{filename}"
        save_path = UPLOAD_DIR / unique_name
        image.save(save_path)

        return jsonify({
            "prediction": CLASSES[predicted_index],
            "confidence": scores[CLASSES[predicted_index]],
            "probabilities": scores,
            "image_url": f"/static/uploads/{unique_name}",
            "message": "Research prototype output only. Not a medical diagnosis."
        })

    except Exception as error:
        return jsonify({"error": f"Image processing failed: {str(error)}"}), 400


@app.route("/explain", methods=["POST"])
def explain():
    data = request.get_json(silent=True) or {}

    class_name = data.get("class_name")
    image_url = data.get("image_url", "")

    if class_name not in CLASSES:
        return jsonify({"error": "Please select a valid disease class."}), 400

    # Accept only an image filename from our upload folder
    filename = Path(image_url).name

    if not filename or filename in [".", ".."]:
        return jsonify({"error": "Please analyze a CT image first."}), 400

    image_path = UPLOAD_DIR / filename

    if not image_path.is_file():
        return jsonify({"error": "Uploaded CT image was not found. Please upload it again."}), 404

    hook_data = {}

    def capture_features(module, inputs, output):
        hook_data["features"] = output

    hook = model.conv_head.register_forward_hook(capture_features)

    try:
        # Load the same CLAHE-processed image used for prediction
        image = Image.open(image_path).convert("RGB")
        tensor = preprocess(image).unsqueeze(0).to(DEVICE)

        class_index = CLASSES.index(class_name)

        # Gradients are required for Grad-CAM
        with torch.enable_grad():
            model.zero_grad(set_to_none=True)

            logits = model(tensor)
            probabilities = torch.softmax(logits, dim=1)

            features = hook_data.get("features")

            if features is None:
                raise RuntimeError("Could not capture EfficientNet feature maps.")

            gradients = torch.autograd.grad(
                outputs=logits[0, class_index],
                inputs=features,
                retain_graph=False,
                create_graph=False
            )[0]

            # Grad-CAM: average gradients to obtain channel weights
            weights = gradients.mean(dim=(2, 3), keepdim=True)
            cam = torch.relu((weights * features).sum(dim=1, keepdim=True))

            cam = F.interpolate(
                cam,
                size=(image.height, image.width),
                mode="bilinear",
                align_corners=False
            )

            cam = cam[0, 0].detach().cpu().numpy()

        # Normalize heatmap to 0–255
        cam = cam - cam.min()
        if cam.max() > 0:
            cam = cam / cam.max()

        cam_uint8 = np.uint8(255 * cam)

        # Create a colored heatmap and overlay it on the CT image
        heatmap_bgr = cv2.applyColorMap(
            cam_uint8,
            cv2.COLORMAP_JET
        )
        heatmap_rgb = cv2.cvtColor(
            heatmap_bgr,
            cv2.COLOR_BGR2RGB
        )

        original_rgb = np.array(image.convert("RGB"))

        overlay = cv2.addWeighted(
            original_rgb,
            0.55,
            heatmap_rgb,
            0.45,
            0
        )

        # Save the class-specific explanation
        heatmap_name = f"gradcam_{class_index}_{uuid.uuid4().hex}.jpg"
        heatmap_path = UPLOAD_DIR / heatmap_name

        Image.fromarray(overlay).save(heatmap_path, quality=95)

        return jsonify({
            "class_name": class_name,
            "class_score": round(
                float(probabilities[0, class_index].item()) * 100, 2
            ),
            "heatmap_url": f"/static/uploads/{heatmap_name}",
            "message": (
                "Grad-CAM visualization of model attention. "
                "Highlighted regions are not confirmed disease locations."
            )
        })

    except Exception as error:
        return jsonify({"error": f"Grad-CAM generation failed: {str(error)}"}), 500

    finally:
        hook.remove()


@app.errorhandler(413)
def file_too_large(error):
    return jsonify({"error": "Image must be smaller than 10 MB."}), 413


if __name__ == "__main__":
    app.run(debug=True)
