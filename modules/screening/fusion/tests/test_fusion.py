# -*- coding: utf-8 -*-
"""融合模块测试：预处理、特征编码、数据生成、训练产物、推理接口。

运行（在 modules/screening 目录下）：
    ..\\..\\.venv-04\\Scripts\\python.exe -m pytest fusion/tests -q
"""

import base64
import io
import json
import os
import random
import sys

import numpy as np
import pytest
from PIL import Image
from fastapi.testclient import TestClient

SCREENING_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if SCREENING_ROOT not in sys.path:
    sys.path.insert(0, SCREENING_ROOT)

from fusion import data_sim, preprocess  # noqa: E402
from fusion.api import create_app as create_fusion_app  # noqa: E402
from fusion.features import (IMAGE_FEATURE_NAMES, SYMPTOM_FEATURE_NAMES,  # noqa: E402
                             image_features, symptom_features)
from fusion.model import CLASSES  # noqa: E402
from fusion.train import train_model  # noqa: E402
from api.app import create_app as create_screening_app  # noqa: E402

TINY_CFG = {"data": {"synthetic": {"seed": 7, "per_class": {"train": 40, "val": 10, "test": 10}}}}


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    out = tmp_path_factory.mktemp("fusion_artifacts")
    metrics = train_model(TINY_CFG, str(out))
    return {"model": str(out / "model.pkl"), "dir": str(out), "metrics": metrics}


def _data_uri(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _seed_screening(db_path: str):
    """用第 1 项接口真实落一条采集记录，供融合接口按 record_id 读取。"""
    client = TestClient(create_screening_app(db_path))
    profile = {"patient_code": "SIM-FUSION-0001", "age": 58, "sex": "male",
               "visit_source": "community_screening",
               "authorization_status": "simulated", "data_source_tag": "simulated",
               "created_by": "test"}
    assert client.post("/api/v1/patients", json=profile).status_code == 201
    payload = data_sim.synth_symptoms("OLK", random.Random(123))
    payload["patient_code"] = profile["patient_code"]
    resp = client.post("/api/v1/triage-records", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["record_id"], payload


# ---------------- 预处理 ----------------

def test_preprocess_accepts_data_uri():
    arr = preprocess.preprocess(_data_uri(Image.effect_noise((300, 220), 60).convert("RGB")))
    assert arr.shape == (224, 224, 3) and arr.dtype == np.uint8


def test_preprocess_rejects_tiny_image():
    with pytest.raises(preprocess.ImageError):
        preprocess.preprocess(_data_uri(Image.new("RGB", (8, 8), (200, 100, 90))))


# ---------------- 特征 ----------------

def test_image_feature_dim():
    img = Image.new("RGB", (260, 220), (210, 150, 145))
    feat = image_features(img)
    assert len(IMAGE_FEATURE_NAMES) == 31
    assert feat.shape == (31,)
    assert np.all(np.isfinite(feat))


def test_symptom_dim_and_unknown_vs_missing():
    assert len(SYMPTOM_FEATURE_NAMES) == 29
    full = {"smoking": "unknown", "alcohol": "never", "betel_quid": "never"}
    miss = {"alcohol": "never", "betel_quid": "never"}
    v_full, v_miss = symptom_features(full), symptom_features(miss)
    assert v_full.shape == (29,) and v_miss.shape == (29,)
    idx = SYMPTOM_FEATURE_NAMES.index("smoking")
    assert v_full[idx] != v_miss[idx]  # “已询问 unknown”与“未采集”必须可区分


# ---------------- 合成数据 ----------------

def test_dataset_balance_and_reproducible():
    a = data_sim.make_dataset(7, {"train": 10, "test": 10})
    b = data_sim.make_dataset(7, {"train": 10, "test": 10})
    assert len(a) == 100
    for cls in CLASSES:
        n = len([d for d in a if d["split"] == "train" and d["label"] == cls])
        assert n == 10
    # 同种子可复现：像素与症状完全一致
    assert np.array_equal(np.asarray(a[0]["image"]), np.asarray(b[0]["image"]))
    assert a[0]["payload"] == b[0]["payload"]


# ---------------- 训练 ----------------

def test_training_saves_artifacts_and_metrics(trained):
    m = trained["metrics"]
    assert m["test"]["fusion"]["acc5"] > 0.7
    assert set(m["test"]) == {"fusion", "image_only", "symptom_only"}
    assert m["features"] == {"image_dim": 31, "symptom_dim": 29}
    assert m["test"]["fusion"]["risk_auroc"] is not None
    for f in ("model.pkl", "metrics.json", "confusion_matrix.png",
              "sample_images.png", "dataset_manifest.json"):
        assert os.path.exists(os.path.join(trained["dir"], f))


# ---------------- 推理接口 ----------------

def test_infer_multimodal(trained, tmp_path):
    db = str(tmp_path / "triage.db")
    record_id, payload = _seed_screening(db)
    client = TestClient(create_fusion_app(model_path=trained["model"], db_path=db))

    img = _data_uri(data_sim.synth_image("OLK", random.Random(5)))
    resp = client.post("/api/v1/fusion/infer", json={"record_id": record_id, "images": [img]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    data = body["data"]

    assert data["mode"] == "multimodal"
    assert data["patient_code"] == payload["patient_code"]
    probs = data["result"]["class_probs"]
    assert set(probs) == set(CLASSES)
    assert abs(sum(probs.values()) - 1.0) < 0.01
    assert data["result"]["top_class"] in CLASSES
    assert data["result"]["review_required"] is True
    assert data["result"]["priority"] in {"high", "medium", "low"}
    assert data["result"]["contributions"]["top_class"] == data["result"]["top_class"]
    assert data["model"]["trained_on"] == "synthetic_simulated"
    assert data["model"]["not_for_clinical"] is True
    assert data["disclaimer"]
    assert "确诊" not in json.dumps(body, ensure_ascii=False)


def test_infer_symptom_only_marks_limitation(trained, tmp_path):
    db = str(tmp_path / "triage.db")
    record_id, _ = _seed_screening(db)
    client = TestClient(create_fusion_app(model_path=trained["model"], db_path=db))
    resp = client.post("/api/v1/fusion/infer", json={"record_id": record_id, "images": []})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["mode"] == "symptom_only"
    assert any("未提供影像" in x for x in data["limitations"])


def test_infer_rejects_blocking_missing(trained, tmp_path):
    db = str(tmp_path / "triage.db")
    _, payload = _seed_screening(db)
    bad = dict(payload)
    bad.pop("chief_complaint")
    client = TestClient(create_fusion_app(model_path=trained["model"], db_path=db))
    resp = client.post("/api/v1/fusion/infer", json={"record": bad})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == 40001
    assert any(x["field"] == "chief_complaint" for x in body["data"]["missing_blocking"])


def test_infer_unknown_record_id(trained, tmp_path):
    client = TestClient(create_fusion_app(model_path=trained["model"],
                                          db_path=str(tmp_path / "empty.db")))
    resp = client.post("/api/v1/fusion/infer", json={"record_id": "not-exist"})
    assert resp.status_code == 404
    assert resp.json()["code"] == 40401


def test_model_info(trained, tmp_path):
    client = TestClient(create_fusion_app(model_path=trained["model"],
                                          db_path=str(tmp_path / "empty.db")))
    resp = client.get("/api/v1/fusion/model-info")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["not_for_clinical"] is True
    assert data["image_dim"] == 31 and data["symptom_dim"] == 29
    assert data["data"]["type"] == "synthetic_simulated"


def test_review_page_served(trained, tmp_path):
    client = TestClient(create_fusion_app(model_path=trained["model"],
                                          db_path=str(tmp_path / "empty.db")))
    resp = client.get("/review")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "复核台" in resp.text
    assert "不构成诊断结论" in resp.text
    assert "采纳提示" in resp.text


def test_infer_multiple_images(trained, tmp_path):
    db = str(tmp_path / "triage.db")
    record_id, _ = _seed_screening(db)
    client = TestClient(create_fusion_app(model_path=trained["model"], db_path=db))
    imgs = [_data_uri(data_sim.synth_image("OLK", random.Random(11))),
            _data_uri(data_sim.synth_image("OLK", random.Random(12)))]
    resp = client.post("/api/v1/fusion/infer", json={"record_id": record_id, "images": imgs})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["mode"] == "multimodal_multi"
    assert data["inputs"]["image_count"] == 2
    assert any("2 张影像" in x for x in data["limitations"])


def test_infer_rejects_unusable_image(trained, tmp_path):
    db = str(tmp_path / "triage.db")
    record_id, _ = _seed_screening(db)
    client = TestClient(create_fusion_app(model_path=trained["model"], db_path=db))
    resp = client.post("/api/v1/fusion/infer",
                       json={"record_id": record_id,
                             "images": [_data_uri(Image.new("RGB", (8, 8), (200, 100, 90)))]})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == 40002
    assert body["data"]["image_index"] == 0
