# -*- coding: utf-8 -*-
"""症状与病史字段字典 —— 癌前多模态辅助分诊 · 信息采集（草案 v0.1，待王斌确认）

本文件是字段的「单一事实来源」：
- /api/v1/field-dictionary 直接返回本字典，前端与接口方据此渲染表单、生成校验；
- 后端校验（api/app.py）同样从本字典取必填级别，避免文档与代码不一致。

约定：
- required: block=阻断提交 / warn=提交前提醒（可显式跳过并留痕） / optional=选填
- source_default: patient=患者自述 / clinician=医生查体 / system=系统生成
- 全部字段禁止承载姓名、身份证号、手机号等直接身份信息。

修改字段必须同步更新 docs/01-字段说明.md。
"""

VERSION = "0.1.0"

FIELD_DICTIONARY = [
    # ---------------- 患者档案 ----------------
    {"group": "患者档案", "name": "patient_code", "label": "患者脱敏编码", "type": "string",
     "values": "OP-YYYY-NNNN", "required": "block", "source_default": "system",
     "note": "唯一主键；严禁使用姓名/身份证/手机号"},
    {"group": "患者档案", "name": "age", "label": "年龄", "type": "integer",
     "values": "0-120（岁）", "required": "block", "source_default": "patient",
     "note": "影响癌前病变先验"},
    {"group": "患者档案", "name": "sex", "label": "性别", "type": "enum",
     "values": "male / female", "required": "block", "source_default": "patient", "note": ""},
    {"group": "患者档案", "name": "visit_source", "label": "就诊来源", "type": "enum",
     "values": "community_screening / clinic / referral / followup", "required": "warn",
     "source_default": "clinician", "note": "社区筛查 / 门诊 / 转诊 / 随访"},
    {"group": "患者档案", "name": "authorization_status", "label": "数据授权状态", "type": "enum",
     "values": "authorized / public_demo / simulated", "required": "block", "source_default": "system",
     "note": "authorized=已授权真实数据；另两种必须在界面明确标注为样例/模拟"},
    {"group": "患者档案", "name": "data_source_tag", "label": "数据来源标记", "type": "enum",
     "values": "real_authorized / public_sample / simulated", "required": "block", "source_default": "system",
     "note": "进入所有展示与报告，防止模拟数据被误当临床数据"},
    {"group": "患者档案", "name": "consent_note", "label": "授权说明", "type": "string",
     "values": "≤200 字", "required": "optional", "source_default": "clinician",
     "note": "授权方式、范围、期限摘要"},
    {"group": "患者档案", "name": "created_by", "label": "采集人", "type": "string",
     "values": "工号或脱敏账号", "required": "block", "source_default": "system", "note": ""},

    # ---------------- 危险因素与病史 ----------------
    {"group": "危险因素与病史", "name": "smoking", "label": "吸烟", "type": "enum",
     "values": "never / former / current / unknown", "required": "block", "source_default": "patient",
     "note": "必须显式回答（含 unknown），不得留空"},
    {"group": "危险因素与病史", "name": "smoking_pack_years", "label": "吸烟包年", "type": "number",
     "values": "≥0（包·年）", "required": "warn", "source_default": "patient",
     "depends_on": "smoking ∈ {former, current}"},
    {"group": "危险因素与病史", "name": "alcohol", "label": "饮酒", "type": "enum",
     "values": "never / yes / unknown", "required": "block", "source_default": "patient",
     "note": "必须显式回答（含 unknown），不得留空"},
    {"group": "危险因素与病史", "name": "betel_quid", "label": "嚼槟榔", "type": "enum",
     "values": "never / former / current / unknown", "required": "block", "source_default": "patient",
     "note": "OSF 关键危险因素，必须显式回答"},
    {"group": "危险因素与病史", "name": "betel_years", "label": "嚼槟榔年限", "type": "number",
     "values": "≥0（年）", "required": "warn", "source_default": "patient",
     "depends_on": "betel_quid ∈ {former, current}"},
    {"group": "危险因素与病史", "name": "prior_lesion_history", "label": "既往癌前病变/口腔癌史",
     "type": "enum", "values": "none / OLK / OLP / OSF / OCA / other / unknown",
     "required": "warn", "source_default": "patient"},
    {"group": "危险因素与病史", "name": "family_history", "label": "口腔癌家族史", "type": "enum",
     "values": "yes / no / unknown", "required": "optional", "source_default": "patient"},
    {"group": "危险因素与病史", "name": "immunosuppression", "label": "免疫抑制状态", "type": "enum",
     "values": "yes / no / unknown", "required": "optional", "source_default": "clinician"},

    # ---------------- 当前症状 ----------------
    {"group": "当前症状", "name": "chief_complaint", "label": "主诉", "type": "string",
     "values": "≤200 字；无症状筛查填「无症状（筛查发现）」", "required": "block",
     "source_default": "patient"},
    {"group": "当前症状", "name": "lesion_site", "label": "病变部位", "type": "enum",
     "values": "tongue / buccal / palate / gingiva / floor_of_mouth / lip / multiple / not_seen",
     "required": "block", "source_default": "clinician",
     "note": "舌 / 颊 / 腭 / 牙龈 / 口底 / 唇 / 多部位 / 未查见"},
    {"group": "当前症状", "name": "lesion_duration_days", "label": "病程", "type": "integer",
     "values": "≥0（天）", "required": "warn", "source_default": "patient"},
    {"group": "当前症状", "name": "white_patch", "label": "白斑", "type": "enum",
     "values": "yes / no / unknown", "required": "warn", "source_default": "clinician"},
    {"group": "当前症状", "name": "red_patch", "label": "红斑", "type": "enum",
     "values": "yes / no / unknown", "required": "warn", "source_default": "clinician"},
    {"group": "当前症状", "name": "nonhealing_ulcer", "label": "溃疡超过两周不愈", "type": "enum",
     "values": "yes / no / unknown", "required": "warn", "source_default": "patient"},
    {"group": "当前症状", "name": "ulcer_days", "label": "溃疡持续时间", "type": "integer",
     "values": "≥0（天）", "required": "warn", "source_default": "patient",
     "depends_on": "nonhealing_ulcer == yes"},
    {"group": "当前症状", "name": "pain_nrs", "label": "疼痛评分", "type": "integer",
     "values": "0-10（NRS）", "required": "optional", "source_default": "patient"},
    {"group": "当前症状", "name": "bleeding", "label": "触之出血", "type": "enum",
     "values": "yes / no / unknown", "required": "optional", "source_default": "clinician"},
    {"group": "当前症状", "name": "mass", "label": "口腔肿块/硬结", "type": "enum",
     "values": "yes / no / unknown", "required": "warn", "source_default": "clinician"},
    {"group": "当前症状", "name": "mouth_opening_limitation", "label": "张口受限", "type": "enum",
     "values": "none / mild / moderate / severe / unknown", "required": "warn",
     "source_default": "clinician", "note": "OSF 关键体征"},
    {"group": "当前症状", "name": "mouth_opening_mm", "label": "最大张口度", "type": "integer",
     "values": "≥0（mm）", "required": "warn", "source_default": "clinician",
     "depends_on": "mouth_opening_limitation ∈ {mild, moderate, severe}"},
    {"group": "当前症状", "name": "mucosal_striae", "label": "黏膜白色网状条纹", "type": "enum",
     "values": "yes / no / unknown", "required": "optional", "source_default": "clinician",
     "note": "OLP 体征"},
    {"group": "当前症状", "name": "burning_sensation", "label": "灼烧感", "type": "enum",
     "values": "yes / no / unknown", "required": "optional", "source_default": "patient"},
    {"group": "当前症状", "name": "lymph_node", "label": "颈部淋巴结肿大", "type": "enum",
     "values": "none / unilateral / bilateral / unknown", "required": "warn",
     "source_default": "clinician"},

    # ---------------- 影像关联 ----------------
    {"group": "影像关联", "name": "photo_ids", "label": "口内影像 ID 列表", "type": "array",
     "values": "影像模块（张斌）回传的 image_id", "required": "warn", "source_default": "system",
     "note": "多模态融合的影像输入；为空时必须填写无法拍摄原因"},
    {"group": "影像关联", "name": "photo_unavailable_reason", "label": "无法拍摄原因",
     "type": "string", "values": "≤100 字", "required": "warn", "source_default": "clinician",
     "depends_on": "photo_ids 为空"},
]

FIELD_MAP = {f["name"]: f for f in FIELD_DICTIONARY}

GROUPS = ["患者档案", "危险因素与病史", "当前症状", "影像关联"]

# 记录级（症状/病史/影像）阻断与提醒字段
RECORD_BLOCK_FIELDS = [f["name"] for f in FIELD_DICTIONARY
                       if f["group"] in ("危险因素与病史", "当前症状") and f["required"] == "block"]
RECORD_WARN_FIELDS = [f["name"] for f in FIELD_DICTIONARY
                      if f["group"] in ("危险因素与病史", "当前症状") and f["required"] == "warn"
                      and "depends_on" not in f]

# 患者档案阻断字段
PROFILE_BLOCK_FIELDS = [f["name"] for f in FIELD_DICTIONARY
                        if f["group"] == "患者档案" and f["required"] == "block"]

# 条件必填规则：满足 cond 且该字段为空 → 提醒
CONDITIONS = [
    ("smoking_pack_years", lambda p: p.get("smoking") in ("former", "current")),
    ("betel_years", lambda p: p.get("betel_quid") in ("former", "current")),
    ("ulcer_days", lambda p: p.get("nonhealing_ulcer") == "yes"),
    ("mouth_opening_mm", lambda p: p.get("mouth_opening_limitation") in ("mild", "moderate", "severe")),
    ("photo_unavailable_reason", lambda p: not p.get("photo_ids")),
]

SOURCE_VALUES = ("patient", "clinician", "system")

# 授权状态与来源标记必须一致，防止“模拟数据冒充临床数据”
AUTH_SOURCE_MAP = {
    "authorized": "real_authorized",
    "public_demo": "public_sample",
    "simulated": "simulated",
}
