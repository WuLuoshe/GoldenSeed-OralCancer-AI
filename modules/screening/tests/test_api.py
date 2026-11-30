# -*- coding: utf-8 -*-
"""接口测试：覆盖保存/读取、缺失字段分级、来源标记与患者档案关联。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from api.app import create_app

PROFILE = {
    "patient_code": "OP-2026-0001",
    "age": 55,
    "sex": "male",
    "visit_source": "community_screening",
    "authorization_status": "simulated",
    "data_source_tag": "simulated",
    "consent_note": "演示用模拟样例",
    "created_by": "demo_user",
}

RECORD = {
    "patient_code": "OP-2026-0001",
    "chief_complaint": "无症状（筛查发现）",
    "lesion_site": "buccal",
    "smoking": "current",
    "smoking_pack_years": 20,
    "alcohol": "never",
    "betel_quid": "current",
    "betel_years": 10,
    "prior_lesion_history": "none",
    "lesion_duration_days": 30,
    "white_patch": "yes",
    "red_patch": "no",
    "nonhealing_ulcer": "no",
    "mass": "no",
    "mouth_opening_limitation": "mild",
    "mouth_opening_mm": 35,
    "lymph_node": "none",
    "photo_ids": ["IMG-001"],
}


@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "triage.db")))


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "ok"


def test_field_dictionary(client):
    r = client.get("/api/v1/field-dictionary")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["groups"] == ["患者档案", "危险因素与病史", "当前症状", "影像关联"]
    names = {f["name"] for f in data["fields"]}
    for required in ("patient_code", "age", "authorization_status", "smoking",
                     "betel_quid", "chief_complaint", "lesion_site", "photo_ids"):
        assert required in names
    levels = {f["required"] for f in data["fields"]}
    assert levels == {"block", "warn", "optional"}


def test_create_and_read_patient(client):
    r = client.post("/api/v1/patients", json=PROFILE)
    assert r.status_code == 201, r.text
    assert r.json()["data"]["patient_code"] == PROFILE["patient_code"]

    r = client.get(f"/api/v1/patients/{PROFILE['patient_code']}")
    body = r.json()
    assert r.status_code == 200
    assert body["data"]["age"] == 55
    assert body["data"]["data_source_tag"] == "simulated"
    assert body["data"]["authorization_status"] == "simulated"


def test_duplicate_patient_rejected(client):
    client.post("/api/v1/patients", json=PROFILE)
    r = client.post("/api/v1/patients", json=PROFILE)
    assert r.status_code == 409
    assert r.json()["code"] == 40901


def test_profile_missing_blocking_field(client):
    bad = {k: v for k, v in PROFILE.items() if k != "age"}
    r = client.post("/api/v1/patients", json=bad)
    assert r.status_code == 422
    data = r.json()["data"]
    assert any(m["field"] == "age" and m["level"] == "block" for m in data["missing_blocking"])


def test_profile_inconsistent_authorization_tag(client):
    bad = dict(PROFILE, authorization_status="authorized", data_source_tag="simulated")
    r = client.post("/api/v1/patients", json=bad)
    assert r.status_code == 422
    assert any(m["field"] == "data_source_tag" for m in r.json()["data"]["missing_blocking"])


def test_record_requires_existing_patient(client):
    r = client.post("/api/v1/triage-records", json=RECORD)
    assert r.status_code == 404
    assert r.json()["code"] == 40401


def test_record_blocking_missing_fields(client):
    client.post("/api/v1/patients", json=PROFILE)
    bad = {k: v for k, v in RECORD.items() if k not in ("chief_complaint", "smoking")}
    r = client.post("/api/v1/triage-records", json=bad)
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == 40001
    blocking_fields = {m["field"] for m in body["data"]["missing_blocking"]}
    assert {"chief_complaint", "smoking"} <= blocking_fields
    # 每个缺失项都带字段名、中文名、级别与原因（“缺失字段及来源清晰”）
    for m in body["data"]["missing_blocking"]:
        assert {"field", "label", "group", "level", "reason"} <= set(m)


def test_record_saved_and_read_back(client):
    client.post("/api/v1/patients", json=PROFILE)
    r = client.post("/api/v1/triage-records", json=RECORD)
    assert r.status_code == 201, r.text
    data = r.json()["data"]
    assert data["status"] == "collected"
    assert data["missing_warnings"] == []

    rec = client.get(f"/api/v1/triage-records/{data['record_id']}").json()["data"]
    assert rec["patient_code"] == PROFILE["patient_code"]
    assert rec["payload"]["betel_quid"] == "current"
    # 来源可追溯：默认来源来自字段字典
    assert rec["field_sources"]["chief_complaint"] == "patient"
    assert rec["field_sources"]["lesion_site"] == "clinician"

    r = client.get("/api/v1/triage-records", params={"patient_code": PROFILE["patient_code"]})
    assert r.json()["data"]["total"] == 1


def test_record_warn_only_path(client):
    """仅提醒级缺失：允许提交，但缺失项入 warnings 留痕。"""
    client.post("/api/v1/patients", json=PROFILE)
    payload = dict(RECORD, photo_ids=[], nonhealing_ulcer="yes")
    payload.pop("smoking_pack_years")  # 条件必填：current 时需包年
    r = client.post("/api/v1/triage-records", json=payload)
    assert r.status_code == 201, r.text
    warn_fields = {w["field"] for w in r.json()["data"]["missing_warnings"]}
    assert {"photo_unavailable_reason", "ulcer_days", "smoking_pack_years"} <= warn_fields
    rec = client.get(f"/api/v1/triage-records/{r.json()['data']['record_id']}").json()["data"]
    assert rec["warnings"], "提醒项应随记录留存"


def test_field_sources_override(client):
    client.post("/api/v1/patients", json=PROFILE)
    payload = dict(RECORD, field_sources={"chief_complaint": "clinician", "bad_field": "patient"})
    r = client.post("/api/v1/triage-records", json=payload)
    assert r.status_code == 422
    assert r.json()["code"] == 40002

    payload = dict(RECORD, field_sources={"chief_complaint": "clinician"})
    r = client.post("/api/v1/triage-records", json=payload)
    assert r.status_code == 201
    assert r.json()["data"]["field_sources"]["chief_complaint"] == "clinician"
