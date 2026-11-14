"""
Grad-CAM 病灶定位 + 画框
========================
原理：
1. 加载 SigLIP2-B vision encoder
2. 把 sklearn LogisticRegression 的权重导成 PyTorch Linear
3. 对预测类别做反向传播，hook 最后一层 encoder 的 patch token
4. 梯度加权平均得到热力图 → 阈值化 → bbox
比LAB颜色阈值准很多，因为分类器已经学过病灶长什么样。

用法: python src/cam_detect.py
"""
import json
import os
from pathlib import Path
import cv2
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from torchvision import transforms

# OPMD 数据集根由环境变量 OPMD_ROOT 指定；模块根按脚本位置推导。
JZ = Path(os.environ.get("OPMD_ROOT", ""))
TRACK = Path(__file__).resolve().parent.parent
INDEX = JZ / "datasets" / "opmd" / "index.json"
DB = TRACK / "data" / "track_db.json"
OUT = TRACK / "outputs" / "cam_detection"
OUT.mkdir(parents=True, exist_ok=True)

MODEL_ID = "google/siglip2-base-patch16-384"
SIZE = 384
PATCH = 16  # patch16 → 384/16 = 24 patches per side
CLASS_NAMES = ["Normal", "OLK", "OLP", "OSF", "OCA"]
CLASS_COLORS = {
    "Normal": (0, 255, 0), "OLK": (0, 165, 255), "OLP": (255, 0, 255),
    "OSF": (0, 255, 255), "OCA": (0, 0, 255),
}

tf = transforms.Compose([
    transforms.Resize((SIZE, SIZE)),
    transforms.ToTensor(),
    transforms.Normalize([0.5]*3, [0.5]*3),
])


def build_model_and_head(device):
    """加载vision encoder + 重建PyTorch线性头（从sklearn权重）。"""
    from transformers import AutoModel
    model = AutoModel.from_pretrained(MODEL_ID, torch_dtype=torch.bfloat16)
    vision = model.vision_model.to(device).eval()

    # 重新提一次OPMD特征训LR（和annotate.py一致），拿到权重
    idx = json.load(open(INDEX, encoding="utf-8"))
    img_root = JZ / "datasets" / "opmd" / "raw" / "mouth_data"
    feats, labels = [], []
    with torch.no_grad():
        for real_i in idx["splits"]["train"] + idx["splits"]["val"]:
            it = idx["items"][real_i]
            img = Image.open(img_root / it["path"]).convert("RGB")
            x = tf(img).unsqueeze(0).to(device, dtype=torch.bfloat16)
            out = vision(pixel_values=x)
            f = out.pooler_output.float().cpu()
            feats.append(f); labels.append(int(it["label"]) - 1)
    X = torch.cat(feats).numpy(); y = np.array(labels)
    scaler = StandardScaler().fit(X)
    clf = LogisticRegression(max_iter=2000, C=1.0)
    clf.fit(scaler.transform(X), y)

    # 导成PyTorch Linear
    head = torch.nn.Linear(768, 5).to(device)
    head.weight.data = torch.tensor(clf.coef_, dtype=torch.float32).to(device)
    head.bias.data = torch.tensor(clf.intercept_, dtype=torch.float32).to(device)
    head.eval()
    return vision, head, scaler


def grad_cam(vision, head, img_tensor, device, target_class=None):
    """Linear-CAM：用head权重对patch token加权（不需要backward）。"""
    vision.eval()
    x = img_tensor.unsqueeze(0).to(device, dtype=torch.bfloat16)
    with torch.no_grad():
        out = vision(pixel_values=x)
        pooled = out.pooler_output.float()
        last = out.last_hidden_state.float()  # (1, 576, 768)
        logits = head(pooled)
        pred = logits.argmax(dim=1).item()
    if target_class is None:
        target_class = pred
    # head.weight[target_class] 是 (768,)，对每个patch加权
    w = head.weight[target_class].detach()  # (768,)
    cam_map = (last[0] @ w).cpu().numpy()  # (576,)
    cam_map = np.maximum(cam_map, 0)
    cam_map = cam_map.reshape(24, 24)
    cam_map = (cam_map - cam_map.min()) / (cam_map.max() - cam_map.min() + 1e-8)
    cam = cv2.resize(cam_map, (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
    return cam, pred


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("building model + head...")
    vision, head, scaler = build_model_and_head(device)

    db = json.load(open(DB, encoding="utf-8"))
    n_boxed = 0
    for p in db["patients"]:
        for l in p["lesions"]:
            for tp in l["timepoints"]:
                img_path = TRACK / tp["image_path"]
                img_bgr = cv2.imread(str(img_path))
                if img_bgr is None:
                    continue
                ann = tp.get("annotation", {})
                cls = ann.get("pred_class_name", "?")
                risk = ann.get("risk_prob", 0)
                color = CLASS_COLORS.get(cls, (255, 255, 255))

                img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
                pil = Image.fromarray(img_rgb)
                x = tf(pil)

                cam, pred = grad_cam(vision, head, x, device)
                # 热力图叠加
                heat = cv2.applyColorMap((cam * 255).astype(np.uint8), cv2.COLORMAP_JET)
                heat = cv2.resize(heat, (img_bgr.shape[1], img_bgr.shape[0]))
                overlay = cv2.addWeighted(img_bgr, 0.6, heat, 0.4, 0)

                # 高风险图：找cam最热点画bbox
                if risk >= 0.5:
                    cam_big = cv2.resize(cam, (img_bgr.shape[1], img_bgr.shape[0]))
                    thresh = float(np.percentile(cam_big, 80))
                    ys, xs = np.where(cam_big > thresh)
                    if len(xs) > 50:
                        x1, x2 = int(xs.min()), int(xs.max())
                        y1, y2 = int(ys.min()), int(ys.max())
                        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 3)
                        n_boxed += 1

                cv2.putText(overlay, f"{cls} risk={risk:.2f}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                stem = Path(tp["image_path"]).stem
                cv2.imwrite(str(OUT / f"{stem}.jpg"), overlay)

    print(f"boxed: {n_boxed}, -> {OUT}")


if __name__ == "__main__":
    main()
