"""
pCR 表格模型基线（训练 + 独立评测）。

用法:
  python src/tabular_baseline.py --data data/breast_cases.json --model lr --seed 0
  python src/tabular_baseline.py --data data/breast_cases.json --model hgb --seed 0

数据就绪前可编译通过；接入数据后直接出指标。
划分：优先读记录自带 split 字段（train/val/test），否则按 seed 随机 80/20。
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

from datasets import load_records, build_dataset
from models import get_model
from common import compute_metrics, save_run

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs" / "02"


def _split(records, ids, seed, val_size):
    """优先自带 split 字段，否则随机划分。返回 train/val 下标。"""
    splits = [str(r.get("split", "")).lower() for r in records]
    if any(s in ("train", "val", "test") for s in splits):
        tr = [i for i, s in enumerate(splits) if s == "train"]
        va = [i for i, s in enumerate(splits) if s in ("val", "test")]
        return tr, va
    idx = np.arange(len(ids))
    tr, va = train_test_split(idx, test_size=val_size, random_state=seed, stratify=None)
    return tr.tolist(), va.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="病例 json/csv 路径")
    ap.add_argument("--model", default="lr", choices=["lr", "hgb", "lightgbm", "xgboost"])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--val-size", type=float, default=0.2)
    args = ap.parse_args()

    records = load_records(args.data)
    X, y, ids, feature_names, dropped = build_dataset(records)
    print(f"有效样本={len(y)}  剔除={len(dropped)}  特征数={len(feature_names)}")
    for d in dropped:
        print(f"  [drop] {d['patient_id']}: {d['reason']}")

    if len(y) < 10:
        print("样本过少，不足以训练评测。")
        return

    tr, va = _split(records, ids, args.seed, args.val_size)
    Xtr, ytr = X[tr], y[tr]
    Xva, yva, idva = X[va], y[va], [ids[i] for i in va]

    device_model = get_model(args.model, args.seed)
    t0 = time.time()
    device_model.fit(Xtr, ytr)
    train_minutes = (time.time() - t0) / 60

    prob = device_model.predict_proba(Xva)[:, 1]
    metrics, _ = compute_metrics(yva, prob)

    date = datetime.now().strftime("%Y%m%d_%H%M")
    run_dir = RUNS / args.model / f"seed{args.seed}_{date}"
    config = {
        "model": args.model, "task": "pcr_binary", "seed": args.seed,
        "n_train": len(tr), "n_val": len(va), "n_features": len(feature_names),
        "train_minutes": round(train_minutes, 2),
    }
    save_run(run_dir, config, metrics, yva, prob, idva,
             model=device_model, feature_names=feature_names)

    print(f"\n[{args.model} seed={args.seed}] "
          f"AUROC={metrics['auroc']:.4f} F1={metrics['f1']:.4f} "
          f"sens={metrics['sensitivity_pcr']:.4f} spec={metrics['specificity_nonpcr']:.4f}")


if __name__ == "__main__":
    main()
