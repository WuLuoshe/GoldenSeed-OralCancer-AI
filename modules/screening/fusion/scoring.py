# -*- coding: utf-8 -*-
"""概率展示与置信度门控（API 与 demo 共用）。

单独成模块的原因：`api.py` 与 `demo.py` 都输出同一套结果字段，若各写一份阈值判断，
两边口径必然漂移。这里只放纯函数，便于单测与复用。
"""

DOWNGRADE = {"high": "medium", "medium": "low", "low": "low"}


def band(p: float, bands: dict) -> str:
    """概率 → 展示档位：low / medium / high。"""
    lo = float(bands.get("low", 0.10))
    mid = float(bands.get("medium", 0.50))
    if p < lo:
        return "low"
    if p < mid:
        return "medium"
    return "high"


def confidence(margin: float, cfg: dict) -> str:
    """top1−top2 概率差 → 类别置信度：high / medium / low。"""
    lo = float(cfg.get("low_margin", 0.10))
    mid = float(cfg.get("medium_margin", 0.25))
    if margin >= mid:
        return "high"
    if margin >= lo:
        return "medium"
    return "low"


def gate(risk_band: str, margin: float, cfg: dict) -> tuple[str, str, bool]:
    """置信度门控：区分度不足时把复核优先级降一档。

    返回 (confidence, priority, gated)。只影响展示与排序，不改概率本身。
    """
    conf = confidence(margin, cfg)
    if conf == "low":
        return conf, DOWNGRADE.get(risk_band, risk_band), True
    return conf, risk_band, False
