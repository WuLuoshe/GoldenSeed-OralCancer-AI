# 乳腺前期分流模块 · 良恶性辅助提示（杨人杰）

> 分工定位：**前期分流｜真 AI**。基于病理/受体特征与钼靶结构化描述，输出良恶性分流的**辅助提示**；不处理原始像素、不写确诊结论。
> 集成分支：`feature/breast-platform-v1`；本模块工作分支：`feature/yangrenjie-breast-triage`。

## 一、边界与不做什么

| 事项 | 归属 | 本模块是否接入 |
|---|---|---|
| HE/钼靶像素级癌灶识别、病灶框选 | 张斌（前期视觉）/ 王斌（WSI 浏览） | 否，本模块只消费结构化描述 |
| pCR 疗效评估、多时点图像对比 | 朱益铮（中期疗效） | 否 |
| 报告 OCR、分子分型提取 | 刘佳璇（病例/OCR） | 否，受体字段只做可选输入 |
| 复发风险提示与随访时间线闭环 | 王慧欣（后期随访） | 否 |
| 私有 mRNA-seq（2024 例） | 第 4 棒可选加分项 | 本棒不接，待脱敏授权后再议 |

**合规口径**：AI 结果仅为辅助提示，`review_required` 恒为 `true`；接口**绝不**写入 `breast_clinical_profile.lesion_nature`，良恶性确诊与管理路径只能由医生/管理员通过乳腺档案接口复核落库。未授权私有数据不入库；公开集未落地前的演示基线一律标注 `simulated`，不宣称临床性能。

## 二、代码位置

```
backend/app/breast_triage/
├── __init__.py
├── models.py      # Pydantic 输入/输出契约与枚举
├── features.py    # 记录合并、16 维固定特征编码、证据缺失清单
├── rules.py       # 透明专家规则（命中即带中文理由）与分档决策
├── baseline.py    # 确定性逻辑回归基线（numpy），权重产物读取
├── datasets.py    # CBIS-DDSM / CMMD 本地索引适配层（缺集报兜底）
├── cohort_convert.py  # 公开表（CBIS-DDSM Mass/Calc、导出的 CMMD）→ 训练 JSONL 纯函数适配
├── routes.py      # FastAPI 路由
└── artifacts/
    └── baseline_v1.json   # 基线权重、特征名、训练来源与口径说明
backend/scripts/breast_triage_cohort_convert.py  # 公开表 → JSONL 队列转换 CLI
backend/scripts/breast_triage_baseline.py        # 公开集标签落地后的重训脚本
backend/tests/test_breast_triage.py              # 模块自动化测试（10 条）
backend/tests/test_breast_triage_cohort_convert.py  # 转换适配测试（7 条）
backend/tests/conftest.py                   # 测试模块间 app 模块缓存隔离
```

## 三、接口

角色：`screener` / `clinician` / `admin` 可调用；患者门户不可见。

### POST `/v1/patients/{pid}/breast-triage`

对指定患者运行一次分流辅助提示。请求体全部为可选结构化字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `age` | 0–120 整数，可空 | 缺省取患者建档年龄 |
| `sex` | `female`/`male`/`other`/`unknown` | 默认 `unknown` |
| `risk_factors` | 布尔字典（≤30） | 与建档风险因子合并，请求覆盖存档 |
| `lesion` | 描述对象，可空 | 见下表 |
| `receptors` | 受体对象，可空 | ER/PR/HER2/Ki-67，初筛阶段可全空 |

`lesion` 子字段：`size_mm`(0–200)、`shape`(`oval`/`round`/`irregular`/`unknown`)、`margin`(`circumscribed`/`microlobulated`/`indistinct`/`spiculated`/`unknown`)、`calcification`(`none`/`typical_benign`/`pleomorphic`/`fine_linear_branching`/`unknown`)、`asymmetry`、`skin_retraction`、`nipple_retraction`、`lymph_node_enlarged`、`birads`(`0`/`1`/`2`/`3`/`4A`/`4B`/`4C`/`5`)。

响应要点：

- `suggestion`：`benign` / `indeterminate` / `suspicious`（辅助倾向，非诊断）
- `benign_prob`、`malignant_prob`：0–1，二者之和为 1
- `rule_hits`：命中规则列表（`rule_id`/`label`/`rationale`/`weight`）
- `evidence.provided` / `evidence.missing`：实际使用与缺失的输入分组
- `model`：模型名、版本、训练来源、是否模拟、特征数、口径说明
- `dataset`：公开集接入状态（`public` / `synthetic_fallback`）与条目数
- `review_required`：恒为 `true`；`disclaimer`：医生复核提示语
- 审计动作：`breast_triage_suggestion`，记录倾向、概率、命中规则与数据来源；不写档案结论

### GET `/v1/breast-triage/model-info`

返回固定特征维度（16）、特征名清单、分档阈值与模型元数据。

### GET `/v1/breast-triage/dataset-status`

返回 CBIS-DDSM / CMMD 本地索引检测结果。目录由环境变量 `DATASETS_PUBLIC_DIR` 覆盖，默认指向总控机器上的 `datasets-public/`；读不到索引时返回 `synthetic_fallback`，不编造条目统计。

## 四、特征与规则

### 16 维特征向量

`age_norm`、家族史、既往良性活检、激素治疗、可推动肿块、皮肤/乳头回缩、腋窝淋巴结肿大、形态不规则、边缘毛刺、边缘模糊、多形性钙化、细线分支状钙化、不对称、BI-RADS 高危（4B/4C/5）、HER2 阳性、Ki-67 高（>20%）。缺失项按 0 编码并进入 `evidence.missing`，不做隐式填充冒充观测。

### 专家规则

| 规则 | 方向 | 触发条件 |
|---|---|---|
| R01 边缘毛刺 | 可疑 | `margin=spiculated` |
| R02 多形性钙化 | 可疑 | `calcification=pleomorphic` |
| R03 细线分支状钙化 | 可疑 | `calcification=fine_linear_branching` |
| R04 皮肤/乳头回缩 | 可疑 | 任一回缩征象为真 |
| R05 腋窝淋巴结肿大 | 可疑 | 淋巴结肿大为真 |
| R06 家族史合并形态不规则 | 可疑 | 家族史且 `shape=irregular` |
| R07 BI-RADS 4C/5 | 可疑 | `birads∈{4C,5}` |
| R08 BI-RADS 4B | 可疑 | `birads=4B` |
| R09 良性形态学 | 偏良性 | 椭圆/圆 + 边界清晰 + 无恶性钙化 |
| R10 可推动肿块 | 偏良性 | `palpable_mobile_lump=true` |
| R11 BI-RADS 3 | 偏良性 | `birads=3` |

### 分档决策

- 强可疑规则（权重 ≥0.8）命中，或恶性概率 ≥ **0.65** → `suspicious`；
- 恶性概率 ≤ **0.35** 且存在偏良性规则 → `benign`；
- 其余 → `indeterminate`。
- 强可疑规则不能被概率下调为良性。

## 五、数据集与当前状态

| 数据集 | 用途 | 本机当前状态 |
|---|---|---|
| CBIS-DDSM（公开钼靶） | 良恶性标签基线训练/验证 | 未检测到本地 `series_index.json`，适配层报兜底 |
| CMMD（国内公开钼靶） | 同分布对照与国内外部测试 | 未检测到本地索引，适配层报兜底 |

当前 `artifacts/baseline_v1.json` 为**演示校准基线**（`simulated=true`，`trained_on=deterministic_demo_baseline`），权重不代表在公开集上训练得到的性能；响应中的概率仅用于跑通软件闭环与规则演示。

公开集索引/临床表落地后：

1. 先把本地公开表（CBIS-DDSM `Mass Case.csv` / `Calc Case.csv`，或由 CMMD xlsx 导出的 CSV）转成训练队列：
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.breast_triage_cohort_convert `
       --input ..\datasets-public\cbis-mass.csv ..\datasets-public\cbis-calc.csv `
       --output ..\datasets-public\breast_triage_cohort.jsonl
   ```
   转换器只做表头别名匹配、枚举归一与良/恶性标签映射；无法识别的描述项留空（按缺失编码），无标签行跳过并计入审计统计，不臆造特征。**同一病灶的 CC/MLO 两个视图按 `(patient_id, abnormality_id)` 合并成一条**，避免同一病灶被当成两条样本。
2. 在 `backend/` 下执行：
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.breast_triage_baseline `
       --cohort ../datasets-public/breast_triage_cohort.jsonl `
       --external ../datasets-public/cmmd_cohort.jsonl
   ```
   脚本按**患者分组**做 5 折交叉验证（`--folds` 可调），把 `trained_on`、`simulated=false` 与指标写回产物；`--external` 用训练好的权重直接推理外部队列，不参与训练。
3. **训练集与外部测试集严格分开**：国内 CMMD 留作外部测试防域偏移，不与 CBIS-DDSM 训练集混测；指标在交付报告中单独标注来源与划分。

### 切分口径（2026-12-11 修正）

CBIS-DDSM / CMMD 是**病灶级**表：一个病人贡献多行（CC + MLO、左右乳）。旧的按行随机切分会把同一病灶同时放进训练集和留出集，指标虚高。现在的做法：

- `build_folds` 按患者分组，任何一名患者的行只出现在同一折；
- 先用 5 折交叉验证得到全队列的**折外预测**，再在折外预测上算指标，方差远小于单次 20% 留出；
- 在“纯噪声特征 + 每人两条重复记录”的合成数据上对照：按行随机切平均 AUC **0.602**，按患者分组切 **0.516**。零信号数据上多出来的这 0.086，就是旧切法凭空造出的“性能”。

### 指标口径

产物 `holdout_metrics` 现包含：

| 指标 | 说明 |
|---|---|
| `auc` + `bootstrap_ci_95` | 折外 AUC 与 1000 次自助抽样的 95% 区间 |
| `at_youden` | Youden 点（敏感度+特异度−1 最大）下的混淆矩阵、敏感度、特异度、PPV、NPV、F1、准确率 |
| `at_default_suspicious_0_65` | 沿用现有分档阈值 0.65 的操作点，便于和线上行为对照 |
| `at_sensitivity_0_95` | 达到 95% 敏感度的最低阈值（“宁可多报不能漏”场景） |
| `brier` | 概率校准误差 |
| `calibration` | 10 个概率分箱的预测均值 vs 实际恶性率 |

`threshold` 由折外预测取 Youden 点，属**描述性操作点**，不是独立验证集上的阈值——报告中须写明这一点。

### 公司元数据库核查（2026-12-07）

经 EasyConnect VPN 登录 `192.168.10.252:8000`（reader 只读）审计：该系统为科研元数据登记表，reader 仅可读 `datasets`/`process`；89 条数据集中无 CBIS-DDSM/CMMD、无钼靶良恶性逐病例标签。乳腺私有队列标签口径为复发转移、pCR、分子分型、生存/omics，**与良恶性确诊标签不同**，不能直接作为本模型标签；附件文件接口为空，原始像素在内部 NAS/SSH 节点池，Web API 不暴露。本棒 sanctioned 数据来源仍为公开 CBIS-DDSM（训练/验证）与 CMMD（外部测试）；私有数据须先确认病理良恶性字段并完成脱敏授权后再议。

## 六、测试与验收

- 模块测试：`backend/tests/test_breast_triage.py`，覆盖良性倾向、可疑征象、空输入兜底、概率边界与归一、非法枚举 422、未知患者 404、模型信息、数据集兜底、不覆写医生档案、审计落痕。
- 切分与指标测试：`backend/tests/test_breast_triage_baseline.py`，覆盖患者分组不跨折、折大小均衡、同种子可复现、无 patient_id 不误合并、混淆矩阵/敏感度/特异度/PPV/NPV、秩和 AUC、Brier、Youden 与高敏感度阈值、校准分箱计数、同病灶双视图去重、双病灶不误合并，以及 `--artifact` 指向临时路径的端到端重训。
- 全量：在 `backend/` 下 `.\.venv\Scripts\python.exe -m pytest -q`，当前 **51 passed**（既有 19 + 分流模块 10 + 转换适配 7 + 切分与指标 15）。
- 重训脚本已用合成队列验证流程可跑通；合成数据上的数字仅说明管线畅通，不计入任何真实指标。
- **真实产物未被覆盖**：`artifacts/baseline_v1.json` 仍是 `simulated=true` 的演示基线，所有测试都写在临时路径。

## 七、已知局限与后续项

1. 本机无 CBIS/CMMD 像素与索引，影像统计特征（肿块密度、大小连续测量等）尚未接入；当前描述字段由人工/上游录入。
2. 基线为纯 numpy 逻辑回归，骨干网络（影像特征提取）待公开集落地后与张斌视觉线对接，不在本棒范围。
3. 受体/病理字段在初筛阶段常为空，模型对缺失按 0 处理；后续可补缺失指示位（把“未记录”和“明确阴性”分开）。
4. 真实队列未落地，`holdout_metrics` 目前只在合成数据上跑通过；真实数字待 CBIS-DDSM / CMMD 临床表到位后补齐，在此之前不发布任何临床性能数字。
5. 阈值目前取自折外预测的 Youden 点，仍有轻微乐观；严格做法是另切一份独立校准集或嵌套交叉验证。
