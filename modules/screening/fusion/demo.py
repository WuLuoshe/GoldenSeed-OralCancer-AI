# -*- coding: utf-8 -*-
"""演示：加载融合模型 → 取一条合成样例 → 走完整推理链路 → 打印结果。

用法（在 modules/screening 目录下）：
    ..\\..\\.venv-04\\Scripts\\python.exe -m fusion.demo --class OCA --seed 2026

输出为 JSON：五类概率与档位、类别置信度、高风险档位、复核优先级、红旗、Top 特征贡献、免责声明。
"""

import argparse
import json
import os
import random

import numpy as np
import yaml

from . import data_sim, features
from .model import CLASSES, FusionModel, risk_prob
from .scoring import band, gate

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> None:
    ap = argparse.ArgumentParser(description="融合推理演示（合成样例）")
    ap.add_argument("--class", dest="cls", default="OCA", choices=CLASSES)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--model", default=os.path.join(HERE, "artifacts", "model.pkl"))
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    infer_cfg = cfg.get("inference", {})
    th = infer_cfg.get("priority_thresholds", {})
    th_high, th_med = float(th.get("high", .65)), float(th.get("medium", .35))
    conf_cfg = infer_cfg.get("confidence", {})
    bands = infer_cfg.get("probability_bands", {})

    model = FusionModel.load(args.model)
    rng = random.Random(args.seed)
    img = data_sim.synth_image(args.cls, rng)
    payload = data_sim.synth_symptoms(args.cls, rng)

    img_vec = features.image_features(img)
    sym_vec = features.symptom_features(payload)
    probs = model.predict_proba(np.asarray([img_vec]), np.asarray([sym_vec]))[0]
    risk = float(risk_prob(probs))
    risk_band = "high" if risk >= th_high else ("medium" if risk >= th_med else "low")
    order = np.argsort(probs)[::-1]
    margin = float(probs[order[0]] - probs[order[1]])
    confidence, priority, gated = gate(risk_band, margin, conf_cfg)

    print(json.dumps({
        "demo_label": args.cls,
        "demo_seed": args.seed,
        "patient_code": payload.get("patient_code"),
        "chief_complaint": payload.get("chief_complaint"),
        "result": {
            "class_probs": {c: round(float(p), 4) for c, p in zip(CLASSES, probs)},
            "probability_bands": {c: band(float(p), bands) for c, p in zip(CLASSES, probs)},
            "top_class": CLASSES[int(order[0])],
            "top1_top2_margin": round(margin, 4),
            "confidence": confidence,
            "risk_prob": round(risk, 4),
            "risk_band": risk_band,
            "priority": priority,
            "priority_gated": gated,
            "review_required": True,
            "rule_flags": features.symptom_rule_flags(payload),
            "contributions": model.explain(img_vec, sym_vec),
        },
        "model": {"version": model.meta.get("version"),
                  "trained_on": model.meta.get("data", {}).get("type")},
        "disclaimer": infer_cfg.get("disclaimer"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
