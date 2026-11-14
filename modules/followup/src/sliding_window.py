"""
Patch滑动窗口病灶定位
=====================
原理：
1. 原图resize到384×384
2. 用128×128窗口、stride=32滑动，得到9×9=81个局部crop
3. 每个crop单独过SigLIP2分类器，得到risk_prob
4. 把81个概率填回9×9网格，插值到原图大小
5. 高风险区域热力图 + bbox

比CAM准：每个窗口是独立的局部图像，分类器真的"看到"局部病灶。
"""
import json
import os
from pathlib import Path
import cv2
import numpy as np
import torch
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from torchvision import transforms

# OPMD 数据集根由环境变量 OPMD_ROOT 指定；模块根按脚本位置推导。
JZ = Path(os.environ.get("OPMD_ROOT", ""))
TRACK = Path(__file__).resolve().parent.parent
INDEX = JZ / "datasets" / "opmd" / "index.json"
DB = TRACK / "data" / "track_db.json"
OUT = TRACK / "outputs" / "sliding_window"
OUT.mkdir(parents=True, exist_ok=True)

MODEL_ID = "google/siglip2-base-patch16-384"
SIZE = 384
WINDOW = 128
STRIDE = 32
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


def build_head(device):
    """重建PyTorch LR头（和annotate.py一致）。"""
    from transformers import AutoModel
    model = AutoModel.from_pretrained(MODEL_ID, torch_dtype=torch.bfloat16)
    vision = model.vision_model.to(device).eval()
    idx = json.load(open(INDEX, encoding="utf-8"))
    img_root = JZ / "datasets" / "opmd" / "raw" / "mouth_data"
    feats, labels = [], []
    with torch.no_grad():
        for real_i in idx["splits"]["train"] + idx["splits"]["val"]:
            it = idx["items"][real_i]
            img = Image.open(img_root / it["path"]).convert("RGB")
            x = tf(img).unsqueeze(0).to(device, dtype=torch.bfloat16)
            out = vision(pixel_values=x)
            feats.append(out.pooler_output.float().cpu())
            labels.append(int(it["label"]) - 1)
    X = torch.cat(feats).numpy(); y = np.array(labels)
    scaler = StandardScaler().fit(X)
    clf = LogisticRegression(max_iter=2000, C=1.0)
    clf.fit(scaler.transform(X), y)
    head = torch.nn.Linear(768, 5).to(device)
    head.weight.data = torch.tensor(clf.coef_, dtype=torch.float32).to(device)
    head.bias.data = torch.tensor(clf.intercept_, dtype=torch.float32).to(device)
    head.eval()
    return vision, head


@torch.no_grad()
def sliding_risk_map(vision, head, pil_img, device):
    """返回 (risk_map[H,W] float32 0..1, pred_class int)。"""
    # 先整图分类
    x_full = tf(pil_img).unsqueeze(0).to(device, dtype=torch.bfloat16)
    out = vision(pixel_values=x_full)
    logits = head(out.pooler_output.float())
    pred = logits.argmax(dim=1).item()

    # 滑动窗口
    img = np.array(pil_img.resize((SIZE, SIZE)))  # RGB 384x384
    positions = []
    crops = []
    for y in range(0, SIZE - WINDOW + 1, STRIDE):
        for x in range(0, SIZE - WINDOW + 1, STRIDE):
            crop = img[y:y+WINDOW, x:x+WINDOW]
            crops.append(Image.fromarray(crop))
            positions.append((x, y))
    # batch forward
    xs = torch.stack([tf(c) for c in crops]).to(device, dtype=torch.bfloat16)
    feats = []
    for i in range(0, len(xs), 32):
        o = vision(pixel_values=xs[i:i+32])
        feats.append(o.pooler_output.float())
    feats = torch.cat(feats)
    logits = head(feats)
    probs = torch.softmax(logits, dim=1).cpu().numpy()
    risk = 1.0 - probs[:, 0]  # 非Normal概率

    # 填回网格
    n = (SIZE - WINDOW) // STRIDE + 1
    grid = np.zeros((n, n), dtype=np.float32)
    for i, (px, py) in enumerate(positions):
        gx = px // STRIDE
        gy = py // STRIDE
        grid[gy, gx] = risk[i]
    risk_map = cv2.resize(grid, (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)
    return risk_map, pred


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("building model + head...")
    vision, head = build_head(device)

    db = json.load(open(DB, encoding="utf-8"))
    n_boxed = 0
    for p in db["patients"]:
        for l in p["lesions"]:
            for tp in l["timepoints"]:
                img_bgr = cv2.imread(str(TRACK / tp["image_path"]))
                if img_bgr is None:
                    continue
                ann = tp.get("annotation", {})
                cls = ann.get("pred_class_name", "?")
                risk_overall = ann.get("risk_prob", 0)
                color = CLASS_COLORS.get(cls, (255, 255, 255))

                pil = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
                rmap, pred = sliding_risk_map(vision, head, pil, device)

                # 热力图叠加
                heat = cv2.applyColorMap((rmap * 255).astype(np.uint8), cv2.COLORMAP_JET)
                heat = cv2.resize(heat, (img_bgr.shape[1], img_bgr.shape[0]))
                overlay = cv2.addWeighted(img_bgr, 0.55, heat, 0.45, 0)

                # 高风险图：找risk>0.7的区域画bbox
                if risk_overall >= 0.5:
                    rmap_big = cv2.resize(rmap, (img_bgr.shape[1], img_bgr.shape[0]))
                    ys, xs = np.where(rmap_big > 0.7)
                    if len(xs) > 20:
                        x1, x2 = int(xs.min()), int(xs.max())
                        y1, y2 = int(ys.min()), int(ys.max())
                        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 3)
                        n_boxed += 1

                cv2.putText(overlay, f"{cls} risk={risk_overall:.2f}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                stem = Path(tp["image_path"]).stem
                cv2.imwrite(str(OUT / f"{stem}.jpg"), overlay)

    print(f"boxed: {n_boxed}, -> {OUT}")


if __name__ == "__main__":
    main()
