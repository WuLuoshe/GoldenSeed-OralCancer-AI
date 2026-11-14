"""
动态追踪模块 —— 对外接口封装
============================
提供一个可被前端 / 分诊模块调用的核心函数：

    track(baseline_path, followup_path, lesion_id) -> dict

流程：读图 -> ECC仿射配准 -> 变化指标 -> 生成对比图 -> 返回结构化结果。

输入（上游：张斌的病变识别结果 + 影像）；
输出（给前端展示 + 给杨人杰分诊）：配准状态、变化指标、可靠性标记、对比图路径，
以及对齐团队契约的追踪视图 / 分诊输入块（见 contracts.py）。

注意：
- 像素变化 ≠ 肿瘤生长。只有 reliability.measurable=true 的指标才能进入趋势判断。
- 病灶面积/生长率待张斌的检测框（bbox/mask）到位后接入，当前不输出可信面积指标。
"""
import json
from pathlib import Path
import cv2
import numpy as np

import contracts as C

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "track_db.json"
OUT = ROOT / "outputs" / "tracker"
OUT.mkdir(parents=True, exist_ok=True)

# 可靠性阈值（经验值，可在联调时调整）
ECC_RELIABLE = 0.85        # 配准相关系数下限
SCALE_TOL = 0.15           # 尺度偏离 1 的容差
LIGHT_TOL = 30.0           # 亮度变化容差（0-255）


def _ecc_align(img0, img1):
    """ECC 仿射配准。返回 (warped, warp, ecc_gain)；失败返回 (None, None, 0.0)。"""
    g0 = cv2.cvtColor(img0, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        _, warp = cv2.findTransformECC(g0, g1, warp, cv2.MOTION_AFFINE, criteria, None, 5)
    except cv2.error:
        return None, None, 0.0
    h, w = g0.shape
    warped = cv2.warpAffine(img1, warp, (w, h),
                            flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    g1w = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gain = float(np.corrcoef(g0.ravel(), g1w.ravel())[0, 1])
    return warped, warp, gain


def _change_metrics(img0, img1w, warp):
    """配准后图像的几何/光照/颜色/像素变化指标。"""
    scale = float(np.sqrt(np.linalg.det(warp[:, :2])))
    v0 = cv2.cvtColor(img0, cv2.COLOR_BGR2HSV)[:, :, 2].mean()
    v1 = cv2.cvtColor(img1w, cv2.COLOR_BGR2HSV)[:, :, 2].mean()
    lightness_delta = float(v1 - v0)
    lab0 = cv2.cvtColor(img0, cv2.COLOR_BGR2LAB).astype(np.float32).mean(axis=(0, 1))
    lab1 = cv2.cvtColor(img1w, cv2.COLOR_BGR2LAB).astype(np.float32).mean(axis=(0, 1))
    color_deltaE = float(np.linalg.norm(lab1 - lab0))
    diff = cv2.absdiff(img0, img1w)
    diff_gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    return {
        "scale": round(scale, 3),
        "lightness_delta": round(lightness_delta, 1),
        "color_deltaE": round(color_deltaE, 2),
        "pixel_diff_mean": round(float(diff_gray.mean()), 2),
        "pixel_diff_p95": round(float(np.percentile(diff_gray, 95)), 2),
    }


def _geo_reliability(metrics, ecc_gain):
    """几何/光照层面的可靠性，返回 (measurable, flags)。"""
    flags = []
    if ecc_gain < ECC_RELIABLE:
        flags.append("align_unreliable")
    if abs(metrics["scale"] - 1.0) > SCALE_TOL:
        flags.append("scale_unreliable")
    if abs(metrics["lightness_delta"]) > LIGHT_TOL:
        flags.append("lighting_unreliable")
    return (len(flags) == 0), flags


def track(baseline_path, followup_path, lesion_id="unknown", pair="0-1",
          patient_id=None, visit_t0=None, visit_t1=None,
          annotation_t0=None, annotation_t1=None, save_vis=True):
    """
    单对病灶多时点对比。

    参数
    ----
    baseline_path : str/Path   基线影像路径（相对项目根或绝对路径）
    followup_path : str/Path   复查影像路径
    lesion_id : str            病灶ID（与上游患者/病灶ID体系对齐）
    pair : str                 时点对编号，如 "0-1"
    patient_id : str           患者ID（本地 P0001；输出归一化为团队 P-0001）
    visit_t0 / visit_t1 : str|int  两侧访视ID（对应 screening_db.visit.vid），可空
    annotation_t0 / annotation_t1 : dict|None
        上游识别结果。可传张斌 /predict 原始响应，或本地占位 annotation；
        内部经 contracts.normalize_annotation 归一化。
    save_vis : bool            是否保存配准图/差值图

    返回
    ----
    dict  结构化结果（schema 见 接口输出规范.md）
    """
    f0 = Path(baseline_path)
    f1 = Path(followup_path)
    if not f0.is_absolute():
        f0 = ROOT / f0
    if not f1.is_absolute():
        f1 = ROOT / f1
    img0 = cv2.imread(str(f0))
    img1 = cv2.imread(str(f1))

    # 上游识别结果归一化（两种来源兼容）
    view0 = C.normalize_annotation(annotation_t0)
    view1 = C.normalize_annotation(annotation_t1)
    usable0, flags0 = C.annotation_usable(view0)
    usable1, flags1 = C.annotation_usable(view1)
    ann_flags = flags0 + flags1

    base = {
        "lesion_id": lesion_id,
        "patient_id": C.to_team_pid(patient_id),
        "pair": pair,
        "visits": {"t0": visit_t0, "t1": visit_t1},
        "annotation_t0": view0,
        "annotation_t1": view1,
    }

    if img0 is None or img1 is None:
        base.update({
            "status": "image_missing",
            "registration": None,
            "metrics": None,
            "reliability": {"measurable": False,
                            "unreliable_flags": ["image_missing"] + ann_flags},
            "visualization": None,
        })
        base["tracking_view"] = C.build_tracking_view(base)
        base["triage_input"] = C.build_triage_input(base)
        return base

    img1 = cv2.resize(img1, (img0.shape[1], img0.shape[0]))
    warped, warp, gain = _ecc_align(img0, img1)

    if warped is None:
        base.update({
            "status": "align_failed",
            "registration": {"ecc_gain": 0.0, "warp_matrix": None, "reliable": False},
            "metrics": None,
            "reliability": {"measurable": False,
                            "unreliable_flags": ["align_failed"] + ann_flags},
            "visualization": None,
        })
        base["tracking_view"] = C.build_tracking_view(base)
        base["triage_input"] = C.build_triage_input(base)
        return base

    metrics = _change_metrics(img0, warped, warp)
    geo_ok, geo_flags = _geo_reliability(metrics, gain)
    measurable = geo_ok and usable0 and usable1
    flags = geo_flags + ann_flags

    vis = None
    if save_vis:
        diff = cv2.absdiff(img0, warped)
        stem = f"{lesion_id.replace('/', '-')}_{pair.replace('-', '_')}"
        aligned_path = OUT / f"{stem}_aligned.jpg"
        diff_path = OUT / f"{stem}_diff.jpg"
        cv2.imwrite(str(aligned_path), warped)
        cv2.imwrite(str(diff_path), diff)
        vis = {
            "baseline_image": str(f0.relative_to(ROOT)) if f0.is_relative_to(ROOT) else str(f0),
            "followup_image": str(f1.relative_to(ROOT)) if f1.is_relative_to(ROOT) else str(f1),
            "aligned_followup": str(aligned_path.relative_to(ROOT)),
            "diff_map": str(diff_path.relative_to(ROOT)),
        }

    base.update({
        "status": "aligned",
        "registration": {
            "ecc_gain": round(gain, 4),
            "warp_matrix": warp.tolist() if warp is not None else None,
            "reliable": gain >= ECC_RELIABLE,
        },
        "metrics": metrics,
        "reliability": {"measurable": measurable, "unreliable_flags": flags},
        "visualization": vis,
    })
    base["tracking_view"] = C.build_tracking_view(base)
    base["triage_input"] = C.build_triage_input(base)
    return base


def run_all():
    """批量：对 track_db 里所有相邻时点对跑 track，汇总写 tracker_report.json。"""
    db = json.load(open(DB, encoding="utf-8"))
    report = []
    for p in db["patients"]:
        pid = p["patient_id"]
        for l in p["lesions"]:
            tps = l["timepoints"]
            for k in range(len(tps) - 1):
                res = track(
                    tps[k]["image_path"], tps[k+1]["image_path"],
                    lesion_id=l["lesion_id"], pair=f"{k}-{k+1}",
                    patient_id=pid,
                    visit_t0=tps[k].get("t_id"), visit_t1=tps[k+1].get("t_id"),
                    annotation_t0=tps[k].get("annotation"),
                    annotation_t1=tps[k+1].get("annotation"),
                )
                report.append(res)

    n_total = len(report)
    n_measurable = sum(1 for r in report if r["reliability"]["measurable"])
    summary = {
        "total_pairs": n_total,
        "measurable_pairs": n_measurable,
        "measurable_rate": round(n_measurable / max(n_total, 1), 3),
        "pairs": report,
    }
    out = OUT / "tracker_report.json"
    json.dump(summary, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"pairs={n_total} measurable={n_measurable} ({summary['measurable_rate']*100:.1f}%)")
    print(f"-> {out}")
    return summary


if __name__ == "__main__":
    run_all()
