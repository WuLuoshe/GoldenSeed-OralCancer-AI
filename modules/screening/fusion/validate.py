# -*- coding: utf-8 -*-
"""交叉验证与鲁棒性下界（合成数据）。

回答两个评审必问的问题：
1. 单次 400/100/100 切分的指标波动有多大？—— 5 折交叉验证给出均值 ± 标准差与 95% 置信区间。
2. 采集质量下降时会掉多少？—— 扫描「影像特征噪声 10/25/50% × 症状字段缺失 10/30/50%」九种条件。

用法（在 modules/screening 目录下）：
    ..\\..\\.venv-04\\Scripts\\python.exe -m fusion.validate
    ..\\..\\.venv-04\\Scripts\\python.exe -m fusion.validate --folds 5 --per-class 600

产物（默认 fusion/artifacts/）：
    validation.json        交叉验证汇总 + 鲁棒性扫描结果
    cv_box.png             三种特征组合的折间 acc5 分布
    robustness_curve.png   acc5 随症状缺失率变化的曲线（每条曲线一个影像噪声档）

注意：数据仍为程序生成，指标只能说明流程与代码正确，不能代表真实临床性能。
"""

import argparse
import json
import os
import random
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from scipy import stats
from sklearn.model_selection import StratifiedKFold, train_test_split

from . import data_sim, features
from .model import CLASSES, FusionModel
from .train import _metrics

HERE = os.path.dirname(os.path.abspath(__file__))
POOL = "pool"
SETS = ("fusion", "image_only", "symptom_only")
SCALARS = ("acc5", "macro_f1_5", "risk_auroc")
# 鲁棒性实验中随机清空的字段：均为非阻断、但有临床意义的可选项
MISSING_FIELDS = ("smoking", "alcohol", "betel_quid", "burning_sensation",
                  "mucosal_striae", "pain_nrs", "mouth_opening_mm", "lymph_node")
IMG_NOISE_LEVELS = (0.10, 0.25, 0.50)
MISSING_RATES = (0.10, 0.30, 0.50)


def _matrices(dataset: list):
    X_img = np.stack([features.image_features(d["image"]) for d in dataset])
    X_sym = np.stack([features.symptom_features(d["payload"]) for d in dataset])
    y = np.array([CLASSES.index(d["label"]) for d in dataset])
    return X_img, X_sym, y


def _summarize(values: list) -> dict:
    a = np.asarray(values, dtype=float)
    k = len(a)
    half = 0.0
    if k > 1:
        half = float(stats.t.ppf(0.975, k - 1) * a.std(ddof=1) / np.sqrt(k))
    return {"mean": round(float(a.mean()), 4), "std": round(float(a.std(ddof=1)) if k > 1 else 0.0, 4),
            "ci95_half": round(half, 4), "folds": [round(float(v), 4) for v in a]}


def _blank_payload(payload: dict, rng: random.Random, rate: float) -> dict:
    p = dict(payload)
    for k in MISSING_FIELDS:
        if rng.random() < rate:
            p[k] = None
    return p


def cross_validate(cfg: dict, folds: int = 5, per_class: int = 600) -> dict:
    """k 折交叉验证：每折独立训练，汇总三种特征组合的折间分布。"""
    base_seed = int(cfg.get("data", {}).get("synthetic", {}).get("seed", 42))
    seed = base_seed + 101  # 与训练集种子分开，避免复用同一批样本
    dataset = data_sim.make_dataset(seed, {POOL: per_class})
    X_img, X_sym, y = _matrices(dataset)

    skf = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    raw = {s: {k: [] for k in SCALARS} for s in SETS}
    for tr, te in skf.split(X_img, y):
        m = FusionModel.fit(X_img[tr], X_sym[tr], y[tr],
                            meta={"data": {"type": "synthetic_simulated", "cv": folds}})
        probs = {
            "fusion": m.predict_proba(X_img[te], X_sym[te]),
            "image_only": m.predict_proba_image_only(X_img[te]),
            "symptom_only": m.predict_proba_symptom_only(X_sym[te]),
        }
        for name, p in probs.items():
            met = _metrics(p, y[te])
            for k in SCALARS:
                if met.get(k) is not None:
                    raw[name][k].append(met[k])

    return {"folds": folds, "per_class": per_class, "n_total": int(len(y)),
            "seed": seed,
            "results": {s: {k: _summarize(v) for k, v in d.items()} for s, d in raw.items()}}


def robustness(cfg: dict, per_class: int = 600) -> dict:
    """固定 80/20 切分，扫描「影像特征噪声 × 症状字段缺失率」两个维度。

    只训练一次模型，其余条件都在测试侧改写输入，因此扫描成本主要在数据生成。
    """
    base_seed = int(cfg.get("data", {}).get("synthetic", {}).get("seed", 42))
    seed = base_seed + 202
    dataset = data_sim.make_dataset(seed, {POOL: per_class})
    X_img, X_sym, y = _matrices(dataset)

    idx = np.arange(len(y))
    tr, te = train_test_split(idx, test_size=0.2, random_state=seed, stratify=y)
    model = FusionModel.fit(X_img[tr], X_sym[tr], y[tr],
                            meta={"data": {"type": "synthetic_simulated", "robustness": True}})

    rng = np.random.default_rng(seed)
    img_std = X_img[tr].std(axis=0)

    # 症状缺失要回到原始 payload 重建向量（缺失位在特征层是独立占位，不能事后清零）
    X_sym_by_rate = {}
    for rate in MISSING_RATES:
        rand = random.Random(f"{seed}-{rate}")
        payloads = [_blank_payload(dataset[i]["payload"], rand, rate) for i in te]
        X_sym_by_rate[rate] = np.stack([features.symptom_features(p) for p in payloads])

    baseline = _metrics(model.predict_proba(X_img[te], X_sym[te]), y[te])
    grid = []
    for noise in IMG_NOISE_LEVELS:
        Xi = X_img[te] + rng.normal(0.0, noise * img_std, size=X_img[te].shape)
        for rate in (0.0,) + MISSING_RATES:
            Xs = X_sym[te] if rate == 0.0 else X_sym_by_rate[rate]
            met = _metrics(model.predict_proba(Xi, Xs), y[te])
            grid.append({"image_noise": noise, "missing_rate": rate,
                         "acc5": round(met["acc5"], 4),
                         "macro_f1_5": round(met["macro_f1_5"], 4),
                         "risk_auroc": None if met["risk_auroc"] is None else round(met["risk_auroc"], 4),
                         "acc5_delta": round(met["acc5"] - baseline["acc5"], 4)})
    return {"n_test": int(len(te)), "seed": seed, "n_train": int(len(tr)),
            "noise": {"image_feature_sigma": "k × 训练集各维标准差（k 见 grid.image_noise）",
                      "missing_fields": list(MISSING_FIELDS)},
            "baseline": {k: (None if baseline[k] is None else round(baseline[k], 4))
                         for k in ("acc5", "macro_f1_5", "risk_auroc", "risk_sens", "risk_spec")},
            "grid": grid}


def _plot_cv(cv: dict, path: str) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    data = [cv["results"][s]["acc5"]["folds"] for s in SETS]
    ax.boxplot(data, tick_labels=[s.replace("_", " ") for s in SETS], widths=0.5)
    ax.set_ylabel("acc5")
    ax.set_title(f"{cv['folds']}-fold CV, n={cv['n_total']} (synthetic)")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_robust(rb: dict, path: str) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    for noise in IMG_NOISE_LEVELS:
        pts = [g for g in rb["grid"] if g["image_noise"] == noise]
        ax.plot([g["missing_rate"] for g in pts], [g["acc5"] for g in pts],
                marker="o", label=f"image noise {int(noise * 100)}%")
    ax.axhline(rb["baseline"]["acc5"], ls="--", lw=1, color="gray", label="baseline")
    ax.set_xlabel("missing symptom fields rate")
    ax.set_ylabel("acc5")
    ax.set_title("Robustness sweep (synthetic, fixed split)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(cfg: dict, out_dir: str, folds: int = 5, per_class: int = 600) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    cv = cross_validate(cfg, folds=folds, per_class=per_class)
    rb = robustness(cfg, per_class=per_class)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_type": "synthetic_simulated",
        "note": "合成数据仅验证流程正确性，指标不代表真实临床性能。",
        "cv": cv,
        "robustness": rb,
    }
    with open(os.path.join(out_dir, "validation.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    _plot_cv(cv, os.path.join(out_dir, "cv_box.png"))
    _plot_robust(rb, os.path.join(out_dir, "robustness_curve.png"))

    print(f"[cv] {folds} 折 × 每类 {per_class} 例，合计 {cv['n_total']} 例（seed={cv['seed']}）")
    for s in SETS:
        r = cv["results"][s]
        print(f"[cv:{s:12s}] acc5={r['acc5']['mean']:.4f}±{r['acc5']['std']:.4f}"
              f" (95%CI ±{r['acc5']['ci95_half']:.4f})  "
              f"macro_f1={r['macro_f1_5']['mean']:.4f}±{r['macro_f1_5']['std']:.4f}")
    base = rb["baseline"]["acc5"]
    print(f"[robust] 基线 acc5={base:.4f}（n_test={rb['n_test']}）")
    for g in rb["grid"]:
        print(f"[robust] noise={g['image_noise']:.2f} missing={g['missing_rate']:.2f} "
              f"acc5={g['acc5']:.4f} delta={g['acc5_delta']:+.4f}")
    print(f"[out] {os.path.join(out_dir, 'validation.json')}")
    return payload


def main() -> None:
    ap = argparse.ArgumentParser(description="交叉验证与鲁棒性评估（合成数据）")
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("--out", default=None, help="产物目录（默认 fusion/artifacts）")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--per-class", type=int, default=600)
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    run(cfg, args.out or os.path.join(HERE, "artifacts"), folds=args.folds,
        per_class=args.per_class)


if __name__ == "__main__":
    main()
