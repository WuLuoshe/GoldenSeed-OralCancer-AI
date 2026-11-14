"""
从OPMD数据生成模拟多时点追踪数据集。
- 40个pHash多图簇 → 真实同源对
- 单图 → 做轻微亮度/对比度/缩放扰动，模拟"同一病灶复查"
输出: data/track_db.json
      data/simulated/*.jpg
OPMD 数据集根由环境变量 OPMD_ROOT 指定。
"""
import json
import os
import random
from pathlib import Path
from PIL import Image, ImageEnhance, ImageFilter
from collections import defaultdict

random.seed(42)

ROOT = Path(__file__).resolve().parent.parent
_OPMD = Path(os.environ.get("OPMD_ROOT", ""))
OPMD_INDEX = _OPMD / "datasets" / "opmd" / "index.json"
OPMD_IMG_ROOT = _OPMD / "datasets" / "opmd" / "raw" / "mouth_data"
OUT_DIR = ROOT / "data" / "simulated"
OUT_DIR.mkdir(parents=True, exist_ok=True)
DB = ROOT / "data" / "track_db.json"

CLASS_NAMES = ["Normal", "OLK", "OLP", "OSF", "OCA"]


def perturb(img: Image.Image, variant: int) -> Image.Image:
    """对img做轻微扰动模拟复查：亮度/对比度/小缩放/模糊。"""
    img = img.convert("RGB")
    # 随机亮度 ±15%
    img = ImageEnhance.Brightness(img).enhance(random.uniform(0.85, 1.15))
    # 随机对比度 ±15%
    img = ImageEnhance.Contrast(img).enhance(random.uniform(0.85, 1.15))
    # 随机轻微缩放 ±5%
    if variant % 2 == 0:
        w, h = img.size
        s = random.uniform(0.95, 1.05)
        img = img.resize((int(w*s), int(h*s)))
        # 裁回原尺寸
        w2, h2 = img.size
        left = (w2 - w) // 2; top = (h2 - h) // 2
        img = img.crop((left, top, left+w, top+h))
    return img


def main():
    idx = json.load(open(OPMD_INDEX, encoding="utf-8"))
    items = idx["items"]
    clusters = idx["cluster"]

    # 按cluster分组
    cl_groups = defaultdict(list)
    for i, c in enumerate(clusters):
        cl_groups[c].append(i)

    db = {"patients": []}
    p_counter = 0
    l_counter = 0

    def new_patient():
        nonlocal p_counter
        p_counter += 1
        return f"P{p_counter:04d}"

    def new_lesion(pid):
        nonlocal l_counter
        l_counter += 1
        return f"{pid}-L{(l_counter % 100):02d}"

    # 1) 多图簇 → 真实时间序列
    for c, idxs in cl_groups.items():
        if len(idxs) < 2:
            continue
        pid = new_patient()
        it0 = items[idxs[0]]
        cat = CLASS_NAMES[int(it0["label"]) - 1]
        lid = new_lesion(pid)
        timepoints = []
        for k, ii in enumerate(idxs):
            it = items[ii]
            src = OPMD_IMG_ROOT / it["path"]
            out_name = f"{pid}_{lid}_T{k+1:02d}.jpg"
            Image.open(src).convert("RGB").save(OUT_DIR / out_name, quality=92)
            timepoints.append({
                "t_id": f"T{k+1:02d}",
                "timestamp": f"2025-{(k+3):02d}-15",
                "image_path": f"data/simulated/{out_name}",
                "label": int(it["label"]),
                "quality": {"angle": "ok", "lighting": "ok", "scale": "ok"},
            })
        db["patients"].append({
            "patient_id": pid,
            "lesions": [{"lesion_id": lid, "category": cat, "timepoints": timepoints}],
        })

    # 2) 单图 → 扰动生成2时点（baseline + 1次复查）
    single_idxs = [i for i, c in enumerate(clusters) if cl_groups[c] == [i]]
    # 选100个单图做扰动对，覆盖5类
    by_cls = defaultdict(list)
    for i in single_idxs:
        by_cls[int(items[i]["label"])].append(i)
    chosen = []
    for lab in range(1, 6):
        random.shuffle(by_cls[lab])
        chosen.extend(by_cls[lab][:20])  # 每类20个，共100个
    random.shuffle(chosen)

    for n, ii in enumerate(chosen):
        it = items[ii]
        pid = new_patient()
        cat = CLASS_NAMES[int(it["label"]) - 1]
        lid = new_lesion(pid)
        src = OPMD_IMG_ROOT / it["path"]
        img0 = Image.open(src).convert("RGB")
        # t1 原图
        out1 = f"{pid}_{lid}_T01.jpg"
        img0.save(OUT_DIR / out1, quality=92)
        # t2 扰动
        img1 = perturb(img0, n)
        out2 = f"{pid}_{lid}_T02.jpg"
        img1.save(OUT_DIR / out2, quality=92)
        db["patients"].append({
            "patient_id": pid,
            "lesions": [{
                "lesion_id": lid,
                "category": cat,
                "timepoints": [
                    {"t_id": "T01", "timestamp": "2025-01-15",
                     "image_path": f"data/simulated/{out1}",
                     "label": int(it["label"]),
                     "quality": {"angle": "ok", "lighting": "ok", "scale": "ok"}},
                    {"t_id": "T02", "timestamp": "2025-04-15",
                     "image_path": f"data/simulated/{out2}",
                     "label": int(it["label"]),
                     "quality": {"angle": "ok", "lighting": "ok", "scale": "ok"}},
                ],
            }],
        })

    json.dump(db, open(DB, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    n_patients = len(db["patients"])
    n_lesions = sum(len(p["lesions"]) for p in db["patients"])
    n_tp = sum(len(l["timepoints"]) for p in db["patients"] for l in p["lesions"])
    print(f"patients: {n_patients}, lesions: {n_lesions}, timepoints: {n_tp}")
    print(f"db -> {DB}")
    print(f"images -> {OUT_DIR} ({len(list(OUT_DIR.glob('*.jpg')))} files)")


if __name__ == "__main__":
    main()
