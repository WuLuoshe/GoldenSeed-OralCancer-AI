"""
病灶画框可视化demo
================
对 track_db 里每张图：
1. LAB阈值找异常区域（红斑a*>140 或 白斑L*>180）
2. 取最大连通域的bbox
3. 原图上画绿框 + 标注预测类别/risk_prob
4. 保存到 outputs/detection/

用法: python src/detect_visualize.py
"""
import json
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent  # modules/followup
DB = ROOT / "data" / "track_db.json"
OUT = ROOT / "outputs" / "detection"
OUT.mkdir(parents=True, exist_ok=True)

CLASS_COLORS = {
    "Normal": (0, 255, 0),    # 绿
    "OLK": (0, 165, 255),     # 橙
    "OLP": (255, 0, 255),     # 紫
    "OSF": (0, 255, 255),     # 黄
    "OCA": (0, 0, 255),       # 红
}


def find_lesion_bbox(img_bgr):
    """LAB阈值找异常区域，返回 (x1,y1,x2,y2) 或 None。"""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    L, a, _ = cv2.split(lab)
    mask = cv2.bitwise_or(
        (a > 155).astype(np.uint8) * 255,   # 红斑（提高阈值，避免正常粉色黏膜）
        (L > 190).astype(np.uint8) * 255,   # 白斑
    )
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if n <= 1:
        return None
    h_img, w_img = img_bgr.shape[:2]
    img_area = h_img * w_img
    # 取面积适中的最大连通域（排除过大的全图黏膜和过小的噪声）
    candidates = []
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < 500 or area > img_area * 0.15:
            continue
        candidates.append((area, i))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    biggest = candidates[0][1]
    x = int(stats[biggest, cv2.CC_STAT_LEFT])
    y = int(stats[biggest, cv2.CC_STAT_TOP])
    w = int(stats[biggest, cv2.CC_STAT_WIDTH])
    h = int(stats[biggest, cv2.CC_STAT_HEIGHT])
    pad_x = int(w * 0.15); pad_y = int(h * 0.15)
    x1 = max(0, x - pad_x); y1 = max(0, y - pad_y)
    x2 = min(w_img, x + w + pad_x); y2 = min(h_img, y + h + pad_y)
    return x1, y1, x2, y2


def main():
    db = json.load(open(DB, encoding="utf-8"))
    n_boxed = 0
    n_nobox = 0
    for p in db["patients"]:
        for l in p["lesions"]:
            for tp in l["timepoints"]:
                img = cv2.imread(str(ROOT / tp["image_path"]))
                if img is None:
                    continue
                ann = tp.get("annotation", {})
                cls = ann.get("pred_class_name", "?")
                risk = ann.get("risk_prob", 0)
                bbox = find_lesion_bbox(img)
                color = CLASS_COLORS.get(cls, (255, 255, 255))
                # 只对高风险图(risk>=0.5)画框，Normal图不画
                if risk >= 0.5 and bbox:
                    x1, y1, x2, y2 = bbox
                    cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)
                    n_boxed += 1
                else:
                    n_nobox += 1
                # 标签
                label = f"{cls} risk={risk:.2f}"
                cv2.putText(img, label, (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                stem = Path(tp["image_path"]).stem
                cv2.imwrite(str(OUT / f"{stem}.jpg"), img)

    print(f"boxed: {n_boxed}, no_box: {n_nobox}, total: {n_boxed+n_nobox}")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
