"""
SigLIP2-B 自动标注初筛
======================
流程：
1. 加载 SigLIP2-B vision backbone（HF缓存，bf16）
2. 在 OPMD train+val 上提冻结特征
3. 训 sklearn LogisticRegression（5类 + risk二分类）
4. 对追踪模块的 281 张模拟图预测，写回 track_db.json
5. 输出 outputs/annotation/annotation_report.json

注意：partial fine-tune 的权重之前没保存（bug），这里用冻结特征+LR头做初筛baseline。
     后续重训 partial 并保存 state_dict 后替换本脚本的分类头即可。
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, Dataset
import torchvision.transforms as T

# --- 路径 ---
# OPMD 数据集根（1号数据交付）由环境变量 OPMD_ROOT 指定；模块根按脚本位置推导。
JZ = Path(os.environ.get("OPMD_ROOT", ""))
TRACK = Path(__file__).resolve().parent.parent
INDEX = JZ / "datasets" / "opmd" / "index.json"
DB = TRACK / "data" / "track_db.json"
OUT = TRACK / "outputs" / "annotation"
OUT.mkdir(parents=True, exist_ok=True)

MODEL_ID = "google/siglip2-base-patch16-384"
SIZE = 384
CLASS_NAMES = ["Normal", "OLK", "OLP", "OSF", "OCA"]
NORM_MEAN = [0.5, 0.5, 0.5]
NORM_STD = [0.5, 0.5, 0.5]

tf = T.Compose([
    T.Resize((SIZE, SIZE)),
    T.ToTensor(),
    T.Normalize(NORM_MEAN, NORM_STD),
])


class OPMDFeatDS(Dataset):
    """OPMD 训练/验证集，用于提特征训LR头。"""
    def __init__(self, split_indices):
        idx = json.load(open(INDEX, encoding="utf-8"))
        self.items = idx["items"]
        self.indices = split_indices
        self.img_root = JZ / "datasets" / "opmd" / "raw" / "mouth_data"

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, i):
        it = self.items[self.indices[i]]
        img = Image.open(self.img_root / it["path"]).convert("RGB")
        label = int(it["label"]) - 1  # 1..5 -> 0..4
        return tf(img), label


class TrackDS(Dataset):
    """追踪模块待标注图。"""
    def __init__(self):
        db = json.load(open(DB, encoding="utf-8"))
        self.paths = []
        for p in db["patients"]:
            for l in p["lesions"]:
                for tp in l["timepoints"]:
                    self.paths.append(tp["image_path"])

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, i):
        img = Image.open(TRACK / self.paths[i]).convert("RGB")
        return tf(img), self.paths[i]


@torch.no_grad()
def extract(loader, device):
    from transformers import AutoModel
    model = AutoModel.from_pretrained(MODEL_ID, torch_dtype=torch.bfloat16)
    vision = model.vision_model.to(device).eval()
    feats, labels, paths = [], [], []
    for batch in loader:
        x, meta = batch[0].to(device, dtype=torch.bfloat16), batch[1]
        with torch.autocast("cuda", dtype=torch.bfloat16):
            out = vision(pixel_values=x)
            if out.pooler_output is not None:
                f = out.pooler_output
            elif out.image_embeds is not None:
                f = out.image_embeds
            else:
                f = out.last_hidden_state.mean(dim=1)
        feats.append(f.float().cpu())
        if torch.is_tensor(meta):
            labels.extend(meta.tolist())
        else:
            paths.extend(list(meta))
    return torch.cat(feats).numpy(), (np.array(labels) if labels else None), (paths if paths else None)


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    t0 = time.time()

    # 1. 提 OPMD 训练特征
    idx = json.load(open(INDEX, encoding="utf-8"))
    train_idx = idx["splits"]["train"] + idx["splits"]["val"]  # train+val训LR（test留评）
    train_ds = OPMDFeatDS(train_idx)
    train_ld = DataLoader(train_ds, batch_size=32, shuffle=False, num_workers=4)
    print(f"[1/3] extracting OPMD features from {len(train_ds)} images...")
    X_train, y_train, _ = extract(train_ld, device)
    print(f"  feat shape: {X_train.shape}")

    # 2. 训 LR 头
    print("[2/3] training LogisticRegression head...")
    scaler = StandardScaler().fit(X_train)
    Xs = scaler.transform(X_train)
    clf5 = LogisticRegression(max_iter=2000, C=1.0, multi_class="multinomial")
    clf5.fit(Xs, y_train)
    risk_y = (y_train >= 1).astype(int)
    clf_risk = LogisticRegression(max_iter=2000, C=1.0)
    clf_risk.fit(Xs, risk_y)
    train_acc = clf5.score(Xs, y_train)
    print(f"  train acc (in-distribution): {train_acc:.4f}")

    # 3. 提 track 特征并预测
    print(f"[3/3] annotating followup-track images...")
    track_ds = TrackDS()
    track_ld = DataLoader(track_ds, batch_size=32, shuffle=False, num_workers=4)
    X_track, _, paths = extract(track_ld, device)
    Xs_track = scaler.transform(X_track)
    proba5 = clf5.predict_proba(Xs_track)
    proba_risk = clf_risk.predict_proba(Xs_track)[:, 1]
    pred5 = proba5.argmax(1)

    # 写回 DB
    db = json.load(open(DB, encoding="utf-8"))
    pred_map = {}
    for i, p in enumerate(paths):
        pred_map[p] = {
            "pred_class": int(pred5[i]),
            "pred_class_name": CLASS_NAMES[pred5[i]],
            "pred_probs": {CLASS_NAMES[k]: round(float(proba5[i, k]), 4) for k in range(5)},
            "risk_prob": round(float(proba_risk[i]), 4),
        }
    for p in db["patients"]:
        for l in p["lesions"]:
            for tp in l["timepoints"]:
                if tp["image_path"] in pred_map:
                    tp["annotation"] = pred_map[tp["image_path"]]

    json.dump(db, open(DB, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # 汇总
    cls_dist = {}
    for v in pred_map.values():
        cls_dist[v["pred_class_name"]] = cls_dist.get(v["pred_class_name"], 0) + 1
    high_risk = sum(1 for v in pred_map.values() if v["risk_prob"] >= 0.5)
    report = {
        "model": MODEL_ID,
        "head": "LogisticRegression on frozen SigLIP2-B features",
        "train_acc_indist": round(float(train_acc), 4),
        "n_track_images": len(pred_map),
        "class_distribution": cls_dist,
        "high_risk_count(risk>=0.5)": high_risk,
        "minutes": round((time.time() - t0) / 60, 2),
    }
    json.dump(report, open(OUT / "annotation_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
