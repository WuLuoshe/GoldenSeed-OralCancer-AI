"""Retrain the breast triage logistic baseline on a local public cohort.

Cohort format (JSONL, one record per line)::

    {"age": 52, "risk_factors": {"family_history_breast_cancer": true},
     "lesion": {"shape": "irregular", "margin": "spiculated", "birads": "5"},
     "receptors": {"her2_status": "3+", "ki67_percent": 30},
     "label": "malignant"}

Run from ``backend/``::

    .\\.venv\\Scripts\\python.exe -m scripts.breast_triage_baseline \
        --cohort ../datasets-public/breast_triage_cohort.jsonl

The script only trains on a local cohort you prepare from CBIS-DDSM/CMMD labels;
it never downloads pixels or commits raw data. Metrics printed here are holdout
statistics of this prototype baseline, not clinical performance claims.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from app.breast_triage import features
from app.breast_triage.baseline import ARTIFACT_PATH, load_artifact

LABEL_INDEX = {"benign": 0, "malignant": 1}


def load_cohort(path: Path) -> tuple[list[dict], list[int]]:
    records: list[dict] = []
    labels: list[int] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row["label"] not in LABEL_INDEX:
            raise ValueError(f"Unsupported label: {row['label']}")
        records.append({
            "age": row.get("age"),
            "sex": row.get("sex", "unknown"),
            "risk_factors": row.get("risk_factors", {}),
            "lesion": row.get("lesion", {}),
            "receptors": row.get("receptors", {}),
        })
        labels.append(LABEL_INDEX[row["label"]])
    return records, labels


def fit(X: np.ndarray, y: np.ndarray, lr: float = 0.1, epochs: int = 2000, l2: float = 0.01):
    n, d = X.shape
    weights = np.zeros(d)
    bias = 0.0
    for _ in range(epochs):
        prob = 1.0 / (1.0 + np.exp(-(X @ weights + bias)))
        error = prob - y
        weights -= lr * (X.T @ error / n + l2 * weights)
        bias -= lr * float(error.mean())
    return weights, bias


def holdout_metrics(X: np.ndarray, y: np.ndarray, weights: np.ndarray, bias: float) -> dict:
    prob = 1.0 / (1.0 + np.exp(-(X @ weights + bias)))
    pred = (prob >= 0.5).astype(int)
    accuracy = float((pred == y).mean())
    # Rank-based AUC (Mann-Whitney), robust for small holdouts.
    order = np.argsort(prob)
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(1, len(prob) + 1)
    positives = y == 1
    n_pos = int(positives.sum())
    n_neg = int((~positives).sum())
    auc = (ranks[positives].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg) if n_pos and n_neg else None
    return {"holdout_accuracy": round(accuracy, 4), "holdout_auc": round(float(auc), 4) if auc is not None else None,
            "holdout_size": int(len(y))}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cohort", required=True, type=Path)
    parser.add_argument("--holdout-ratio", type=float, default=0.2)
    args = parser.parse_args()

    if not args.cohort.exists():
        raise SystemExit(f"Cohort not found: {args.cohort}")

    records, labels = load_cohort(args.cohort)
    if len(records) < 10:
        raise SystemExit("At least 10 labeled records are required to retrain.")

    X = np.asarray([features.encode(record)[0] for record in records], dtype=float)
    y = np.asarray(labels, dtype=float)

    rng = np.random.default_rng(42)
    split = rng.permutation(len(y))
    holdout = split[: int(len(y) * args.holdout_ratio)]
    train = split[len(holdout):]
    weights, bias = fit(X[train], y[train])
    metrics = holdout_metrics(X[holdout], y[holdout], weights, bias)

    artifact = load_artifact()
    artifact["weights"] = [round(float(w), 6) for w in weights]
    artifact["bias"] = round(float(bias), 6)
    artifact["trained_on"] = f"public-cohort:{args.cohort.name}"
    artifact["simulated"] = False
    artifact["cohort_note"] = (
        f"基于本地公开集标签重训（训练 {len(train)} 条 / 留出 {metrics['holdout_size']} 条）；"
        "留出集指标仅为原型基线统计，不构成临床性能宣称。"
    )
    artifact["holdout_metrics"] = metrics
    ARTIFACT_PATH.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"artifact": str(ARTIFACT_PATH), **metrics}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
