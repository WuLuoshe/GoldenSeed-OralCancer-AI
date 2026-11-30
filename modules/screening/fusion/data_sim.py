# -*- coding: utf-8 -*-
"""合成样例生成器 —— 仅用于流程验证的模拟数据（非临床数据）。

- 影像：PIL 按类别程序化绘制（黏膜底色 + 噪声 + 类特异图案），不使用任何第三方影像；
- 症状：按五类临床线索设定概率分布，block 级字段始终存在，warn/optional 偶发缺失；
- 标签：Normal / OLK / OLP / OSF / OCA（与分类骨干阶段五类一致）；
- 生成完全由整型种子决定，可复现（同种子同数据）。

数据与许可说明见 docs/04-数据与许可说明.md。
"""

import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

CLASSES = ["Normal", "OLK", "OLP", "OSF", "OCA"]


# ---------------- 影像合成 ----------------

def synth_image(cls: str, rng: random.Random) -> Image.Image:
    w, h = rng.randint(200, 320), rng.randint(200, 320)

    if cls == "OSF":
        base = np.array([231, 207, 201], dtype=np.float32)  # 苍白黏膜
    else:
        base = np.array([214, 148, 142], dtype=np.float32)  # 正常黏膜粉红
    base = np.clip(base + rng.randint(-15, 15), 0, 255)
    img = Image.new("RGB", (w, h), tuple(int(x) for x in base))
    d = ImageDraw.Draw(img)

    if cls == "Normal":
        for _ in range(rng.randint(1, 2)):  # 轻微黏膜不均
            rw, rh = rng.randint(int(w * .15), int(w * .35)), rng.randint(int(h * .12), int(h * .28))
            x0, y0 = rng.randint(0, w - rw), rng.randint(0, h - rh)
            tone = rng.randint(-12, 12)
            d.ellipse([x0, y0, x0 + rw, y0 + rh],
                      fill=tuple(int(np.clip(base[i] + tone, 0, 255)) for i in range(3)))
        if rng.random() < 0.25:  # 良性反应性淡白区，与 OLK 形成天然混淆
            rw, rh = rng.randint(int(w * .18), int(w * .38)), rng.randint(int(h * .14), int(h * .30))
            x0, y0 = rng.randint(0, w - rw), rng.randint(0, h - rh)
            d.ellipse([x0, y0, x0 + rw, y0 + rh], fill=(226, 217, 210))

    elif cls == "OLK":  # 白斑：多为 2-4 个高亮低饱和斑块，少量为单个淡斑（增加混淆）
        for _ in range(1 if rng.random() < .18 else rng.randint(2, 4)):
            rw, rh = rng.randint(int(w * .12), int(w * .32)), rng.randint(int(h * .10), int(h * .26))
            x0, y0 = rng.randint(0, w - rw), rng.randint(0, h - rh)
            g = rng.randint(220, 248)
            d.ellipse([x0, y0, x0 + rw, y0 + rh], fill=(g, g - 6, g - 14))
            for _ in range(rng.randint(1, 2)):
                rw2, rh2 = rng.randint(rw // 2, rw), rng.randint(rh // 2, rh)
                x1, y1 = rng.randint(x0, x0 + rw - rw2 + 1), rng.randint(y0, y0 + rh - rh2 + 1)
                d.ellipse([x1, y1, x1 + rw2, y1 + rh2], fill=(g - 4, g - 10, g - 18))

    elif cls == "OLP":  # 网状白色条纹：多条折线 + 少量白色弧
        for _ in range(rng.randint(6, 10)):
            pts, x = [], rng.randint(-10, w)
            for _ in range(rng.randint(3, 6)):
                pts.append((x, rng.randint(0, h)))
                x += rng.randint(20, max(30, w // 4))
            d.line(pts, fill=(242, 237, 231), width=rng.randint(2, 3))
        for _ in range(rng.randint(2, 4)):
            rw, rh = rng.randint(int(w * .08), int(w * .20)), rng.randint(int(h * .08), int(h * .20))
            x0, y0 = rng.randint(0, w - rw), rng.randint(0, h - rh)
            d.arc([x0, y0, x0 + rw, y0 + rh], rng.randint(0, 180), rng.randint(180, 360),
                  fill=(238, 233, 228), width=2)

    elif cls == "OSF":  # 苍白纤维带
        overlay = Image.new("RGB", (w, h), (235, 224, 219))
        img = Image.blend(img, overlay, rng.uniform(0.15, 0.35))
        d = ImageDraw.Draw(img)
        for _ in range(rng.randint(3, 5)):
            bw = rng.randint(int(w * .03), int(w * .09))
            x0 = rng.randint(0, w - bw)
            d.rectangle([x0, 0, x0 + bw, h], fill=(242, 233, 228))

    elif cls == "OCA":  # 溃疡：白环 + 红色不规则中心 + 周边红斑
        rw, rh = rng.randint(int(w * .16), int(w * .30)), rng.randint(int(h * .14), int(h * .28))
        x0, y0 = rng.randint(5, w - rw - 5), rng.randint(5, h - rh - 5)
        d.ellipse([x0 - 3, y0 - 3, x0 + rw + 3, y0 + rh + 3], fill=(248, 241, 232))
        d.ellipse([x0 + 3, y0 + 3, x0 + rw - 3, y0 + rh - 3], fill=(168, 58, 52))
        for _ in range(rng.randint(1, 2)):
            rw2, rh2 = max(6, rw // 2 - rng.randint(0, 6)), max(6, rh // 2 - rng.randint(0, 6))
            x1 = rng.randint(x0 + 3, x0 + rw - rw2 - 3) if x0 + rw - rw2 - 3 > x0 + 3 else x0 + 3
            y1 = rng.randint(y0 + 3, y0 + rh - rh2 - 3) if y0 + rh - rh2 - 3 > y0 + 3 else y0 + 3
            d.ellipse([x1, y1, x1 + rw2, y1 + rh2], fill=(150, 45, 45))
        for _ in range(rng.randint(1, 3)):
            rw3, rh3 = rng.randint(int(w * .06), int(w * .18)), rng.randint(int(h * .05), int(h * .15))
            x2, y2 = rng.randint(0, w - rw3), rng.randint(0, h - rh3)
            d.ellipse([x2, y2, x2 + rw3, y2 + rh3], fill=(206, 108, 100))

    # 共存的其他体征（轻度淡白斑/条纹），模拟门诊常见的多病灶并存，制造类间相似
    if rng.random() < 0.25:
        for _ in range(rng.randint(1, 2)):
            rw, rh = rng.randint(int(w * .10), int(w * .25)), rng.randint(int(h * .08), int(h * .20))
            x0, y0 = rng.randint(0, w - rw), rng.randint(0, h - rh)
            tone = rng.randint(214, 232)
            d.ellipse([x0, y0, x0 + rw, y0 + rh], fill=(tone, tone - 6, tone - 13))

    arr = np.asarray(img).astype(np.float32)
    noise = np.random.default_rng(rng.randint(0, 2 ** 31 - 1)).normal(0, rng.uniform(3.0, 9.0), arr.shape)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    out = Image.fromarray(arr)
    if rng.random() < 0.75:
        out = out.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.4, 1.6)))
    return out


# ---------------- 症状合成 ----------------

def _wchoose(rng: random.Random, options: list):
    total = sum(w for _, w in options)
    r = rng.random() * total
    for value, weight in options:
        r -= weight
        if r <= 0:
            return value
    return options[-1][0]


def synth_symptoms(cls: str, rng: random.Random) -> dict:
    p = {"patient_code": f"SIM-{cls}-{rng.randint(1, 999999):06d}", "sex": rng.choice(["male", "female"])}

    if cls == "Normal":
        p.update({
            "age": rng.randint(18, 65), "chief_complaint": "无症状（筛查发现）",
            "lesion_site": "not_seen", "lesion_duration_days": rng.randint(0, 60),
            "smoking": _wchoose(rng, [("never", .7), ("former", .2), ("current", .1)]),
            "smoking_pack_years": rng.randint(0, 10), "alcohol": _wchoose(rng, [("never", .8), ("yes", .2)]),
            "betel_quid": _wchoose(rng, [("never", .9), ("former", .05), ("current", .05)]),
            "betel_years": 0, "prior_lesion_history": _wchoose(rng, [("none", .9), ("unknown", .1)]),
            "white_patch": _wchoose(rng, [("no", .90), ("yes", .05), ("unknown", .05)]),
            "red_patch": "no", "nonhealing_ulcer": "no", "mass": "no",
            "bleeding": "no", "mucosal_striae": "no", "burning_sensation": "no",
            "mouth_opening_limitation": "none", "mouth_opening_mm": rng.randint(40, 58),
            "lymph_node": "none", "pain_nrs": 0,
        })
    elif cls == "OLK":
        p.update({
            "age": rng.randint(30, 75), "chief_complaint": "发现口腔白色斑块，无明显疼痛",
            "lesion_site": _wchoose(rng, [("buccal", .5), ("tongue", .3), ("gingiva", .2)]),
            "lesion_duration_days": rng.randint(60, 1500),
            "smoking": _wchoose(rng, [("current", .45), ("former", .30), ("never", .20), ("unknown", .05)]),
            "smoking_pack_years": rng.randint(5, 40), "alcohol": _wchoose(rng, [("never", .6), ("yes", .4)]),
            "betel_quid": _wchoose(rng, [("never", .7), ("former", .15), ("current", .15)]),
            "betel_years": rng.randint(0, 15), "prior_lesion_history": _wchoose(rng, [("none", .6), ("OLK", .3), ("unknown", .1)]),
            "white_patch": _wchoose(rng, [("yes", .72), ("no", .12), ("unknown", .16)]),
            "red_patch": _wchoose(rng, [("no", .8), ("yes", .1), ("unknown", .1)]),
            "nonhealing_ulcer": _wchoose(rng, [("no", .8), ("unknown", .2)]), "mass": "no",
            "bleeding": "no", "mucosal_striae": _wchoose(rng, [("no", .9), ("unknown", .1)]),
            "burning_sensation": _wchoose(rng, [("no", .7), ("yes", .3)]),
            "mouth_opening_limitation": "none", "mouth_opening_mm": rng.randint(38, 55),
            "lymph_node": "none", "pain_nrs": rng.randint(0, 2),
        })
    elif cls == "OLP":
        p.update({
            "age": rng.randint(30, 70), "chief_complaint": "双颊网状白色条纹伴灼烧感",
            "lesion_site": _wchoose(rng, [("buccal", .8), ("gingiva", .2)]),
            "lesion_duration_days": rng.randint(30, 1000),
            "smoking": _wchoose(rng, [("never", .7), ("former", .2), ("current", .1)]),
            "smoking_pack_years": rng.randint(0, 15), "alcohol": _wchoose(rng, [("never", .85), ("yes", .15)]),
            "betel_quid": _wchoose(rng, [("never", .9), ("former", .1)]),
            "betel_years": 0, "prior_lesion_history": _wchoose(rng, [("none", .7), ("OLP", .2), ("unknown", .1)]),
            "white_patch": _wchoose(rng, [("no", .6), ("yes", .35), ("unknown", .05)]),
            "red_patch": _wchoose(rng, [("no", .8), ("yes", .2)]),
            "nonhealing_ulcer": _wchoose(rng, [("no", .85), ("unknown", .15)]), "mass": "no", "bleeding": "no",
            "mucosal_striae": _wchoose(rng, [("yes", .70), ("no", .10), ("unknown", .20)]),
            "burning_sensation": _wchoose(rng, [("yes", .75), ("no", .25)]),
            "mouth_opening_limitation": "none", "mouth_opening_mm": rng.randint(38, 55),
            "lymph_node": "none", "pain_nrs": rng.randint(0, 4),
        })
    elif cls == "OSF":
        p.update({
            "age": rng.randint(25, 60), "chief_complaint": "张口受限伴口腔灼烧不适",
            "lesion_site": _wchoose(rng, [("buccal", .85), ("palate", .1), ("multiple", .05)]),
            "lesion_duration_days": rng.randint(100, 3000),
            "smoking": _wchoose(rng, [("never", .55), ("former", .2), ("current", .25)]),
            "smoking_pack_years": rng.randint(0, 20), "alcohol": _wchoose(rng, [("never", .75), ("yes", .25)]),
            "betel_quid": _wchoose(rng, [("current", .45), ("former", .30), ("never", .15), ("unknown", .10)]),
            "betel_years": rng.randint(3, 30),
            "prior_lesion_history": _wchoose(rng, [("none", .6), ("OSF", .25), ("unknown", .15)]),
            "white_patch": _wchoose(rng, [("no", .8), ("yes", .2)]), "red_patch": "no",
            "nonhealing_ulcer": _wchoose(rng, [("no", .85), ("unknown", .15)]), "mass": "no", "bleeding": "no",
            "mucosal_striae": _wchoose(rng, [("no", .85), ("unknown", .15)]),
            "burning_sensation": _wchoose(rng, [("yes", .6), ("no", .4)]),
            "mouth_opening_limitation": _wchoose(rng, [("mild", .25), ("moderate", .30), ("severe", .12), ("none", .18), ("unknown", .15)]),
            "mouth_opening_mm": rng.randint(12, 32), "lymph_node": "none", "pain_nrs": rng.randint(1, 5),
        })
    else:  # OCA
        p.update({
            "age": rng.randint(50, 85), "chief_complaint": "口腔溃疡久不愈，伴疼痛/肿块",
            "lesion_site": _wchoose(rng, [("tongue", .45), ("floor_of_mouth", .25), ("buccal", .15), ("gingiva", .15)]),
            "lesion_duration_days": rng.randint(30, 300),
            "smoking": _wchoose(rng, [("current", .5), ("former", .25), ("never", .25)]),
            "smoking_pack_years": rng.randint(10, 60), "alcohol": _wchoose(rng, [("yes", .55), ("never", .45)]),
            "betel_quid": _wchoose(rng, [("never", .6), ("former", .15), ("current", .25)]),
            "betel_years": rng.randint(0, 25),
            "prior_lesion_history": _wchoose(rng, [("none", .6), ("OLK", .2), ("OCA", .1), ("unknown", .1)]),
            "white_patch": _wchoose(rng, [("no", .6), ("yes", .3), ("unknown", .1)]),
            "red_patch": _wchoose(rng, [("yes", .5), ("no", .5)]),
            "nonhealing_ulcer": _wchoose(rng, [("yes", .62), ("no", .18), ("unknown", .20)]),
            "mass": _wchoose(rng, [("yes", .35), ("no", .65)]),
            "bleeding": _wchoose(rng, [("yes", .28), ("no", .72)]),
            "mucosal_striae": _wchoose(rng, [("no", .9), ("unknown", .10)]),
            "burning_sensation": _wchoose(rng, [("yes", .4), ("no", .6)]),
            "mouth_opening_limitation": _wchoose(rng, [("none", .6), ("mild", .3), ("unknown", .1)]),
            "mouth_opening_mm": rng.randint(25, 50),
            "lymph_node": _wchoose(rng, [("none", .62), ("unilateral", .28), ("bilateral", .10)]),
            "pain_nrs": rng.randint(2, 8),
        })

    # 逻辑约束（与《01-字段说明》的条件必填一致）：不吸烟/不嚼槟榔时年限应为 0；
    # 溃疡不愈为 yes 时必须带溃疡天数。避免生成自相矛盾的记录。
    if p.get("smoking") == "never":
        p["smoking_pack_years"] = 0
    if p.get("betel_quid") == "never":
        p["betel_years"] = 0
    if p.get("nonhealing_ulcer") == "yes":
        p["ulcer_days"] = rng.randint(14, 180)

    # 偶发缺失（仅 warn/optional 字段，block 字段始终存在），模拟真实采集的不完整
    if rng.random() < 0.12:
        candidates = ["lesion_duration_days", "red_patch", "mass", "bleeding", "burning_sensation",
                      "pain_nrs", "prior_lesion_history", "family_history", "immunosuppression"]
        p.pop(rng.choice(candidates), None)
    return p


#: 临床上容易互相混淆的邻近类别（用于生成非典型样例）
NEIGHBORS = {
    "Normal": ["OLK"],
    "OLK": ["Normal", "OLP", "OCA"],
    "OLP": ["OLK", "OSF"],
    "OSF": ["OLP", "OLK"],
    "OCA": ["OLK", "OLP"],
}

#: 非典型样例比例：与邻近类混合，模拟“不典型表现 / 影像与病史不一致”，构成误差下限
ATYPICAL_RATE = 0.10
_MIXABLE_FIELDS = ("white_patch", "red_patch", "mucosal_striae", "nonhealing_ulcer",
                   "mass", "lymph_node", "burning_sensation", "mouth_opening_limitation")


def make_dataset(seed: int, per_class: dict) -> list:
    """返回 [{"split","label","image","payload"}]，按 split/类别/序号决定随机种子。"""
    splits = list(per_class.keys())
    dataset = []
    for s_idx, split in enumerate(splits):
        for c_idx, cls in enumerate(CLASSES):
            for i in range(per_class[split]):
                rng = random.Random(seed * 10 ** 6 + s_idx * 10 ** 5 + c_idx * 10 ** 4 + i)
                img = synth_image(cls, rng)
                payload = synth_symptoms(cls, rng)
                if rng.random() < ATYPICAL_RATE:  # 非典型样例：影像混合 + 部分体征互换
                    nb = rng.choice(NEIGHBORS[cls])
                    alt_img = synth_image(nb, rng).resize(img.size, Image.Resampling.BILINEAR)
                    img = Image.blend(img, alt_img, rng.uniform(0.75, 0.95))
                    alt = synth_symptoms(nb, rng)
                    for k in _MIXABLE_FIELDS:
                        if rng.random() < 0.8 and k in alt:
                            payload[k] = alt[k]
                dataset.append({"split": split, "label": cls, "image": img, "payload": payload})
    # 编号唯一化（便于逐条追溯，避免随机编号碰撞）
    for idx, d in enumerate(dataset):
        d["payload"]["patient_code"] = f"SIM-{d['split'].upper()}-{d['label']}-{idx:05d}"
    return dataset
