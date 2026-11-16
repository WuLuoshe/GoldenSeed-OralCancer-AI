# -*- coding: utf-8 -*-
r"""症状与病史采集 API（原型）—— 癌前多模态辅助分诊 · 任务书第 1 项

运行（在 modules/screening 目录下）：
    ..\..\.venv-04\Scripts\python.exe -m uvicorn api.app:app --reload --port 8001

约定见 docs/03-接口约定.md；字段见 api/fields.py（单一事实来源）。
"""

import os

from fastapi import Body, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import fields as fd
from .store import Store

BLOCK_REASON = "阻断项：缺失将导致分诊记录无法追溯，不允许提交"
WARN_REASON = "提醒项：建议补充；缺失会降低辅助提示可靠性，可显式跳过并留痕"


def _ok(data, message="ok"):
    return {"code": 0, "message": message, "data": data}


def _err(code: int, message: str, data: dict | None = None, http: int = 400):
    return JSONResponse(status_code=http,
                        content={"code": code, "message": message, "data": data or {}})


def _empty(v) -> bool:
    return v is None or v == "" or v == [] or (isinstance(v, dict) and not v)


def _item(name: str, level: str, reason: str) -> dict:
    f = fd.FIELD_MAP[name]
    return {"field": name, "label": f["label"], "group": f["group"],
            "level": level, "reason": reason}


def validate_profile(p: dict) -> list:
    """校验患者档案，返回阻断缺失列表（为空则通过）。"""
    blocking = [_item(n, "block", BLOCK_REASON) for n in fd.PROFILE_BLOCK_FIELDS if _empty(p.get(n))]
    if p.get("age") is not None and not (isinstance(p["age"], int) and 0 <= p["age"] <= 120):
        blocking.append(_item("age", "block", "取值非法：年龄需为 0-120 的整数"))
    if p.get("sex") not in (None, "", "male", "female"):
        blocking.append(_item("sex", "block", "取值非法：male / female"))
    auth, tag = p.get("authorization_status"), p.get("data_source_tag")
    if auth not in fd.AUTH_SOURCE_MAP:
        blocking.append(_item("authorization_status", "block",
                              "取值非法：authorized / public_demo / simulated"))
    if tag not in fd.AUTH_SOURCE_MAP.values():
        blocking.append(_item("data_source_tag", "block",
                              "取值非法：real_authorized / public_sample / simulated"))
    if auth in fd.AUTH_SOURCE_MAP and tag in fd.AUTH_SOURCE_MAP.values() \
            and fd.AUTH_SOURCE_MAP[auth] != tag:
        blocking.append(_item("data_source_tag", "block",
                              f"来源与授权不一致：{auth} 对应 {fd.AUTH_SOURCE_MAP[auth]}"))
    return blocking


def validate_record(p: dict) -> tuple[list, list]:
    """校验分诊记录，返回 (阻断缺失, 提醒缺失)。"""
    blocking = [_item(n, "block", BLOCK_REASON) for n in fd.RECORD_BLOCK_FIELDS if _empty(p.get(n))]
    warnings = [_item(n, "warn", WARN_REASON) for n in fd.RECORD_WARN_FIELDS if _empty(p.get(n))]
    for name, cond in fd.CONDITIONS:
        if cond(p) and _empty(p.get(name)):
            f = fd.FIELD_MAP[name]
            warnings.append(_item(name, "warn",
                                  f"条件必填：{f.get('depends_on', '')}，当前情况需补充"))
    return blocking, warnings


def _effective_sources(payload: dict, provided: dict) -> dict:
    out = {}
    for name in payload:
        if name in fd.FIELD_MAP and not _empty(payload[name]):
            base = fd.FIELD_MAP[name]["source_default"]
            out[name] = provided.get(name, base)
    return out


def create_app(db_path: str | None = None) -> FastAPI:
    default_db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "data", "triage.db")
    store = Store(db_path or os.environ.get("TRIAGE_DB", default_db))

    app = FastAPI(title="癌前多模态辅助分诊 · 症状与病史采集 API", version=fd.VERSION)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])  # 原型阶段允许本地联调

    @app.get("/api/v1/health")
    def health():
        return _ok({"status": "ok", "version": fd.VERSION})

    @app.get("/api/v1/field-dictionary")
    def field_dictionary():
        return _ok({"version": fd.VERSION, "groups": fd.GROUPS,
                    "fields": fd.FIELD_DICTIONARY})

    # ---------- 患者档案 ----------
    @app.post("/api/v1/patients")
    def create_patient(payload: dict = Body(...)):
        blocking = validate_profile(payload)
        if blocking:
            return _err(40002, "患者档案参数不完整或不合法", {"missing_blocking": blocking}, 422)
        patient = {k: payload.get(k) for k in
                   ("patient_code", "age", "sex", "visit_source", "authorization_status",
                    "data_source_tag", "consent_note", "created_by")}
        if not store.add_patient(patient):
            return _err(40901, "患者编码已存在", {"patient_code": patient["patient_code"]}, 409)
        return JSONResponse(status_code=201,
                            content=_ok(store.get_patient(patient["patient_code"]), "档案已创建"))

    @app.get("/api/v1/patients/{patient_code}")
    def get_patient(patient_code: str):
        p = store.get_patient(patient_code)
        if not p:
            return _err(40401, "患者不存在", {"patient_code": patient_code}, 404)
        return _ok(p)

    # ---------- 分诊采集记录 ----------
    @app.post("/api/v1/triage-records")
    def create_record(payload: dict = Body(...)):
        patient_code = payload.get("patient_code")
        if _empty(patient_code):
            return _err(40002, "缺少 patient_code", {"field": "patient_code"}, 422)
        patient = store.get_patient(patient_code)
        if not patient:
            return _err(40401, "患者不存在，请先建立患者档案", {"patient_code": patient_code}, 404)

        blocking, warnings = validate_record(payload)
        if blocking:
            return _err(40001, "存在阻断性缺失字段，无法提交",
                        {"missing_blocking": blocking, "missing_warnings": warnings}, 422)

        provided_sources = payload.get("field_sources") or {}
        if not isinstance(provided_sources, dict) or any(
                (k not in fd.FIELD_MAP) or (v not in fd.SOURCE_VALUES)
                for k, v in provided_sources.items()):
            return _err(40002, "field_sources 非法：仅允许已知字段，值为 patient/clinician/system", None, 422)

        data = {k: v for k, v in payload.items() if k in fd.FIELD_MAP}
        sources = _effective_sources(data, provided_sources)
        record_id = store.add_record(patient_code, data, warnings, sources)
        return JSONResponse(status_code=201, content=_ok({
            "record_id": record_id,
            "patient_code": patient_code,
            "status": "collected",
            "missing_warnings": warnings,
            "field_sources": sources,
        }, "采集记录已保存"))

    @app.get("/api/v1/triage-records")
    def list_records(patient_code: str | None = None):
        rows = store.list_records(patient_code)
        return _ok({"total": len(rows), "records": rows})

    @app.get("/api/v1/triage-records/{record_id}")
    def get_record(record_id: str):
        r = store.get_record(record_id)
        if not r:
            return _err(40401, "记录不存在", {"record_id": record_id}, 404)
        return _ok(r)

    return app


app = create_app()
