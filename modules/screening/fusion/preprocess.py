# -*- coding: utf-8 -*-
"""影像预处理：加载（路径 / data URI / 原始 base64）、EXIF 校正、统一缩放。

设计：预处理输出 224×224 RGB 数组，与后续骨干模型（BiomedCLIP/DINOv3 等）的
输入口径保持一致；当前融合基线直接使用该数组做统计特征，不额外归一化。
"""

import base64
import io
import os

import numpy as np
from PIL import Image, ImageOps

TARGET_SIZE = 224
MIN_SIDE = 32


class ImageError(ValueError):
    """影像不可用（读取失败 / 尺寸过小 / 格式不支持）。"""


def load_image(src: str) -> Image.Image:
    """支持三种输入：本地路径、data URI（data:image/...;base64,xxx）、原始 base64。"""
    try:
        if isinstance(src, str) and src.startswith("data:image"):
            raw = base64.b64decode(src.split(",", 1)[1])
            img = Image.open(io.BytesIO(raw))
        elif isinstance(src, str) and os.path.exists(src):
            img = Image.open(src)
        elif isinstance(src, str):
            # 兜底按原始 base64 处理（长度太短直接报错，避免误把路径当编码）
            if len(src) < 64:
                raise ImageError(f"影像不存在或格式不支持: {src[:40]}")
            img = Image.open(io.BytesIO(base64.b64decode(src)))
        else:
            raise ImageError("影像输入必须是路径或 base64 字符串")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except ImageError:
        raise
    except Exception as exc:  # 统一的影像错误，便于接口返回 422
        raise ImageError(f"影像读取失败: {exc}") from exc

    if min(img.size) < MIN_SIDE:
        raise ImageError(f"影像尺寸过小: {img.size}，短边需 ≥ {MIN_SIDE}px")
    return img


def to_array(img: Image.Image, size: int = TARGET_SIZE) -> np.ndarray:
    """缩放为 size×size RGB（uint8），供特征提取或骨干模型使用。"""
    return np.asarray(img.resize((size, size), Image.Resampling.BILINEAR))


def preprocess(src: str, size: int = TARGET_SIZE) -> np.ndarray:
    return to_array(load_image(src), size)
