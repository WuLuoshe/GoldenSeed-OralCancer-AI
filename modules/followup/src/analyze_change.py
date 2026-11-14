"""
变化分析baseline：对配准后的相邻时点对，计算像素级/颜色级/几何级变化量。
严格区分"真实变化"与"光照/角度/尺度"伪变化（任务书红线：像素变化≠肿瘤生长）。
输出：outputs/change/change_report.json
"""
import json
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent  # modules/followup
DB = ROOT / "data" / "track_db.json"
IMG = ROOT
REG = ROOT / "outputs" / "registration"
OUT = ROOT / "outputs" / "change"
OUT.mkdir(parents=True, exist_ok=True)


def ecc_align(img0, img1):
    g0 = cv2.cvtColor(img0, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        cc, warp = cv2.findTransformECC(g0, g1, warp, cv2.MOTION_AFFINE, criteria, None, 5)
    except cv2.error:
        return None, None, 0.0
    h, w = g0.shape
    warped = cv2.warpAffine(img1, warp, (w, h), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    g1w = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gain = float(np.corrcoef(g0.ravel(), g1w.ravel())[0, 1])
    return warped, warp, gain


def change_metrics(img0, img1w, warp):
    """返回变化指标字典。"""
    # 几何：warp矩阵的scale行列式
    scale = float(np.sqrt(np.linalg.det(warp[:, :2])))
    # 光照：V通道均值
    v0 = cv2.cvtColor(img0, cv2.COLOR_BGR2HSV)[:, :, 2].mean()
    v1 = cv2.cvtColor(img1w, cv2.COLOR_BGR2HSV)[:, :, 2].mean()
    lightness_delta = float(v1 - v0)
    # 颜色：LAB均值
    lab0 = cv2.cvtColor(img0, cv2.COLOR_BGR2LAB).astype(np.float32).mean(axis=(0, 1))
    lab1 = cv2.cvtColor(img1w, cv2.COLOR_BGR2LAB).astype(np.float32).mean(axis=(0, 1))
    color_deltaE = float(np.linalg.norm(lab1 - lab0))
    # 像素差值（配准后）
    diff = cv2.absdiff(img0, img1w)
    diff_gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    diff_mean = float(diff_gray.mean())
    diff_p95 = float(np.percentile(diff_gray, 95))
    # 可靠性标记：scale偏离1太远 / 亮度变化太大 / ECC增益低
    flags = []
    if abs(scale - 1.0) > 0.15:
        flags.append("scale_unreliable")
    if abs(lightness_delta) > 30:
        flags.append("lighting_unreliable")
    return {
        "scale": round(scale, 3),
        "lightness_delta": round(lightness_delta, 1),
        "color_deltaE": round(color_deltaE, 2),
        "pixel_diff_mean": round(diff_mean, 2),
        "pixel_diff_p95": round(diff_p95, 2),
        "unreliable_flags": flags,
    }


def main():
    db = json.load(open(DB, encoding="utf-8"))
    report = []
    for p in db["patients"]:
        for l in p["lesions"]:
            tps = l["timepoints"]
            for k in range(len(tps) - 1):
                img0 = cv2.imread(str(IMG / tps[k]["image_path"]))
                img1 = cv2.imread(str(IMG / tps[k+1]["image_path"]))
                img1 = cv2.resize(img1, (img0.shape[1], img0.shape[0]))
                img1w, warp, gain = ecc_align(img0, img1)
                if img1w is None:
                    report.append({"lesion": l["lesion_id"], "pair": f"{k}-{k+1}",
                                   "ecc_gain": 0.0, "status": "align_failed"})
                    continue
                m = change_metrics(img0, img1w, warp)
                m.update({"lesion": l["lesion_id"], "pair": f"{k}-{k+1}",
                          "ecc_gain": round(gain, 4),
                          "baseline_label": tps[k].get("label", "?"),
                          "followup_label": tps[k+1].get("label", "?")})
                report.append(m)

    # 汇总：按unreliable_flag分类
    n_total = len(report)
    n_align_fail = sum(1 for r in report if r.get("status") == "align_failed")
    n_unreliable = sum(1 for r in report if r.get("unreliable_flags"))
    n_clean = n_total - n_align_fail - n_unreliable
    summary = {
        "total_pairs": n_total,
        "align_failed": n_align_fail,
        "unreliable(lighting/scale)": n_unreliable,
        "clean_measurable": n_clean,
        "pairs": report,
    }
    json.dump(summary, open(OUT / "change_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"total={n_total} align_fail={n_align_fail} unreliable={n_unreliable} clean={n_clean}")
    print(f"-> {OUT / 'change_report.json'}")


if __name__ == "__main__":
    main()
