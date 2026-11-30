# 癌前多模态辅助分诊 · 症状采集 + 融合提示

> 口腔智护 V1.0 · 杨人杰任务书交付
> 第 1 项：症状与病史信息采集（v0.1，已交付）｜第 2 项：多模态融合与辅助提示（v0.1，本模块）
> **未接医院真实数据**：第 1 项样例为人工模拟，第 2 项数据全部为程序生成合成样例。

## 交付物

| 文件 | 内容 | 对应 |
|---|---|---|
| `docs/01-字段说明.md` | 33 个字段定义、取值、必填级别、来源、待王斌确认清单 | 第 1 项 |
| `docs/02-采集流程.md` | 建档→病史→症状→影像→缺失校验→保存→复核 全流程 | 第 1 项 |
| `docs/03-接口约定.md` | 统一响应、错误码、6 个接口示例、校验行为 | 第 1 项 |
| `docs/04-数据与许可说明.md` | 合成数据构成、生成方法、许可、真实数据前置条件、使用边界 | 第 2 项 |
| `docs/05-实验报告.md` | 方法、指标、消融、误差分析、校准、局限性 | 第 2 项 |
| `docs/06-推理接口.md` | 融合推理接口约定、真实请求/响应、错误码、待对接项 | 第 2 项 |
| `docs/07-未完成项说明.md` | 提交日仍未完成的环节、影响与计划（任务书要求附件） | 两项 |
| `docs/08-复核页面.md` | 医生复核台的使用方式、交互与限制 | 第 2 项 |
| `提交与PR说明.md` | 分支规划、commit/PR 文案、入仓检查清单、操作步骤 | 两项 |
| `测试记录.md` | 第 1 项 11 个用例的实际运行结果 | 第 1 项 |
| `fusion/测试记录.md` | 融合 22 个用例 + 真实 HTTP 冒烟记录 | 第 2 项 |
| `api/` | 采集服务原型（FastAPI + SQLite） | 第 1 项 |
| `fusion/` | 预处理、特征、合成数据、模型、训练、交叉验证、推理接口、演示 | 第 2 项 |
| `tests/`、`fusion/tests/` | 接口与融合自动化测试（pytest，共 33 用例） | 两项 |

## 快速开始

依赖装在仓库根 `.venv-04`（fastapi / uvicorn / pytest / pandas / scikit-learn / matplotlib / pyyaml）。新克隆仓库不自带该环境（已 gitignore），首次运行先建：

```powershell
C:\Python311\python.exe -m venv .venv-04
.\.venv-04\Scripts\python.exe -m pip install fastapi uvicorn pytest httpx numpy scikit-learn pillow matplotlib pyyaml joblib scipy
```

```powershell
cd modules\screening

# 第 1 项：采集服务（端口 8001，交互文档 /docs）
..\..\.venv-04\Scripts\python.exe -m uvicorn api.app:app --reload --port 8001

# 第 2 项：训练 + 评估（产出 fusion/artifacts/，CPU 约 40 秒）
..\..\.venv-04\Scripts\python.exe -m fusion.train

# 第 2 项：5 折交叉验证 + 鲁棒性扫描（约 4 分钟，产出 validation.json 与两张图）
..\..\.venv-04\Scripts\python.exe -m fusion.validate --folds 5 --per-class 600

# 第 2 项：单例演示（打印概率、优先级、红旗、贡献）
..\..\.venv-04\Scripts\python.exe -m fusion.demo --class OCA --seed 4

# 第 2 项：融合推理服务（端口 8002，交互文档 /docs）
..\..\.venv-04\Scripts\python.exe -m uvicorn fusion.api:app --port 8002
# 复核台：服务启动后浏览器打开 http://127.0.0.1:8002/review
# 也可直接双击 fusion\static\review.html（默认载入离线样例）

# 全部测试
..\..\.venv-04\Scripts\python.exe -m pytest tests fusion/tests -q
```

## 目录结构

```text
modules/screening/
├── README.md
├── 测试记录.md              # 第 1 项测试记录
├── docs/
│   ├── 01-字段说明.md
│   ├── 02-采集流程.md
│   ├── 03-接口约定.md
│   ├── 04-数据与许可说明.md
│   ├── 05-实验报告.md
│   ├── 06-推理接口.md
│   ├── 07-未完成项说明.md
│   └── 08-复核页面.md
├── api/                     # 第 1 项：采集服务
│   ├── fields.py            # 字段字典（单一事实来源，改字段先改这里）
│   ├── store.py             # SQLite 存储层
│   └── app.py               # FastAPI 路由与校验
├── fusion/                  # 第 2 项：融合与辅助提示
│   ├── config.yaml          # 模型路径、数据规模、阈值、免责声明
│   ├── preprocess.py        # 影像加载（路径/data URI/base64）、EXIF 校正、224×224
│   ├── features.py          # 影像 31 维统计特征 + 症状 29 维编码 + 红旗规则
│   ├── data_sim.py          # 合成样例生成（影像绘制 + 症状分布 + 非典型样例）
│   ├── model.py             # 融合模型、双分支消融、温度校准、贡献解释、持久化
│   ├── train.py             # 训练/评估入口（三组指标 + 图件 + 产物）
│   ├── api.py               # 推理接口（health / model-info / infer / review）
│   ├── scoring.py           # 概率分档与置信度门控（API 与 demo 共用）
│   ├── validate.py          # 5 折交叉验证 + 缺失/噪声鲁棒性扫描
│   ├── demo.py              # 单例演示
│   ├── static/              # 医生复核台 review.html 与渲染截图
│   ├── tests/               # 22 个用例
│   ├── 测试记录.md
│   └── artifacts/           # 训练产物与验证产物（已入库，可由 fusion.train / fusion.validate 再生）
├── tests/
│   └── test_api.py          # 第 1 项 11 个用例
└── data/
    └── triage.db            # 运行后生成（已 gitignore）
```

> 环境变量：`TRIAGE_DB` 指定采集库路径；`FUSION_MODEL` 指定融合模型路径。测试均用临时库/临时模型，互不影响。

## 数据说明（合规）

- 第 1 项只接受三类标记：`authorized` / `public_demo` / `simulated`，且必须与 `data_source_tag` 成对一致，不一致 422 拒收。
- 第 2 项**全部为程序生成合成数据**（`synthetic_simulated`），不含任何真实影像或病历；模型产物与接口响应均带 `not_for_clinical: true`。
- 不采集姓名、身份证、手机号等身份信息；影像仅以 `image_id` 引用。
- 演示、截图、测试记录均标注「模拟样例，非临床数据」。
- 详细许可与真实数据接入前置条件见 `docs/04-数据与许可说明.md`。

## 已知限制

- 融合模型在合成数据上训练，指标只能说明流程可运行，**不代表临床性能**；概率在合成样例上接近饱和。
- 接口因此默认按 `probability_bands` 分档展示，并用 `top1_top2_margin < 0.10` 做低置信门控（降一档优先级并留痕）；阈值是经验默认值，未用真实数据验证。
- `POST /infer` 请求体为 pydantic `InferRequest`，字段说明以 `/openapi.json` 为准，不靠文档手工维护。
- 影像编码器为统计特征基线，尚未接入 BiomedCLIP / DINOv3。
- **本地路径影像只允许读 `data/images/`（`inference.image_root`）之下的文件**，`..`、符号链接、同前缀目录都会被拒；该目录已被 `.gitignore` 忽略，影像不会误提交。data URI / base64 不受此限（见《06-推理接口.md》§5.7）。
- 推理接口无鉴权、无速率限制，禁止暴露公网。

## 未完成事项（下一步）

- [ ] 鉴权方案与网关前缀（与龙俊熙确认，原型当前无鉴权）
- [ ] 影像服务对接：`image_id` 受控取图（与张斌确认）
- [ ] 复核展示端字段对齐（曾静怡）
- [ ] 字段清单与王斌逐项确认后冻结 v1.0
- [ ] 真实/公开数据申请与去标识，重估指标与校准
- [ ] 影像骨干替换为 BiomedCLIP（需装 torch cu128 + open_clip_torch）
- [x] 影像本地路径白名单（`inference.image_root`），越界 40002 拒绝
- [x] 5 折交叉验证与缺失/噪声鲁棒性扫描（`fusion/validate.py` → `artifacts/validation.json`）
- [x] 模型权重已入库（`artifacts/model.pkl`，6.8KB，可由 `fusion.train` 再生），`artifacts/` 不加入 `.gitignore`，便于他人克隆后直接跑接口
- [x] 已提交 `feature/yangrenjie-screening` 分支并发起 PR #12（目标 `develop`，待审查）
