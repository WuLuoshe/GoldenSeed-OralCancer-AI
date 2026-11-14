"""
病灶mask分割 + 生长率估计
========================
策略（无人工mask GT的粗baseline）：
1. LAB颜色空间阈值：a*偏红（红斑/OLP/OLK）或 L*异常亮（白斑/OSF）
2. 取最大连通域作为病灶mask，输出面积/质心/bbox
3. 相邻时点ECC配准后比较mask面积变化率
4. 严格过滤：配准unreliable（光照/尺度flag）或mask面积过小(<500px)时，生长率标记"不可信"
5. 只在annotation.pred非Normal的病灶上算生长率

输出：outputs/growth/growth_report.json
红线：像素变化≠肿瘤生长。本输出只是"颜色异常区域的面积变化"，不能直接当临床结论。
"""
import json
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent  # modules/followup
DB = ROOT / "data" / "track_db.json"
IMG = ROOT
CHANGE = ROOT / "outputs" / "change" / "change_report.json"
OUT = ROOT / "outputs" / "growth"
OUT.mkdir(parents=True, exist_ok=True)


def ecc_align(img0, img1):
    g0 = cv2.cvtColor(img0, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        _, warp = cv2.findTransformECC(g0, g1, warp, cv2.MOTION_AFFINE, criteria, None, 5)
    except cv2.error:
        return None, 0.0
    h, w = g0.shape
    warped = cv2.warpAffine(img1, warp, (w, h), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    g1w = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gain = float(np.corrcoef(g0.ravel(), g1w.ravel())[0, 1])
    return warped, gain


def segment_lesion(img_bgr):
    """LAB阈值粗分割：返回 mask, area, centroid, bbox。"""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    L, a, b = cv2.split(lab)
    # 红斑：a*偏红（a>135，OpenCV LAB a范围0-255，128是中性灰）
    red_mask = (a > 140).astype(np.uint8) * 255
    # 白斑：L*偏亮但不是镜面高光（L>180）
    white_mask = (L > 180).astype(np.uint8) * 255
    mask = cv2.bitwise_or(red_mask, white_mask)
    # 形态学开闭运算去噪
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    # 最大连通域
    n, labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
    if n <= 1:
        return mask, 0, (0, 0), (0, 0, 0, 0)
    # 跳过背景(0)，取最大
    areas = stats[1:, cv2.CC_STAT_AREA]
    biggest = 1 + int(np.argmax(areas))
    area = int(stats[biggest, cv2.CC_STAT_AREA])
    centroid = (float(cents[biggest][0]), float(cents[biggest][1]))
    x = int(stats[biggest, cv2.CC_STAT_LEFT])
    y = int(stats[biggest, cv2.CC_STAT_TOP])
    w = int(stats[biggest, cv2.CC_STAT_WIDTH])
    h = int(stats[biggest, cv2.CC_STAT_HEIGHT])
    # 只保留最大连通域
    final_mask = (labels == biggest).astype(np.uint8) * 255
    return final_mask, area, centroid, (x, y, w, h)


def main():
    db = json.load(open(DB, encoding="utf-8"))
    change = json.load(open(CHANGE, encoding="utf-8"))
    change_map = {(p["lesion"], p["pair"]): p for p in change["pairs"]}

    report = []
    for p in db["patients"]:
        for l in p["lesions"]:
            tps = l["timepoints"]
            # 先对每个时间点分割
            seg_results = []
            for tp in tps:
                img = cv2.imread(str(IMG / tp["image_path"]))
                if img is None:
                    seg_results.append(None)
                    continue
                mask, area, centroid, bbox = segment_lesion(img)
                seg_results.append({
                    "area_px": area,
                    "centroid": [round(centroid[0], 1), round(centroid[1], 1)],
                    "bbox": list(bbox),
                })
                # 存mask可视化
                vis = img.copy()
                vis[mask > 0] = [0, 0, 255]  # 红叠
                cv2.imwrite(str(OUT / f"mask_{Path(tp['image_path']).stem}.jpg"),
                            cv2.addWeighted(img, 0.6, vis, 0.4, 0))

            # 相邻时点比较
            for k in range(len(tps) - 1):
                if seg_results[k] is None or seg_results[k+1] is None:
                    continue
                a0 = seg_results[k]["area_px"]
                a1 = seg_results[k+1]["area_px"]
                # 太小不可信
                if a0 < 500 or a1 < 500:
                    growth_rate = None
                    reliable = False
                    reason = "mask_too_small"
                else:
                    growth_rate = round((a1 - a0) / a0, 4)
                    # 配准可靠性
                    chg = change_map.get((l["lesion_id"], f"{k}-{k+1}"), {})
                    flags = chg.get("unreliable_flags", [])
                    if flags:
                        reliable = False
                        reason = ";".join(flags)
                    else:
                        reliable = True
                        reason = "ok"
                # 只在非Normal病灶上标记生长
                ann0 = tps[k].get("annotation", {})
                is_risk = ann0.get("risk_prob", 0) >= 0.5
                report.append({
                    "lesion": l["lesion_id"],
                    "pair": f"{k}-{k+1}",
                    "area_t0": a0,
                    "area_t1": a1,
                    "growth_rate": growth_rate,
                    "reliable": reliable,
                    "reason": reason,
                    "is_risk_lesion": is_risk,
                    "pred_t0": ann0.get("pred_class_name", "?"),
                })

    # 汇总
    n_total = len(report)
    n_reliable_growth = sum(1 for r in report if r["reliable"] and r["is_risk_lesion"])
    n_growing = sum(1 for r in report if r["reliable"] and r["is_risk_lesion"]
                    and r["growth_rate"] is not None and r["growth_rate"] > 0.1)
    n_shrinking = sum(1 for r in report if r["reliable"] and r["is_risk_lesion"]
                      and r["growth_rate"] is not None and r["growth_rate"] < -0.1)
    summary = {
        "note": "面积变化基于LAB颜色阈值粗mask，非临床诊断。",
        "total_pairs": n_total,
        "reliable_risk_pairs": n_reliable_growth,
        "growing(>10%)": n_growing,
        "shrinking(<-10%)": n_shrinking,
        "pairs": report,
    }
    json.dump(summary, open(OUT / "growth_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"total={n_total} reliable_risk={n_reliable_growth} growing={n_growing} shrinking={n_shrinking}")
    print(f"-> {OUT / 'growth_report.json'}")


if __name__ == "__main__":
    main()
