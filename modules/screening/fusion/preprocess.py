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
IMG_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")


class ImageError(ValueError):
    """影像不可用（读取失败 / 尺寸过小 / 格式不支持 / 路径越界）。"""


def resolve_within(path: str, root: str) -> str:
    """把 path 解析到 root 之内，越界（含 `..` 与符号链接逃逸）直接拒绝。

    相对路径按 root 解析；绝对路径必须落在 root 之下。返回解析后的真实绝对路径。
    """
    root_abs = os.path.realpath(root)
    target = path if os.path.isabs(path) else os.path.join(root_abs, path)
    target_abs = os.path.realpath(target)
    try:
        common = os.path.commonpath([root_abs, target_abs])
    except ValueError:  # Windows 上不同盘符会抛 ValueError
        raise ImageError("影像路径不在允许目录内") from None
    if os.path.normcase(common) != os.path.normcase(root_abs):
        raise ImageError("影像路径不在允许目录内（只接受 image_root 之下的文件或 base64/data URI）")
    return target_abs


def _looks_like_path(src: str) -> bool:
    """区分本地路径与 URL/base64。

    base64 字母表含 '/'，所以不能只看有无分隔符；用「绝对路径 / 影像后缀 / 真实存在」
    三个较强信号判定，避免把 base64 误当路径去做目录校验。
    """
    low = src.strip().lower()
    if low.startswith(("data:", "http://", "https://")):
        return False
    if os.path.isabs(src) or low.endswith(IMG_SUFFIXES):
        return True
    if low.startswith(("./", "../", ".\\", "..\\")):  # 显式相对路径（含 .. 逃逸尝试）
        return True
    return os.path.exists(src)


def load_image(src: str, root: str | None = None) -> Image.Image:
    """支持三种输入：本地路径、data URI（data:image/...;base64,xxx）、原始 base64。

    root 非空时，本地路径必须位于 root 之内（见 resolve_within）；HTTP(S) URL 不支持，
    需由调用方先下载为字节或 base64。
    """
    try:
        if isinstance(src, str) and src.startswith("data:image"):
            raw = base64.b64decode(src.split(",", 1)[1])
            img = Image.open(io.BytesIO(raw))
        elif isinstance(src, str) and (_looks_like_path(src) or os.path.exists(src)):
            target = resolve_within(src, root) if root else src
            if not os.path.exists(target):
                raise ImageError(f"影像不存在: {src[:120]}")
            img = Image.open(target)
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
