# -*- coding: utf-8 -*-
"""融合推理接口（原型）—— 癌前多模态辅助分诊 · 任务书第 2 项

运行（在 modules/screening 目录下，需先训练出模型）：
    ..\\..\\.venv-04\\Scripts\\python.exe -m fusion.train
    ..\\..\\.venv-04\\Scripts\\python.exe -m uvicorn fusion.api:app --port 8002

接口约定见 docs/06-推理接口.md。
"""

import json
import os
import sqlite3
import sys

import numpy as np
import yaml
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
SCREENING_ROOT = os.path.dirname(HERE)
if SCREENING_ROOT not in sys.path:
    sys.path.insert(0, SCREENING_ROOT)

from api import fields as fd  # noqa: E402  （复用第 1 项字段字典）

from .features import image_features, symptom_features, symptom_rule_flags  # noqa: E402
from .model import CLASSES, FusionModel, risk_prob  # noqa: E402
from .preprocess import ImageError, load_image, to_array  # noqa: E402
from .scoring import band as _band  # noqa: E402
from .scoring import gate as _gate  # noqa: E402

CONFIG_PATH = os.path.join(HERE, "config.yaml")
DEFAULT_DB = os.path.join(SCREENING_ROOT, "data", "triage.db")
REVIEW_PAGE = os.path.join(HERE, "static", "review.html")

EXAMPLE_RECORD = {
    "patient_code": "SIM-OCA-026886", "sex": "female", "age": 67,
    "chief_complaint": "口腔溃疡久不愈，伴疼痛/肿块", "lesion_site": "tongue",
    "lesion_duration_days": 188, "smoking": "current", "smoking_pack_years": 56,
    "alcohol": "never", "betel_quid": "current", "betel_years": 11,
    "prior_lesion_history": "none", "white_patch": "yes", "red_patch": "no",
    "nonhealing_ulcer": "yes", "mass": "yes", "bleeding": "no",
    "mucosal_striae": "no", "burning_sensation": "no",
    "mouth_opening_limitation": "mild", "mouth_opening_mm": 42,
    "lymph_node": "unilateral", "pain_nrs": 2, "ulcer_days": 88,
}


class InferRequest(BaseModel):
    """融合推理请求体。

    取代原先的裸 dict，使 /openapi.json 自动生成字段说明，前端可直接对接，
    不必再靠《06-推理接口.md》手工抄字段。
    """

    model_config = ConfigDict(
        json_schema_extra={"example": {"record": EXAMPLE_RECORD, "images": []}},
    )

    record: dict[str, Any] | None = Field(
        default=None,
        description="第 1 项采集记录（33 字段）。与 record_id 二选一，同时传时以 record 为准。",
    )
    record_id: str | None = Field(
        default=None,
        description="已保存的采集记录 ID；服务端从第 1 项 SQLite 读取 payload。",
    )
    patient_code: str | None = Field(
        default=None,
        description="患者编号，仅用于响应回显；传 record_id 时自动带出。",
    )
    images: list[str] = Field(
        default_factory=list,
        description="口内影像数组，最多 inference.max_images 张；每项为本地路径或 data URI（data:image/png;base64,...）。为空则退化为仅症状模式。",
    )




def _ok(data, message="ok"):
    return {"code": 0, "message": message, "data": data}


def _err(code: int, message: str, data: dict | None = None, http: int = 400):
    return JSONResponse(status_code=http,
                        content={"code": code, "message": message, "data": data or {}})


def _empty(v) -> bool:
    return v is None or v == "" or v == []


def _load_record(db_path: str, record_id: str) -> dict | None:
    if not os.path.exists(db_path):
        return None
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT patient_code, payload FROM triage_records WHERE record_id=?",
            (record_id,)).fetchone()
        if not row:
            return None
        return {"patient_code": row["patient_code"], "payload": json.loads(row["payload"])}
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def create_app(config_path: str | None = None, model_path: str | None = None,
               db_path: str | None = None, image_root: str | None = None):
    with open(config_path or CONFIG_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    infer_cfg = cfg.get("inference", {})
    max_images = int(infer_cfg.get("max_images", 10))
    thresholds = infer_cfg.get("priority_thresholds", {})
    th_high = float(thresholds.get("high", 0.65))
    th_med = float(thresholds.get("medium", 0.35))
    conf_cfg = infer_cfg.get("confidence", {})
    bands = infer_cfg.get("probability_bands", {})
    disclaimer = infer_cfg.get("disclaimer", "本结果为辅助提示，不构成诊断结论，必须由医生复核。")

    # 影像路径白名单：只允许读取 image_root 之下的文件，避免接口被用来读任意本地文件
    root_cfg = image_root or infer_cfg.get("image_root")
    img_root = None
    if root_cfg:
        img_root = root_cfg if os.path.isabs(root_cfg) else os.path.join(SCREENING_ROOT, root_cfg)
        img_root = os.path.normpath(img_root)
        if not os.path.isdir(img_root):
            print(f"[warn] image_root 不存在，本地路径影像将全部拒绝: {img_root}")

    mp = (model_path or os.environ.get("FUSION_MODEL")
          or os.path.join(HERE, cfg.get("model", {}).get("path", "artifacts/model.pkl")))
    model = None
    if os.path.exists(mp):
        try:
            model = FusionModel.load(mp)
        except Exception as exc:  # 模型损坏时以 503 明确暴露，而不是静默降级
            print(f"[warn] 模型加载失败: {exc}")

    db = db_path or os.environ.get("TRIAGE_DB", DEFAULT_DB)

    app = FastAPI(title="癌前多模态辅助分诊 · 融合推理 API（原型）",
                  version=str(cfg.get("version", "0.1.0")))
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])  # 原型阶段允许本地联调

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request, exc: RequestValidationError):
        """请求体不符合 InferRequest 时，仍返回统一 envelope（40002），而非 FastAPI 默认 detail。"""
        return _err(40002, "请求体不符合接口约定，请对照 /openapi.json 的 InferRequest",
                    {"errors": [{"loc": ".".join(str(x) for x in e.get("loc", [])),
                                "msg": e.get("msg")} for e in exc.errors()]}, 422)

    @app.get("/api/v1/fusion/health")
    def health():
        return _ok({"status": "ok" if model else "degraded",
                    "model_loaded": model is not None,
                    "version": str(cfg.get("version", "0.1.0"))})

    @app.get("/review", response_class=HTMLResponse)
    def review_page():
        """医生复核台（原型）：展示输入、结果与限制，并记录复核结论。"""
        if not os.path.exists(REVIEW_PAGE):
            return HTMLResponse("<h1>复核页文件缺失：fusion/static/review.html</h1>",
                                status_code=404)
        with open(REVIEW_PAGE, encoding="utf-8") as f:
            return HTMLResponse(f.read())

    @app.get("/api/v1/fusion/model-info")
    def model_info():
        if model is None:
            return _err(50301, "融合模型未加载，请先运行 python -m fusion.train", None, 503)
        return _ok({
            "version": model.meta.get("version"),
            "trained_at": model.meta.get("trained_at"),
            "classes": model.meta.get("classes", CLASSES),
            "image_dim": model.meta.get("img_dim"),
            "symptom_dim": model.meta.get("sym_dim"),
            "data": model.meta.get("data"),
            "feature": model.meta.get("feature"),
            "not_for_clinical": True,
            "priority_thresholds": {"high": th_high, "medium": th_med},
            "confidence_thresholds": {"low_margin": float(conf_cfg.get("low_margin", 0.10)),
                                     "medium_margin": float(conf_cfg.get("medium_margin", 0.25))},
            "probability_bands": {"low": float(bands.get("low", 0.10)),
                                 "medium": float(bands.get("medium", 0.50))},
            "image_policy": {"path_root": img_root, "allow_local_path": bool(img_root),
                             "allow_base64_or_data_uri": True},
            "disclaimer": disclaimer,
        })

    @app.post("/api/v1/fusion/infer")
    def infer(req: InferRequest):
        if model is None:
            return _err(50301, "融合模型未加载，请先运行 python -m fusion.train", None, 503)

        record_id = req.record_id
        record = req.record
        patient_code = req.patient_code

        if record_id:
            row = _load_record(db, str(record_id))
            if row is None:
                return _err(40401, "采集记录不存在", {"record_id": record_id}, 404)
            record = record or row["payload"]
            patient_code = patient_code or row["patient_code"]

        if not isinstance(record, dict) or not record:
            return _err(40002, "缺少采集记录：请传 record（症状/病史）或 record_id", None, 422)

        blocking = [n for n in fd.RECORD_BLOCK_FIELDS if _empty(record.get(n))]
        if blocking:
            return _err(
                40001, "采集记录存在阻断性缺失，无法进行融合评估",
                {"missing_blocking": [{"field": n, "label": fd.FIELD_MAP[n]["label"]} for n in blocking]},
                422)

        images = req.images
        if len(images) > max_images:
            return _err(40002, f"影像数量超限：最多 {max_images} 张", {"count": len(images)}, 422)

        arrays = []
        for idx, src in enumerate(images):
            try:
                arrays.append(to_array(load_image(src, root=img_root)))
            except ImageError as exc:
                return _err(40002, f"影像不可用：{exc}", {"image_index": idx}, 422)

        mode = "symptom_only" if not arrays else ("multimodal" if len(arrays) == 1 else "multimodal_multi")
        if arrays:
            img_vec = np.mean([image_features(Image.fromarray(a)) for a in arrays], axis=0)
        else:
            img_vec = np.asarray(model.meta.get("image_feature_mean"), dtype=np.float32)

        sym_vec = symptom_features(record)
        probs = model.predict_proba(np.asarray([img_vec]), np.asarray([sym_vec]))[0]
        risk = float(risk_prob(probs))
        risk_band = "high" if risk >= th_high else ("medium" if risk >= th_med else "low")
        order = np.argsort(probs)[::-1]
        top_class = CLASSES[int(order[0])]
        margin = float(probs[order[0]] - probs[order[1]])
        # 置信度门控：类别区分度不足时降一档优先级，避免“高置信假象”推高复核顺位
        confidence, priority, gated = _gate(risk_band, margin, conf_cfg)
        missing_warn = [n for n in fd.RECORD_WARN_FIELDS if _empty(record.get(n))]

        limitations = [
            "模型在程序生成的合成样例上训练，仅验证流程可运行，不代表真实临床性能。",
            "影像编码器为统计特征基线（颜色/白斑比例/红斑比例/纹理/熵），尚未接入 BiomedCLIP/DINOv3 等骨干网络。",
            "所有结果均为辅助提示，必须由医生复核，不构成诊断结论。",
        ]
        if mode == "symptom_only":
            limitations.insert(0, "未提供影像，仅使用症状分支推理，结果可靠性下降。")
        if len(arrays) > 1:
            limitations.append(f"使用了 {len(arrays)} 张影像，按特征平均融合。")
        if missing_warn:
            limitations.append(
                f"采集记录有 {len(missing_warn)} 项提醒级缺失字段（{', '.join(missing_warn)}），可能降低可靠性。")
        if gated:
            limitations.insert(0,
                f"最可能类别（{top_class}）与次优类别概率仅差 {margin:.3f}，类别区分度不足，"
                f"复核优先级已由 {risk_band} 降为 {priority}，建议人工判读或补拍影像。")

        data = {
            "patient_code": patient_code,
            "mode": mode,
            "inputs": {
                "image_count": len(arrays),
                "missing_warn_fields": missing_warn,
                "record": record,
            },
            "result": {
                "class_probs": {c: round(float(p), 4) for c, p in zip(CLASSES, probs)},
                "probability_bands": {c: _band(float(p), bands) for c, p in zip(CLASSES, probs)},
                "top_class": top_class,
                "top1_top2_margin": round(margin, 4),
                "confidence": confidence,
                "risk_prob": round(risk, 4),
                "risk_band": risk_band,
                "priority": priority,
                "priority_gated": gated,
                "review_required": True,
                "rule_flags": symptom_rule_flags(record),
                "contributions": model.explain(img_vec, sym_vec),
            },
            "model": {
                "version": model.meta.get("version"),
                "trained_on": model.meta.get("data", {}).get("type", "synthetic_simulated"),
                "not_for_clinical": True,
            },
            "limitations": limitations,
            "disclaimer": disclaimer,
        }
        return _ok(data, "融合推理完成（辅助提示，需医生复核）")

    return app


app = create_app()
