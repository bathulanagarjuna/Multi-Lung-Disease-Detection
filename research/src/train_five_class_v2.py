import argparse, json, random, math
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from PIL import Image
import matplotlib.pyplot as plt
import seaborn as sns
from tqdm import tqdm

import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from torchvision import transforms
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import (accuracy_score, precision_recall_fscore_support,
    classification_report, confusion_matrix, roc_auc_score)
from sklearn.preprocessing import label_binarize
import timm

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results_five_class_v2"
MODELS = ROOT / "models_five_class_v2"
CLASSES = ["COVID-19", "Normal", "Pneumonia", "Tuberculosis", "Lung Cancer"]
CLASS_TO_IDX = {c:i for i,c in enumerate(CLASSES)}
SEED = 42

def seed_everything(seed=SEED):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)

def load_manifest():
    p = DATA / "processed" / "metadata_split_five_class.csv"
    if not p.exists():
        raise FileNotFoundError(
            f"Missing {p}. Read README.md and create metadata.csv from verified dataset metadata.")
    df = pd.read_csv(p)
    required = {"path","label","patient_id","modality","source","reference_standard","split"}
    missing = required - set(df.columns)
    if missing: raise ValueError(f"metadata.csv missing columns: {sorted(missing)}")
    df = df.dropna(subset=list(required)).copy()
    df["path"] = df["path"].apply(lambda x: str((DATA / x).resolve()) if not Path(x).is_absolute() else x)
    bad_labels = sorted(set(df.label) - set(CLASSES))
    if bad_labels: raise ValueError(f"Unexpected labels: {bad_labels}. Use exactly: {CLASSES}")
    missing_files = [p for p in df.path if not Path(p).is_file()]
    if missing_files: raise FileNotFoundError(f"{len(missing_files)} image paths do not exist. First: {missing_files[:5]}")
    if df.patient_id.astype(str).str.strip().eq("").any(): raise ValueError("Empty patient_id found.")
    mods = sorted(df.modality.astype(str).str.lower().unique())
    if len(mods) != 1:
        raise ValueError(
            f"Mixed modalities found: {mods}. Do NOT combine CT and X-ray in this single classifier. "
            "Curate one modality for all four classes or design separate modality-specific models.")
    class_counts = df.label.value_counts().reindex(CLASSES, fill_value=0)
    absent = class_counts[class_counts == 0].index.tolist()
    if absent: raise ValueError(f"Missing classes: {absent}")
    # Metadata audit: surface source/label standard combinations for manual verification.
    print("\nCLASS IMAGE COUNTS\n", class_counts)
    print("\nPATIENT COUNTS\n", df.groupby("label").patient_id.nunique().reindex(CLASSES))
    print("\nSOURCE / REFERENCE STANDARD\n", df.groupby(["label","source","reference_standard"]).size().to_string())
    print("\nMODALITY:", mods[0])
    print("Unique patients:", df.patient_id.nunique(), "| images:", len(df))
    return df

def group_split(df):
    sets = {
        name: df[df["split"] == name].copy().reset_index(drop=True)
        for name in ["train", "validation", "test"]
    }

    # Check that all patients belong to exactly one partition
    patient_splits = df.groupby("patient_id")["split"].nunique()
    if (patient_splits != 1).any():
        raise ValueError("A patient appears in multiple splits.")

    for name, part in sets.items():
        if part.empty:
            raise ValueError(f"{name} split is empty.")

        absent = set(CLASSES) - set(part["label"])
        if absent:
            raise ValueError(f"{name} split missing classes: {absent}")

        print(
            f"{name}: {part.patient_id.nunique()} patients, "
            f"{len(part)} images"
        )

    print("Patient leakage: NONE")
    return sets

def clahe_rgb(pil_img):
    arr = np.array(pil_img.convert("RGB"))
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)
    l,a,b = cv2.split(lab)
    cl = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8)).apply(l)
    return Image.fromarray(cv2.cvtColor(cv2.merge((cl,a,b)), cv2.COLOR_LAB2RGB))

class LungDataset(Dataset):
    def __init__(self, frame, train=False, size=224):
        self.frame = frame.reset_index(drop=True)
        self.train = train
        aug = [transforms.Resize((size,size))]
        if train:
            aug += [transforms.RandAugment(num_ops=1, magnitude=3)]
        aug += [transforms.ToTensor(),
                transforms.Normalize([0.485,0.456,0.406],[0.229,0.224,0.225])]
        self.tf = transforms.Compose(aug)
    def __len__(self): return len(self.frame)
    def __getitem__(self, i):
        row = self.frame.iloc[i]
        with Image.open(row.path) as im:
            im = clahe_rgb(im)
        x = self.tf(im)
        return x, CLASS_TO_IDX[row.label], row.path, str(row.patient_id)

def make_loaders(splits, size, batch):
    ds = {k:LungDataset(v, train=(k=="train"), size=size) for k,v in splits.items()}
    loaders = {k:DataLoader(v,batch_size=batch,shuffle=(k=="train"),
                            num_workers=0,pin_memory=torch.cuda.is_available())
               for k,v in ds.items()}
    return ds,loaders

def save_fig1(splits):
    counts = pd.DataFrame({k:v.label.value_counts().reindex(CLASSES,fill_value=0) for k,v in splits.items()})
    ax=counts.plot(kind="bar",figsize=(10,5))
    ax.set_title("Fig. 1. Medical Image Acquisition and Dataset Preparation")
    ax.set_xlabel("Disease category"); ax.set_ylabel("Number of images")
    plt.xticks(rotation=15); plt.tight_layout(); plt.savefig(RESULTS/"fig1_dataset_preparation.png",dpi=300); plt.close()

def save_fig2_fig3(sample_path, size):
    with Image.open(sample_path) as im: original=im.convert("RGB")
    enhanced=clahe_rgb(original)
    fig,ax=plt.subplots(1,2,figsize=(9,4))
    ax[0].imshow(original); ax[0].set_title("Original image")
    ax[1].imshow(enhanced); ax[1].set_title("CLAHE enhanced")
    for a in ax:a.axis("off")
    fig.suptitle("Fig. 2. Image Preprocessing Using CLAHE")
    fig.tight_layout(); fig.savefig(RESULTS/"fig2_clahe.png",dpi=300); plt.close(fig)
    aug=transforms.Compose([
        transforms.Resize((size,size)),
        transforms.RandAugment(num_ops=1, magnitude=3)
    ])
    fig,ax=plt.subplots(2,5,figsize=(15,7))
    axes=ax.flatten()
    axes[0].imshow(original.resize((size,size)))
    axes[0].set_title("Original")
    for i in range(1,10):
        axes[i].imshow(aug(enhanced))
        axes[i].set_title(f"RandAugment {i}")
    for a in axes:
        a.axis("off")
    fig.suptitle("Fig. 3. Data Augmentation Using RandAugment (N=1, M=3)")
    fig.tight_layout()
    fig.savefig(RESULTS/"fig3_randaugment.png",dpi=300)
    plt.close(fig)

def save_architecture_fig():
    labels=["Input image","CLAHE + resize","EfficientNet-B0\nfeature extractor","Global average\npooling","Dropout + 5-class\nlinear head","Softmax\nprobabilities"]
    fig,ax=plt.subplots(figsize=(13,2.8)); ax.axis("off")
    xs=np.linspace(.08,.92,len(labels))
    for i,(x,t) in enumerate(zip(xs,labels)):
        ax.text(x,.5,t,ha="center",va="center",fontsize=9,
                bbox=dict(boxstyle="round,pad=.6",fc="#e8f1fb",ec="#315b7d"))
        if i<len(labels)-1: ax.annotate("",xy=(xs[i+1]-.065,.5),xytext=(x+.065,.5),arrowprops=dict(arrowstyle="->"))
    ax.set_title("Fig. 4. Feature Extraction and Classification Using EfficientNet-B0")
    fig.tight_layout(); fig.savefig(RESULTS/"fig4_efficientnet_architecture.png",dpi=300); plt.close(fig)

def save_fig5(train_df):
    cnt=train_df.label.value_counts().reindex(CLASSES,fill_value=0)
    weights=len(train_df)/(len(CLASSES)*cnt.clip(lower=1))
    fig,ax=plt.subplots(1,2,figsize=(10,4))
    cnt.plot(kind="bar",ax=ax[0],title="Training class distribution")
    weights.plot(kind="bar",ax=ax[1],title="Inverse-frequency class weights")
    for a in ax:a.set_xlabel("Class"); a.tick_params(axis="x",rotation=20)
    fig.suptitle("Fig. 5. Class Imbalance Handling Using Weighted Cross-Entropy Loss")
    fig.tight_layout(); fig.savefig(RESULTS/"fig5_weighted_loss.png",dpi=300); plt.close(fig)
    return torch.tensor(weights.values,dtype=torch.float32)

def train_one_epoch(model,loader,criterion,opt,device):
    model.train(); total=0; loss_sum=0; correct=0
    for x,y,_,_ in tqdm(loader,leave=False):
        x,y=x.to(device),y.to(device); opt.zero_grad()
        out=model(x); loss=criterion(out,y); loss.backward(); opt.step()
        loss_sum += loss.item()*len(y); total += len(y); correct += (out.argmax(1)==y).sum().item()
    return loss_sum/total,correct/total

@torch.no_grad()
def evaluate_loss(model,loader,criterion,device):
    model.eval(); total=0; loss_sum=0; correct=0
    for x,y,_,_ in loader:
        x,y=x.to(device),y.to(device); out=model(x); loss=criterion(out,y)
        loss_sum += loss.item()*len(y); total += len(y); correct += (out.argmax(1)==y).sum().item()
    return loss_sum/total,correct/total

def gradcam(model, image_tensor, target_layer, class_idx, device):
    activations=[]; gradients=[]
    def fwd(m,inp,out): activations.append(out)
    def bwd(m,gin,gout): gradients.append(gout[0])
    h1=target_layer.register_forward_hook(fwd); h2=target_layer.register_full_backward_hook(bwd)
    model.zero_grad()
    logits=model(image_tensor.unsqueeze(0).to(device))
    logits[0,class_idx].backward()
    a=activations[0].detach(); g=gradients[0].detach()
    w=g.mean(dim=(2,3),keepdim=True)
    cam=torch.relu((w*a).sum(dim=1,keepdim=True))
    cam=torch.nn.functional.interpolate(cam,size=(image_tensor.shape[1],image_tensor.shape[2]),mode="bilinear",align_corners=False)
    cam=cam[0,0].cpu().numpy()
    cam=(cam-cam.min())/(cam.max()-cam.min()+1e-8)
    h1.remove();h2.remove()
    return cam

def save_gradcam(model, sample, device, size):
    row=sample.iloc[0]
    ds=LungDataset(sample.iloc[[0]],False,size)
    x,y,_,_=ds[0]
    layer=getattr(model,"conv_head",None)
    if layer is None:
        # timm EfficientNet-B0 normally exposes conv_head; fail rather than silently target an unrelated layer.
        raise RuntimeError("This timm EfficientNet-B0 does not expose model.conv_head; inspect model architecture.")
    model.eval()
    with torch.enable_grad(): cam=gradcam(model,x,layer,y,device)
    with Image.open(row.path) as im: im=clahe_rgb(im).resize((size,size))
    heat=cv2.applyColorMap(np.uint8(255*cam),cv2.COLORMAP_JET)
    heat=cv2.cvtColor(heat,cv2.COLOR_BGR2RGB)
    base=np.array(im)
    overlay=np.uint8(.55*base+.45*heat)
    fig,ax=plt.subplots(1,3,figsize=(10,3.5))
    ax[0].imshow(base);ax[0].set_title("Input")
    ax[1].imshow(cam,cmap="jet");ax[1].set_title("Grad-CAM")
    ax[2].imshow(overlay);ax[2].set_title(f"Overlay | label: {row.label}")
    for a in ax:a.axis("off")
    fig.suptitle("Fig. 6. Model Explainability Using Grad-CAM")
    fig.tight_layout();fig.savefig(RESULTS/"fig6_gradcam.png",dpi=300);plt.close(fig)

@torch.no_grad()
def predict(model,loader,device):
    model.eval(); ys=[]; probs=[]; paths=[]; pids=[]
    for x,y,p,patient in loader:
        out=model(x.to(device)); pr=torch.softmax(out,dim=1).cpu().numpy()
        ys.extend(y.numpy()); probs.extend(pr); paths.extend(list(p)); pids.extend(list(patient))
    return np.array(ys),np.array(probs),paths,pids

def main():
    ap=argparse.ArgumentParser()
    #ap.add_argument("--epochs",type=int,default=30)
    #ap.add_argument("--batch-size",type=int,default=16)
    ap.add_argument("--epochs",type=int,default=10)
    ap.add_argument("--batch-size",type=int,default=4)
    ap.add_argument("--image-size",type=int,default=224)
    ap.add_argument("--lr",type=float,default=1e-4)
    ap.add_argument("--audit-only",action="store_true")
    ap.add_argument("--resume", action="store_true")
    args=ap.parse_args()
    seed_everything(); RESULTS.mkdir(exist_ok=True); MODELS.mkdir(exist_ok=True)
    df=load_manifest()
    if args.audit_only: return
    splits=group_split(df)
    for k,v in splits.items():
        print(k, "images",len(v),"patients",v.patient_id.nunique(),"\n",v.label.value_counts().to_dict())
    # Verify no patient leakage and write split manifest for reproducibility.
    pd.concat([v.assign(split=k) for k,v in splits.items()]).to_csv(RESULTS/"split_manifest.csv",index=False)
    save_fig1(splits)
    save_fig2_fig3(splits["train"].iloc[0].path,args.image_size)
    save_architecture_fig()
    class_weights=save_fig5(splits["train"])
    datasets,loaders=make_loaders(splits,args.image_size,args.batch_size)
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("Device:",device)
    model=timm.create_model("efficientnet_b0",pretrained=True,num_classes=len(CLASSES)).to(device)
    if args.resume:
        checkpoint = torch.load(MODELS / "best_model.pth", map_location=device)
        model.load_state_dict(checkpoint["model_state"])
        print("Loaded saved model. Continuing training.")
    criterion=nn.CrossEntropyLoss(weight=class_weights.to(device))
    optimizer=torch.optim.AdamW(model.parameters(),lr=args.lr,weight_decay=1e-4)
    scheduler=torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer,mode="min",factor=.5,patience=3)
    #best=float("inf"); history=[]
    history = []
    best = float("inf")

    if args.resume:
        history_file = RESULTS / "training_history.csv"
        if history_file.exists():
            old_history = pd.read_csv(history_file)
            best = old_history["validation_loss"].min()
            history = old_history.to_dict("records")
    for epoch in range(1,args.epochs+1):
        tr_loss,tr_acc=train_one_epoch(model,loaders["train"],criterion,optimizer,device)
        va_loss,va_acc=evaluate_loss(model,loaders["validation"],criterion,device)
        scheduler.step(va_loss)
        history.append({"epoch":epoch,"train_loss":tr_loss,"train_accuracy":tr_acc,
                        "validation_loss":va_loss,"validation_accuracy":va_acc,
                        "learning_rate":optimizer.param_groups[0]["lr"]})
        print(f"Epoch {epoch}/{args.epochs}: train_loss={tr_loss:.4f} val_loss={va_loss:.4f} val_acc={va_acc:.4f}")
        pd.DataFrame(history).to_csv(RESULTS/"training_history.csv",index=False)
        if va_loss<best:
            best=va_loss
            torch.save({"model_state":model.state_dict(),"classes":CLASSES,
                        "image_size":args.image_size,"modality":df.modality.iloc[0]},
                       MODELS/"best_model.pth")
    hist=pd.DataFrame(history)
    fig,ax=plt.subplots(figsize=(8,5))
    ax.plot(hist.epoch,hist.train_loss,label="Training loss")
    ax.plot(hist.epoch,hist.validation_loss,label="Validation loss")
    ax.set_xlabel("Epoch");ax.set_ylabel("Loss");ax.legend();ax.set_title("Fig. 8. Training and Validation Loss")
    fig.tight_layout();fig.savefig(RESULTS/"fig8_training_validation_loss.png",dpi=300);plt.close(fig)
    ckpt=torch.load(MODELS/"best_model.pth",map_location=device)
    model.load_state_dict(ckpt["model_state"])
    y,probs,paths,pids=predict(model,loaders["test"],device)
    pred=probs.argmax(1)
    acc=accuracy_score(y,pred)
    p_macro,r_macro,f_macro,_=precision_recall_fscore_support(y,pred,average="macro",zero_division=0)
    p_weight,r_weight,f_weight,_=precision_recall_fscore_support(y,pred,average="weighted",zero_division=0)
    try:
        y_bin=label_binarize(y,classes=list(range(len(CLASSES))))
        auc=roc_auc_score(y_bin,probs,average="macro",multi_class="ovr")
    except ValueError:
        auc=np.nan
        print("Macro ROC-AUC undefined: test split lacks required class examples.")
    metrics=pd.DataFrame([
        ["Accuracy",acc],["Precision (macro)",p_macro],["Recall (macro)",r_macro],
        ["F1-Score (macro)",f_macro],["Macro F1-Score",f_macro],
        ["Precision (weighted)",p_weight],["Recall (weighted)",r_weight],
        ["F1-Score (weighted)",f_weight],["ROC-AUC (macro OVR)",auc]
    ],columns=["Evaluation Metric","Result"])
    metrics.to_csv(RESULTS/"performance_metrics.csv",index=False)
    report=classification_report(y,pred,labels=list(range(len(CLASSES))),target_names=CLASSES,
                                 output_dict=True,zero_division=0)
    pd.DataFrame(report).transpose().to_csv(RESULTS/"classification_report.csv")
    pd.DataFrame({"path":paths,"patient_id":pids,"true_label":[CLASSES[i] for i in y],
                  "predicted_label":[CLASSES[i] for i in pred],
                  **{f"prob_{c}":probs[:,i] for i,c in enumerate(CLASSES)}}).to_csv(
                      RESULTS/"test_predictions.csv",index=False)
    cm=confusion_matrix(y,pred,labels=list(range(len(CLASSES))))
    fig,ax=plt.subplots(figsize=(7,6));sns.heatmap(cm,annot=True,fmt="d",cmap="Blues",
        xticklabels=CLASSES,yticklabels=CLASSES,ax=ax)
    ax.set_xlabel("Predicted label");ax.set_ylabel("True label")
    ax.set_title("Fig. 9. Confusion Matrix (Independent Test Set)")
    plt.xticks(rotation=25,ha="right");plt.yticks(rotation=0);fig.tight_layout()
    fig.savefig(RESULTS/"fig9_confusion_matrix.png",dpi=300);plt.close(fig)
    # Classification report figure
    rep=pd.DataFrame(report).transpose().iloc[:len(CLASSES),:3]
    fig,ax=plt.subplots(figsize=(8,3.5));sns.heatmap(rep,annot=True,fmt=".3f",vmin=0,vmax=1,cmap="YlGnBu",ax=ax)
    ax.set_title("Fig. 10. Classification Report");fig.tight_layout()
    fig.savefig(RESULTS/"fig10_classification_report.png",dpi=300);plt.close(fig)
    # Fig. 7 actual prediction example
    fig,ax=plt.subplots(figsize=(8,4))
    ax.bar(CLASSES,probs[0]);ax.set_ylim(0,1);ax.set_ylabel("Predicted probability")
    ax.set_title(f"Fig. 7. Classification Output | True: {CLASSES[y[0]]} | Predicted: {CLASSES[pred[0]]}")
    plt.xticks(rotation=20);fig.tight_layout();fig.savefig(RESULTS/"fig7_classification_output.png",dpi=300);plt.close(fig)
    save_gradcam(model,splits["test"].iloc[[0]],device,args.image_size)
    print("\nFINAL TEST METRICS\n",metrics.to_string(index=False))
    print("\nCLASSIFICATION REPORT\n",classification_report(y,pred,target_names=CLASSES,zero_division=0))
    print("\nSaved results to:",RESULTS)
    print("Reminder: these are research metrics on this dataset, not a clinical diagnostic validation.")

if __name__=="__main__":
    main()
