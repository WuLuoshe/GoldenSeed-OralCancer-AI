# -*- coding: utf-8 -*-
"""特征工程：影像统计特征 + 症状/病史结构化编码 + 临床红旗规则。

说明：影像编码器当前为「统计特征基线」（颜色/白斑比例/红斑比例/纹理/熵），
接口预留为可替换模块——接入 BiomedCLIP / DINOv3 时只需替换 image_features 的
实现，融合与推理逻辑不变（见 docs/05-实验报告.md「方法与局限」）。

所有症状字段口径与《01-字段说明.md》一致；"unknown"（已询问不确定）与
"缺失"（未采集）在编码中严格区分。
"""

import numpy as np
from PIL import Image

# ---------------- 影像特征 ----------------

IMG_HIST_H = 12
IMG_HIST_S = 4
IMG_HIST_V = 4

IMAGE_FEATURE_NAMES = (
    [f"hue_hist_{i}" for i in range(IMG_HIST_H)]
    + [f"sat_hist_{i}" for i in range(IMG_HIST_S)]
    + [f"val_hist_{i}" for i in range(IMG_HIST_V)]
    + ["mean_r", "mean_g", "mean_b", "std_r", "std_g", "std_b",
       "white_ratio", "red_ratio", "edge_mean", "edge_std", "entropy"]
)


def _norm_hist(hist: np.ndarray) -> np.ndarray:
    total = hist.sum()
    return hist / total if total else hist


def image_features(img: Image.Image, size: int = 224) -> np.ndarray:
    """单张影像 → 31 维统计特征（12 色相 + 4 饱和 + 4 明度 + 6 色彩统计 + 5 结构量）。"""
    rgb = np.asarray(img.resize((size, size), Image.Resampling.BILINEAR)).astype(np.float32) / 255.0
    hsv_img = img.resize((size, size), Image.Resampling.BILINEAR).convert("HSV")
    hsv = np.asarray(hsv_img).astype(np.float32) / 255.0
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]

    hue_hist, _ = np.histogram(h, bins=IMG_HIST_H, range=(0, 1), weights=(s > 0.2).astype(np.float32))
    sat_hist, _ = np.histogram(s, bins=IMG_HIST_S, range=(0, 1))
    val_hist, _ = np.histogram(v, bins=IMG_HIST_V, range=(0, 1))

    white_ratio = float(np.mean((v > 0.82) & (s < 0.20)))
    red_ratio = float(np.mean(((h < 0.055) | (h > 0.945)) & (s > 0.35) & (v > 0.25)))

    gray = rgb.mean(axis=-1)
    gx = np.abs(np.diff(gray, axis=1)).mean()
    gy = np.abs(np.diff(gray, axis=0)).mean()
    edge_mean = float(gx + gy)
    edge_std = float(np.abs(np.diff(gray, axis=1)).std())
    hist_gray, _ = np.histogram(gray, bins=16, range=(0, 1))
    p = _norm_hist(hist_gray.astype(np.float64))
    p = p[p > 0]
    entropy = float(-(p * np.log2(p)).sum())

    feat = np.concatenate([
        _norm_hist(hue_hist.astype(np.float64)),
        _norm_hist(sat_hist.astype(np.float64)),
        _norm_hist(val_hist.astype(np.float64)),
        rgb.mean(axis=(0, 1)), rgb.std(axis=(0, 1)),
        [white_ratio, red_ratio, edge_mean, edge_std, entropy],
    ])
    return feat.astype(np.float32)


# ---------------- 症状编码 ----------------

CAT_FIELDS = [
    ("sex", ["male", "female"]),
    ("smoking", ["never", "former", "current", "unknown"]),
    ("alcohol", ["never", "yes", "unknown"]),
    ("betel_quid", ["never", "former", "current", "unknown"]),
    ("prior_lesion_history", ["none", "OLK", "OLP", "OSF", "OCA", "other", "unknown"]),
    ("lesion_site", ["tongue", "buccal", "palate", "gingiva", "floor_of_mouth",
                     "lip", "multiple", "not_seen"]),
    ("white_patch", ["no", "yes", "unknown"]),
    ("red_patch", ["no", "yes", "unknown"]),
    ("nonhealing_ulcer", ["no", "yes", "unknown"]),
    ("mass", ["no", "yes", "unknown"]),
    ("bleeding", ["no", "yes", "unknown"]),
    ("mucosal_striae", ["no", "yes", "unknown"]),
    ("burning_sensation", ["no", "yes", "unknown"]),
    ("mouth_opening_limitation", ["none", "mild", "moderate", "severe", "unknown"]),
    ("lymph_node", ["none", "unilateral", "bilateral", "unknown"]),
]

NUM_FIELDS = [
    ("age", 0, 120),
    ("smoking_pack_years", 0, 60),
    ("betel_years", 0, 50),
    ("lesion_duration_days", 0, 3650),
    ("ulcer_days", 0, 365),
    ("mouth_opening_mm", 0, 70),
    ("pain_nrs", 0, 10),
]

SYMPTOM_FEATURE_NAMES = (
    [name for name, _ in CAT_FIELDS]
    + [name for name, _, _ in NUM_FIELDS]
    + [f"{name}_present" for name, _, _ in NUM_FIELDS]
)


def _encode_cat(value, values: list) -> int:
    if value in values:
        return values.index(value)
    return len(values)  # 缺失项单独占一位


def symptom_features(payload: dict) -> np.ndarray:
    """症状/病史 payload → 29 维向量（类别序数 + 数值归一化 + 存在标记）。"""
    feat = []
    for name, values in CAT_FIELDS:
        feat.append(float(_encode_cat(payload.get(name), values)))
    for name, lo, hi in NUM_FIELDS:
        v = payload.get(name)
        if v is None or v == "":
            feat.append(0.0)
            feat.append(0.0)
        else:
            feat.append(float(max(0.0, min(1.0, (float(v) - lo) / (hi - lo)))))
            feat.append(1.0)
    return np.asarray(feat, dtype=np.float32)


# ---------------- 临床红旗规则（可解释 + 复核用） ----------------

def symptom_rule_flags(payload: dict) -> list:
    """规则红旗：只用于解释与复核提示，不直接产分类结论。"""
    flags = []

    def add(level, text, fields):
        flags.append({"level": level, "flag": text, "evidence_fields": fields})

    if payload.get("nonhealing_ulcer") == "yes" and (
            payload.get("mass") == "yes" or payload.get("bleeding") == "yes"
            or payload.get("lymph_node") in ("unilateral", "bilateral")):
        add("high", "溃疡超过两周不愈并伴肿块/出血/淋巴结肿大，属需优先复核的组合征象",
            ["nonhealing_ulcer", "mass", "bleeding", "lymph_node"])
    elif payload.get("nonhealing_ulcer") == "yes":
        add("medium", "溃疡超过两周不愈，建议重点复核", ["nonhealing_ulcer"])

    if payload.get("betel_quid") in ("former", "current") and \
            payload.get("mouth_opening_limitation") in ("mild", "moderate", "severe"):
        add("high", "槟榔暴露史伴张口受限，属 OSF 重点排查线索",
            ["betel_quid", "mouth_opening_limitation"])

    if payload.get("white_patch") == "yes" and payload.get("smoking") in ("former", "current"):
        add("medium", "白斑伴吸烟史，建议纳入重点随访", ["white_patch", "smoking"])

    if payload.get("mucosal_striae") == "yes":
        add("medium", "黏膜白色网状条纹，需与 OLP 鉴别（影像+查体复核）", ["mucosal_striae"])

    missing_critical = [n for n in ("smoking", "alcohol", "betel_quid") if not payload.get(n)]
    if missing_critical:
        add("medium", "关键危险因素未显式回答，提示可靠性下降", missing_critical)

    return flags
