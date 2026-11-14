"""
ECC图像配准：把timepoint[k+1]对齐到timepoint[k]。
输出：配准后图、变换矩阵、ECC增益、差值热力图。
用法: python src\register.py
"""
import json
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent  # modules/followup
DB = ROOT / "data" / "track_db.json"
IMG = ROOT  # image_path 形如 "data/simulated/xxx.jpg"，相对于项目根
OUT = ROOT / "outputs" / "registration"
OUT.mkdir(parents=True, exist_ok=True)


def ecc_align(img0_bgr, img1_bgr):
    """返回 (warped_img1, warp_matrix, ecc_gain, reliable)。"""
    g0 = cv2.cvtColor(img0_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    g1 = cv2.cvtColor(img1_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        cc, warp = cv2.findTransformECC(g0, g1, warp, cv2.MOTION_AFFINE, criteria, None, 5)
    except cv2.error as e:
        return None, None, 0.0, False
    h, w = g0.shape
    warped = cv2.warpAffine(img1_bgr, warp, (w, h),
                            flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    # ECC增益: 配准后相关系数
    g1w = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gain = float(np.corrcoef(g0.ravel(), g1w.ravel())[0, 1])
    reliable = gain > 0.85  # 经验阈值
    return warped, warp, gain, reliable


def main():
    db = json.load(open(DB, encoding="utf-8"))
    results = []
    n_ok = 0
    for p in db["patients"]:
        for l in p["lesions"]:
            tps = l["timepoints"]
            for k in range(len(tps) - 1):
                f0 = IMG / tps[k]["image_path"]
                f1 = IMG / tps[k+1]["image_path"]
                img0 = cv2.imread(str(f0))
                img1 = cv2.imread(str(f1))
                if img0 is None or img1 is None:
                    continue
                # resize统一尺寸
                img1 = cv2.resize(img1, (img0.shape[1], img0.shape[0]))
                warped, warp, gain, reliable = ecc_align(img0, img1)
                if warped is None:
                    results.append({"lesion": l["lesion_id"], "pair": f"{k}-{k+1}",
                                    "ecc": 0.0, "reliable": False, "error": "ECC failed"})
                    continue
                # 保存可视化：左img0，中warped_img1，右diff
                diff = cv2.absdiff(img0, warped)
                vis = np.hstack([img0, warped, diff])
                vis_path = OUT / f"{l['lesion_id']}_{k}{k+1}.jpg"
                cv2.imwrite(str(vis_path), vis)
                results.append({
                    "lesion": l["lesion_id"], "pair": f"{k}-{k+1}",
                    "ecc_gain": round(gain, 4), "reliable": reliable,
                    "vis": str(vis_path.relative_to(ROOT)),
                })
                if reliable: n_ok += 1

    summary = {
        "total_pairs": len(results),
        "reliable_pairs": n_ok,
        "reliability_rate": round(n_ok / max(len(results), 1), 3),
        "pairs": results,
    }
    json.dump(summary, open(OUT / "registration_summary.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"pairs: {len(results)}, reliable: {n_ok} ({summary['reliability_rate']*100:.1f}%)")
    print(f"visualizations -> {OUT}")


if __name__ == "__main__":
    main()
