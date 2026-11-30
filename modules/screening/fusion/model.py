# -*- coding: utf-8 -*-
"""融合模型：特征级（早融合）五分类 + 影像/症状双分支（消融对照）+ 线性可解释。

模型结构：
- 影像分支：标准统计特征（31 维）→ 标准化 → 多项 Logistic 回归
- 症状分支：结构化编码（29 维）→ 标准化 → 多项 Logistic 回归
- 融合模型：两分支标准化特征拼接（60 维）→ 多项 Logistic 回归
- 风险概率：p(OLK)+p(OSF)+p(OCA)，与《01-字段说明》高风险口径一致

影像分支的统计编码为「可替换基线」——换成 BiomedCLIP/DINOv3 特征后，
只需把 image_features 的输出维度对齐，其余训练/推理逻辑不变。
"""

import os
from datetime import datetime, timezone

import joblib
import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .features import IMAGE_FEATURE_NAMES, SYMPTOM_FEATURE_NAMES

CLASSES = ["Normal", "OLK", "OLP", "OSF", "OCA"]
RISK_CLASSES = ("OLK", "OSF", "OCA")
MODEL_VERSION = "0.1.0"


def _full_probs(model, X: np.ndarray) -> np.ndarray:
    """把分支模型的概率补齐到固定的 5 类顺序。"""
    probs = model.predict_proba(X)
    full = np.zeros((X.shape[0], len(CLASSES)))
    for j, c in enumerate(model.classes_):
        full[:, int(c)] = probs[:, j]
    return full


def _softmax(logits: np.ndarray, T: float = 1.0) -> np.ndarray:
    z = logits / max(T, 1e-6)
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _aligned_logits(model, X: np.ndarray) -> np.ndarray:
    """把 sklearn 决策函数补齐到固定 5 类顺序（便于温度缩放）。"""
    d = model.decision_function(X)
    if d.ndim == 1:
        d = np.column_stack([-d, d])
    full = np.full((X.shape[0], len(CLASSES)), -1e9)
    for j, c in enumerate(model.classes_):
        full[:, int(c)] = d[:, j]
    return full


def risk_prob(probs: np.ndarray) -> np.ndarray:
    idx = [CLASSES.index(c) for c in RISK_CLASSES]
    return probs[..., idx].sum(axis=-1)


class FusionModel:
    def __init__(self, img_scaler, sym_scaler, img_model, sym_model, fusion_model,
                 meta, temperature: float = 1.0):
        self.img_scaler = img_scaler
        self.sym_scaler = sym_scaler
        self.img_model = img_model
        self.sym_model = sym_model
        self.fusion_model = fusion_model
        self.meta = meta
        self.temperature = float(temperature)

    # ---------- 训练 ----------
    @classmethod
    def fit(cls, X_img: np.ndarray, X_sym: np.ndarray, y: np.ndarray,
            meta: dict | None = None) -> "FusionModel":
        img_scaler = StandardScaler().fit(X_img)
        sym_scaler = StandardScaler().fit(X_sym)
        z_img = img_scaler.transform(X_img)
        z_sym = sym_scaler.transform(X_sym)

        # C=0.1：合成数据高度可分，强正则让概率更保守（避免 0/1 饱和输出，
        # 与“辅助提示而非确诊”的产品口径一致），代价是训练拟合略降。
        img_model = LogisticRegression(max_iter=3000, C=0.1).fit(z_img, y)
        sym_model = LogisticRegression(max_iter=3000, C=0.1).fit(z_sym, y)
        fusion_model = LogisticRegression(max_iter=5000, C=0.1).fit(
            np.hstack([z_img, z_sym]), y)

        meta = dict(meta or {})
        meta.update({
            "version": MODEL_VERSION,
            "classes": CLASSES,
            "img_dim": int(X_img.shape[1]),
            "sym_dim": int(X_sym.shape[1]),
            "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "image_feature_mean": X_img.mean(axis=0).tolist(),
            "not_for_clinical": True,
        })
        return cls(img_scaler, sym_scaler, img_model, sym_model, fusion_model, meta)

    # ---------- 概率校准 ----------
    def calibrate(self, X_img: np.ndarray, X_sym: np.ndarray, y: np.ndarray) -> float:
        """在验证集上做温度缩放：只改变概率尺度，不改变 argmax 与准确率。"""
        z = np.hstack([self.img_scaler.transform(X_img), self.sym_scaler.transform(X_sym)])
        logits = _aligned_logits(self.fusion_model, z)
        y = np.asarray(y, dtype=int)

        def nll(log_t: float) -> float:
            p = _softmax(logits, np.exp(log_t))
            return float(-np.mean(np.log(np.clip(p[np.arange(len(y)), y], 1e-12, 1.0))))

        res = minimize_scalar(nll, bounds=(-1.0, 3.5), method="bounded")
        self.temperature = float(np.exp(res.x))
        self.meta["temperature"] = round(self.temperature, 4)
        return self.temperature

    # ---------- 推理 ----------
    def predict_proba(self, X_img: np.ndarray, X_sym: np.ndarray) -> np.ndarray:
        z = np.hstack([self.img_scaler.transform(X_img), self.sym_scaler.transform(X_sym)])
        return _softmax(_aligned_logits(self.fusion_model, z), self.temperature)

    def predict_proba_image_only(self, X_img: np.ndarray) -> np.ndarray:
        return _full_probs(self.img_model, self.img_scaler.transform(X_img))

    def predict_proba_symptom_only(self, X_sym: np.ndarray) -> np.ndarray:
        return _full_probs(self.sym_model, self.sym_scaler.transform(X_sym))

    # ---------- 解释 ----------
    def explain(self, x_img: np.ndarray, x_sym: np.ndarray) -> dict:
        probs = self.predict_proba(np.asarray([x_img]), np.asarray([x_sym]))[0]
        top = int(np.argmax(probs))
        z = np.concatenate([self.img_scaler.transform(np.asarray([x_img]))[0],
                            self.sym_scaler.transform(np.asarray([x_sym]))[0]])
        coef = self.fusion_model.coef_[top]
        contrib = coef * z
        n_img = len(IMAGE_FEATURE_NAMES)
        img_c, sym_c = contrib[:n_img], contrib[n_img:]

        def top_k(names, values, k=5):
            idx = np.argsort(-np.abs(values))[:k]
            return [{"feature": names[i], "contribution": round(float(values[i]), 4)} for i in idx]

        return {
            "top_class": CLASSES[top],
            "top_class_score": round(float(probs[top]), 4),
            "image_contribution": round(float(img_c.sum()), 4),
            "symptom_contribution": round(float(sym_c.sum()), 4),
            "top_image_features": top_k(IMAGE_FEATURE_NAMES, img_c),
            "top_symptom_features": top_k(SYMPTOM_FEATURE_NAMES, sym_c),
        }

    # ---------- 持久化 ----------
    def save(self, path: str) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        joblib.dump(self, path)
        return path

    @classmethod
    def load(cls, path: str) -> "FusionModel":
        obj = joblib.load(path)
        if not isinstance(obj, FusionModel):
            raise TypeError(f"{path} 不是 FusionModel 产物")
        return obj
