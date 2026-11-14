"""
上下游对接契约（对齐团队仓库 develop 主干）
=============================================

本模块把追踪模块的输入/输出收敛到团队已发布的契约上，等队友服务到位后
只需把地址接上，无需改 tracker 主流程。

对齐的三份既有契约：

1. 上游识别 —— 张斌 `/predict` 响应
   `ai_models/precancer-vision/docs/10-推理服务接口说明.md`（接口 v0.3）
2. 存储主键 —— 张斌 `src/screening_db.py`
   patient.pid 形如 `P-0001`；visit.vid 自增整数；病灶表（lesion）待建。
3. 下游槽位 —— 前端
   - 追踪区 `ScreeningTrackingRegion`：`area_change_percent`、未测量提示
   - 分诊区 `ScreeningTriageRegion`：`image_risk / symptom / history / level`

注意：
- 追踪模块只产出“证据”（配准、变化指标、识别透传），不写分诊等级 `level`，
  等级由分诊模块（杨人杰）结合症状、病史判定。
- 质量拒识 / OOD 拒识的时点不进入前后对比趋势判断。
"""
from __future__ import annotations

from typing import Any

# ---------- 类别口径（与张斌 predict.CLASS_NAMES_EN/ZH 一致） ----------
CLASS_NAMES_EN = ["Normal", "OLK", "OLP", "OSF", "OCA"]
CLASS_NAMES_ZH = {
    "Normal": "正常",
    "OLK": "口腔白斑",
    "OLP": "口腔扁平苔藓",
    "OSF": "口腔黏膜下纤维化",
    "OCA": "口腔癌",
}
HIGH_RISK = {"OLK", "OSF", "OCA"}

# 分诊等级枚举（前端槽位既有取值），追踪模块不赋值，仅在此登记
TRIAGE_LEVELS = ("routine", "priority", "urgent")

# 未测量口径文案（与前端 TRACKING_NOT_MEASURED_NOTICE 对齐）
TRACKING_NOT_MEASURED_NOTICE = "未测量病灶变化，须由医生核实。"


# ---------- 主键归一化 ----------
def to_team_pid(patient_id: str | None) -> str | None:
    """本地 P0001 -> 团队库 P-0001；已是 P-0001 则原样返回。"""
    if not patient_id:
        return None
    s = str(patient_id)
    if len(s) >= 5 and s[0] == "P" and s[1:].isdigit() and "-" not in s:
        return f"P-{s[1:]}"
    return s


def normalize_annotation(raw: dict[str, Any] | None) -> dict[str, Any]:
    """
    把上游识别结果归一化成统一视图 `AnnotationView`。

    兼容两种来源：
    - 张斌 `/predict` 原始响应（含 `top_class` / `five_class` / `status`）
    - 本地占位 annotation（annotate.py 写入：`pred_class_name` / `risk_prob`）

    字段缺失时取 None，不臆测。
    """
    if not raw:
        return {
            "source": "none",
            "status": "missing",
            "top_class": None,
            "top_class_zh": None,
            "confidence": None,
            "five_class": None,
            "risk_score": None,
            "risk_level": None,
            "abstain": None,
            "prediction_set": None,
            "quality_ok": None,
            "ood_unknown": None,
            "decision": None,
            "disclaimer": None,
            "request_id": None,
        }

    # 来源判定：张斌响应带 top_class / five_class / status 任一
    is_predict = ("top_class" in raw) or ("five_class" in raw) or ("status" in raw)

    if is_predict:
        status = raw.get("status", "ok")
        five = raw.get("five_class")
        top = raw.get("top_class")
        risk = raw.get("risk") or {}
        quality = raw.get("quality") or {}
        ood = raw.get("ood") or {}
        return {
            "source": "predict_v0.3",
            "status": status,
            "top_class": top,
            "top_class_zh": raw.get("top_class_zh") or (CLASS_NAMES_ZH.get(top) if top else None),
            "confidence": raw.get("confidence"),
            "five_class": five,
            "risk_score": risk.get("score"),
            "risk_level": risk.get("level"),
            "abstain": raw.get("abstain"),
            "prediction_set": raw.get("prediction_set"),
            "quality_ok": quality.get("ok"),
            "ood_unknown": ood.get("unknown"),
            "decision": raw.get("decision"),
            "disclaimer": raw.get("disclaimer"),
            "request_id": raw.get("request_id"),
        }

    # 本地占位 annotation 视图
    name = raw.get("pred_class_name")
    probs = raw.get("pred_probs")
    risk_prob = raw.get("risk_prob")
    return {
        "source": "local_placeholder",
        "status": "ok",
        "top_class": name,
        "top_class_zh": CLASS_NAMES_ZH.get(name) if name else None,
        "confidence": (max(probs.values()) if probs else None),
        "five_class": probs,
        "risk_score": risk_prob,
        "risk_level": ("high" if (risk_prob is not None and risk_prob >= 0.5) else "low"),
        "abstain": None,
        "prediction_set": None,
        "quality_ok": None,
        "ood_unknown": None,
        "decision": None,
        "disclaimer": None,
        "request_id": None,
    }


def annotation_usable(view: dict[str, Any]) -> tuple[bool, list[str]]:
    """
    判断该时点识别结果能否进入前后对比趋势判断。

    返回 (usable, flags)。flags 命中即不可用：
    - annotation_rejected_quality：图像质量被拒识，无分类结果
    - annotation_ood：分布外拒识，模型不认识
    - annotation_missing：没有识别结果
    """
    flags: list[str] = []
    if view["status"] == "rejected_quality":
        flags.append("annotation_rejected_quality")
    if view.get("ood_unknown") is True:
        flags.append("annotation_ood")
    if view["top_class"] is None:
        flags.append("annotation_missing")
    return (len(flags) == 0), flags


def build_tracking_view(pair_result: dict[str, Any]) -> dict[str, Any]:
    """
    前端追踪槽位视图（对齐 ScreeningTrackingRegion）。

    - measured：是否有经过可靠性过滤、可用于趋势判断的指标
    - area_change_percent：病灶面积变化率，待实例分割 mask 到位前恒为 null
    - notice：不可测时的固定提示文案
    """
    reliable = pair_result.get("reliability", {})
    measurable = bool(reliable.get("measurable"))
    return {
        "measured": measurable,
        "area_change_percent": None,
        "notice": None if measurable else TRACKING_NOT_MEASURED_NOTICE,
    }


def _risk_brief(view: dict[str, Any]) -> dict[str, Any]:
    """给分诊模块的单时点影像风险摘要。"""
    return {
        "top_class": view["top_class"],
        "top_class_zh": view["top_class_zh"],
        "confidence": view["confidence"],
        "risk_score": view["risk_score"],
        "risk_level": view["risk_level"],
        "abstain": view["abstain"],
        "quality_ok": view["quality_ok"],
        "ood_unknown": view["ood_unknown"],
    }


def build_triage_input(pair_result: dict[str, Any]) -> dict[str, Any]:
    """
    分诊模块（杨人杰）输入块，对齐前端四槽位：

    - image_risk：追踪/识别侧能提供的影像证据（基线 + 复查）
    - symptom：症状/红旗问卷，分诊模块自取，追踪不提供 -> null
    - history：病史/高危因素，来自患者档案 -> null
    - level：routine/priority/urgent，由分诊模块判定，追踪不写 -> null

    变化指标只作为证据附在 image_risk.change 下，不下“增大/缩小”结论。
    """
    ann0 = pair_result.get("annotation_t0") or {}
    ann1 = pair_result.get("annotation_t1") or {}
    metrics = pair_result.get("metrics")
    reliability = pair_result.get("reliability", {})
    return {
        "image_risk": {
            "t0": _risk_brief(ann0),
            "t1": _risk_brief(ann1),
            "change": {
                "measurable": bool(reliability.get("measurable")),
                "unreliable_flags": reliability.get("unreliable_flags", []),
                "metrics": metrics,
            },
        },
        "symptom": None,
        "history": None,
        "level": None,
    }
