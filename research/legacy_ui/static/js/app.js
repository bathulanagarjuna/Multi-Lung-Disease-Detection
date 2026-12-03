
const imageInput = document.getElementById("ctImage");
const previewImage = document.getElementById("previewImage");
const placeholder = document.getElementById("uploadPlaceholder");
const analyzeBtn = document.getElementById("analyzeBtn");

const heatmapImage = document.getElementById("heatmapImage");
const heatmapPlaceholder = document.getElementById("heatmapPlaceholder");

const probabilityList = document.getElementById("probabilityList");

let selectedFile = null;
let currentImageUrl = null;
let currentProbabilities = {};
let selectedDisease = null;


// --------------------------------------------------
// Clinical assessment information
// These are criteria, not AI-generated stage predictions.
// --------------------------------------------------

const CLINICAL_INFO = {
    "COVID-19": {
        stage: "Not assessed",
        description: "Clinical severity requires medical assessment.",
        criteria: [
            "Assess oxygen saturation (SpO2).",
            "Evaluate respiratory rate and breathing difficulty.",
            "Check oxygen requirement and other clinical findings.",
            "Clinical severity must be determined by a qualified clinician."
        ]
    },

    "Normal": {
        stage: "Not applicable",
        description: "The model selected the Normal classification category.",
        criteria: [
            "No disease was selected as the highest-scoring class.",
            "This model result does not confirm that the lungs are healthy.",
            "Correlate with radiologist interpretation and clinical findings."
        ]
    },

    "Pneumonia": {
        stage: "Not assessed",
        description: "Severity requires clinical assessment.",
        criteria: [
            "CURB-65 is a clinical severity assessment tool.",
            "Assess confusion, blood urea, respiratory rate, blood pressure and age.",
            "PSI may also be used for pneumonia risk assessment.",
            "CURB-65 is not a pneumonia disease stage."
        ]
    },

    "Tuberculosis": {
        stage: "Not assessed",
        description: "TB status requires clinical and microbiological assessment.",
        criteria: [
            "Assess whether infection is latent or active.",
            "Review chest imaging and clinical symptoms.",
            "Perform appropriate sputum testing and molecular testing.",
            "Evaluate disease extent and drug resistance where indicated.",
            "These categories cannot be determined from this model score alone."
        ]
    },

    "Lung Cancer": {
        stage: "Not assessed",
        description: "Cancer stage requires a complete clinical workup.",
        criteria: [
            "TNM staging evaluates tumour extent (T).",
            "Regional lymph node involvement is assessed (N).",
            "Distant metastasis is assessed (M).",
            "Pathology and appropriate imaging are required.",
            "A single CT image classification score cannot establish TNM stage."
        ]
    }
};


// --------------------------------------------------
// Update clinical assessment section
// --------------------------------------------------

function updateClinicalAssessment(disease) {
    const info = CLINICAL_INFO[disease];

    document.getElementById("stageDisease").textContent = disease;
    document.getElementById("currentStage").textContent = info.stage;
    document.getElementById("stageDescription").textContent =
        info.description;

    document.getElementById("progressionTime").textContent =
        "Not estimable";

    const criteria = document.getElementById("clinicalCriteria");
    criteria.innerHTML = "";

    const list = document.createElement("ul");
    list.style.paddingLeft = "20px";

    info.criteria.forEach(item => {
        const li = document.createElement("li");
        li.textContent = item;
        list.appendChild(li);
    });

    criteria.appendChild(list);
}


// --------------------------------------------------
// Update heatmap viewer
// --------------------------------------------------

function resetHeatmapViewer(message = "Heatmap awaiting analysis") {
    heatmapImage.hidden = true;
    heatmapImage.removeAttribute("src");

    heatmapPlaceholder.hidden = false;

    const heading = heatmapPlaceholder.querySelector("h3");
    const paragraph = heatmapPlaceholder.querySelector("p");

    heading.textContent = message;
    paragraph.textContent =
        "Analyze a CT image to generate the Grad-CAM overlay.";

    document.getElementById("heatmapSubtitle").textContent =
        "Model attention visualization";
}


// --------------------------------------------------
// Generate disease probability graph
// --------------------------------------------------

function renderDiseaseGraph() {
    probabilityList.innerHTML = "";

    for (const [name, rawScore] of Object.entries(currentProbabilities)) {

        const score = Number(rawScore);

        const row = document.createElement("div");
        row.className = "prob-row";

        row.title =
            `${name}: ${score.toFixed(2)}%. Click to view its heatmap.`;

        if (name === selectedDisease) {
            row.classList.add("selected");
        }

        const label = document.createElement("div");
        label.className = "prob-label";

        const diseaseName = document.createElement("span");
        diseaseName.textContent = name;

        const percentage = document.createElement("span");
        percentage.textContent = score.toFixed(2) + "%";

        label.append(diseaseName, percentage);

        const track = document.createElement("div");
        track.className = "prob-track";

        const fill = document.createElement("div");
        fill.className = "prob-fill";

        fill.style.width =
            Math.min(100, Math.max(0, score)) + "%";

        track.appendChild(fill);
        row.append(label, track);

        row.addEventListener("click", () => {
            selectDisease(name);
        });

        probabilityList.appendChild(row);
    }
}


// --------------------------------------------------
// Select disease from graph
// --------------------------------------------------

async function selectDisease(className) {
    selectedDisease = className;

    renderDiseaseGraph();
    updateClinicalAssessment(className);

    await generateHeatmap(className);
}


// --------------------------------------------------
// Generate class-specific Grad-CAM
// --------------------------------------------------

async function generateHeatmap(className) {

    if (!currentImageUrl) {
        return;
    }

    heatmapImage.hidden = true;
    heatmapPlaceholder.hidden = false;

    const heading = heatmapPlaceholder.querySelector("h3");
    const paragraph = heatmapPlaceholder.querySelector("p");

    heading.textContent = "Generating Grad-CAM...";
    paragraph.textContent =
        `Generating attention visualization for ${className}.`;

    document.getElementById("heatmapSubtitle").textContent =
        `${className} · Grad-CAM`;

    try {

        const response = await fetch("/explain", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                class_name: className,
                image_url: currentImageUrl
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || "Grad-CAM generation failed."
            );
        }

        if (!data.heatmap_url) {
            throw new Error("Heatmap URL was not returned by the server.");
        }

        heatmapImage.onload = () => {
            heatmapImage.hidden = false;
            heatmapPlaceholder.hidden = true;
        };

        heatmapImage.onerror = () => {
            resetHeatmapViewer("Heatmap loading failed");
        };

        heatmapImage.src =
            data.heatmap_url + "?t=" + Date.now();

        const score = Number(
            data.class_score ?? currentProbabilities[className]
        );

        document.getElementById("heatmapSubtitle").textContent =
            `${className} · Model score: ${score.toFixed(2)}%`;

    } catch (error) {

        heading.textContent = "Heatmap unavailable";
        paragraph.textContent = error.message;

        console.error("Grad-CAM error:", error);
    }
}


// --------------------------------------------------
// Clear previous analysis
// --------------------------------------------------

function clearAnalysis() {

    currentImageUrl = null;
    currentProbabilities = {};
    selectedDisease = null;

    document.getElementById("emptyResult").hidden = false;
    document.getElementById("resultContent").hidden = true;

    probabilityList.innerHTML = `
        <div class="empty-result">
            <p>Probability graph will appear after image analysis.</p>
        </div>
    `;

    document.getElementById("stageDisease").textContent =
        "Awaiting analysis";

    document.getElementById("currentStage").textContent =
        "Not assessed";

    document.getElementById("stageDescription").textContent =
        "Requires disease-specific clinical information.";

    document.getElementById("progressionTime").textContent =
        "Not available";

    document.getElementById("clinicalCriteria").textContent =
        "Select a disease from the probability graph to display its clinical assessment requirements.";

    resetHeatmapViewer();
}


// --------------------------------------------------
// Image selection and preview
// --------------------------------------------------

imageInput.addEventListener("change", () => {

    const file = imageInput.files[0];

    if (!file) {
        return;
    }

    const allowedTypes = ["image/png", "image/jpeg"];

    if (!allowedTypes.includes(file.type)) {
        alert("Please select a PNG or JPG image.");
        imageInput.value = "";
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        alert("Image must be smaller than 10 MB.");
        imageInput.value = "";
        return;
    }

    if (previewImage.src.startsWith("blob:")) {
        URL.revokeObjectURL(previewImage.src);
    }

    selectedFile = file;

    clearAnalysis();

    previewImage.src = URL.createObjectURL(file);
    previewImage.hidden = false;
    placeholder.hidden = true;
});


// --------------------------------------------------
// Reset image
// --------------------------------------------------

document.getElementById("resetImage").addEventListener("click", () => {

    if (previewImage.src.startsWith("blob:")) {
        URL.revokeObjectURL(previewImage.src);
    }

    imageInput.value = "";

    selectedFile = null;

    previewImage.removeAttribute("src");
    previewImage.hidden = true;

    placeholder.hidden = false;

    clearAnalysis();
});


// --------------------------------------------------
// Analyze CT image
// --------------------------------------------------

analyzeBtn.addEventListener("click", async () => {

    if (!selectedFile) {
        alert("Please upload a CT image first.");
        return;
    }

    const formData = new FormData();

    formData.append("ct_image", selectedFile);

    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "Analyzing image...";

    try {

        const response = await fetch("/predict", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || "Prediction failed."
            );
        }

        if (!data.probabilities || !data.image_url) {
            throw new Error("Incomplete prediction response.");
        }

        // Save prediction information

        currentImageUrl = data.image_url;
        currentProbabilities = data.probabilities;
        selectedDisease = data.prediction;

        // Display AI analysis

        document.getElementById("emptyResult").hidden = true;
        document.getElementById("resultContent").hidden = false;

        document.getElementById("predictionName").textContent =
            data.prediction;

        document.getElementById("predictionConfidence").textContent =
            "Model score: " + Number(data.confidence).toFixed(2) + "%";

        document.getElementById("reportNote").textContent =
            data.message ||
            "Research prototype output. Not a medical diagnosis.";

        // Display disease probability bars

        renderDiseaseGraph();

        // Display clinical information for predicted disease

        updateClinicalAssessment(data.prediction);

        // Scroll to AI analysis

        document.getElementById("analysis").scrollIntoView({
            behavior: "smooth",
            block: "start"
        });

        // Automatically generate predicted disease heatmap

        await generateHeatmap(data.prediction);

    } catch (error) {

        alert(error.message);
        console.error("Prediction error:", error);

    } finally {

        analyzeBtn.disabled = false;
        analyzeBtn.textContent = "✦  Analyze CT Image";
    }
});
