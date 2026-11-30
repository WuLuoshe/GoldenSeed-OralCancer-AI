# -*- coding: utf-8 -*-
"""训练入口：合成数据 → 特征 → 融合模型 → 测试集评估 → 产物落盘。

用法（在 modules/screening 目录下）：
    ..\\..\\.venv-04\\Scripts\\python.exe -m fusion.train
    ..\\..\\.venv-04\\Scripts\\python.exe -m fusion.train --config fusion/config.yaml --out fusion/artifacts

产物（默认 fusion/artifacts/）：
    model.pkl             融合模型
    metrics.json          测试集指标（融合 / 仅影像 / 仅症状 三组）
    confusion_matrix.png  融合模型混淆矩阵
    sample_images.png     合成样例展示（每类 2 张）
    dataset_manifest.json 数据种子、规模与类别说明
"""

import argparse
import json
import os
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             recall_score, roc_auc_score)

from . import data_sim, features
from .model import CLASSES, RISK_CLASSES, FusionModel, risk_prob

HERE = os.path.dirname(os.path.abspath(__file__))


def _matrices(dataset: list):
    X_img = np.stack([features.image_features(d["image"]) for d in dataset])
    X_sym = np.stack([features.symptom_features(d["payload"]) for d in dataset])
    y = np.array([CLASSES.index(d["label"]) for d in dataset])
    return X_img, X_sym, y


def _metrics(probs: np.ndarray, y: np.ndarray) -> dict:
    pred = probs.argmax(axis=1)
    risk = risk_prob(probs)
    risk_y = np.array([1 if CLASSES[i] in RISK_CLASSES else 0 for i in y])

    out = {
        "acc5": float(accuracy_score(y, pred)),
        "macro_f1_5": float(f1_score(y, pred, average="macro", labels=list(range(5)),
                                     zero_division=0)),
        "per_class_recall": {c: float(r) for c, r in zip(
            CLASSES, recall_score(y, pred, average=None, labels=list(range(5)), zero_division=0))},
    }
    if len(np.unique(risk_y)) > 1:
        out["risk_auroc"] = float(roc_auc_score(risk_y, risk))
        pred_risk = (risk >= 0.5).astype(int)
        tp = int(((pred_risk == 1) & (risk_y == 1)).sum())
        tn = int(((pred_risk == 0) & (risk_y == 0)).sum())
        fn = int(((pred_risk == 0) & (risk_y == 1)).sum())
        fp = int(((pred_risk == 1) & (risk_y == 0)).sum())
        out["risk_sens"] = tp / (tp + fn) if tp + fn else None
        out["risk_spec"] = tn / (tn + fp) if tn + fp else None
    else:
        out.update({"risk_auroc": None, "risk_sens": None, "risk_spec": None})
    return out


def _plot_confusion(cm: np.ndarray, path: str) -> None:
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(5))
    ax.set_xticklabels(CLASSES, rotation=45, ha="right")
    ax.set_yticks(range(5))
    ax.set_yticklabels(CLASSES)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    for i in range(5):
        for j in range(5):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.colorbar(im)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_samples(dataset: list, path: str) -> None:
    fig, axes = plt.subplots(2, 5, figsize=(13, 5.6))
    for c_idx, cls in enumerate(CLASSES):
        samples = [d for d in dataset if d["label"] == cls][:2]
        for r_idx in range(2):
            ax = axes[r_idx][c_idx]
            ax.imshow(samples[r_idx]["image"])
            ax.set_title(cls if r_idx == 0 else "")
            ax.axis("off")
    fig.suptitle("Synthetic samples (simulated, NOT clinical data)", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def train_model(cfg: dict, out_dir: str) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    syn = cfg.get("data", {}).get("synthetic", {})
    seed = int(syn.get("seed", 42))
    per_class = syn.get("per_class", {"train": 400, "val": 100, "test": 100})

    dataset = data_sim.make_dataset(seed, per_class)
    splits = {name: [d for d in dataset if d["split"] == name] for name in per_class}
    mats = {k: _matrices(v) for k, v in splits.items()}

    X_img = {k: v[0] for k, v in mats.items()}
    X_sym = {k: v[1] for k, v in mats.items()}
    y = {k: v[2] for k, v in mats.items()}

    model = FusionModel.fit(X_img["train"], X_sym["train"], y["train"], meta={
        "data": {"type": "synthetic_simulated", "seed": seed, "per_class": per_class,
                 "counts": {k: len(v) for k, v in splits.items()}},
        "feature": {"image": "statistical_baseline_v1", "symptom": "structured_codes_v1"},
    })

    # 验证集只用于温度缩放校准（不参与任何模型选择），因此测试集指标仍属“未见过”的评估
    temperature = model.calibrate(X_img["val"], X_sym["val"], y["val"])

    probs_fusion = model.predict_proba(X_img["test"], X_sym["test"])
    probs_img = model.predict_proba_image_only(X_img["test"])
    probs_sym = model.predict_proba_symptom_only(X_sym["test"])

    fusion_m = _metrics(probs_fusion, y["test"])
    fusion_m["confusion_matrix"] = confusion_matrix(y["test"], probs_fusion.argmax(1),
                                                    labels=list(range(5))).tolist()

    metrics = {
        "version": model.meta["version"],
        "trained_at": model.meta["trained_at"],
        "data": model.meta["data"],
        "features": {"image_dim": model.meta["img_dim"], "symptom_dim": model.meta["sym_dim"]},
        "n_test": int(len(y["test"])),
        "calibration": {"method": "temperature_scaling", "temperature": round(temperature, 4),
                        "fit_on": "val"},
        "test": {
            "fusion": fusion_m,
            "image_only": _metrics(probs_img, y["test"]),
            "symptom_only": _metrics(probs_sym, y["test"]),
        },
    }

    model.save(os.path.join(out_dir, "model.pkl"))
    with open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "dataset_manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"type": "synthetic_simulated", "seed": seed, "classes": CLASSES,
                   "per_class": per_class,
                   "counts": {k: len(v) for k, v in splits.items()},
                   "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "license_note": "程序生成，不含第三方影像或患者数据；仅用于流程验证"},
                  f, ensure_ascii=False, indent=2)

    _plot_confusion(np.asarray(fusion_m["confusion_matrix"]),
                    os.path.join(out_dir, "confusion_matrix.png"))
    _plot_samples(splits["train"], os.path.join(out_dir, "sample_images.png"))

    print(f"[data] train={len(splits['train'])} val={len(splits['val'])} test={len(splits['test'])}  "
          f"classes={len(CLASSES)}  seed={seed}")
    print(f"[calib] temperature={temperature:.3f}（验证集拟合，仅校正概率尺度）")
    for name in ("fusion", "image_only", "symptom_only"):
        m = metrics["test"][name]
        auroc = "null" if m["risk_auroc"] is None else f"{m['risk_auroc']:.4f}"
        print(f"[test:{name:11s}] acc5={m['acc5']:.4f}  macro_f1={m['macro_f1_5']:.4f}  "
              f"risk_auroc={auroc}")
    print(f"[out] {out_dir}")
    return metrics


def main() -> None:
    ap = argparse.ArgumentParser(description="融合模型训练与评估（合成样例）")
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("--out", default=None, help="产物目录（默认 fusion/artifacts）")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    out_dir = args.out or os.path.join(HERE, "artifacts")
    train_model(cfg, out_dir)


if __name__ == "__main__":
    main()
