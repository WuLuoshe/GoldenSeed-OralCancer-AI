# 动态追踪模块（followup）

**负责人：朱益铮 ｜ 角色：02 号（动态追踪）**

对同一患者同一病灶的多时点口腔黏膜图像做配准、变化分析与前后对比，输出可被前端追踪页与分诊模块使用的结构化证据。**本模块只产出证据与指标，不写分诊等级、不下临床诊断结论。**

## 模块职责

1. **图像配准**（ECC 仿射）：消除拍摄角度 / 平移 / 尺度差异
2. **变化分析**：区分真实病灶变化与光照 / 尺度伪变化（任务书红线：像素变化 ≠ 肿瘤生长）
3. **自动标注初筛**：复用冻结视觉特征 + 逻辑回归头，给出五类分型与风险分占位
4. **病灶定位占位**：LAB 阈值 / Grad-CAM / 滑动窗口三版画框 demo，待识别模块检测框到位后替换

## 目录结构

```
modules/followup/
├── README.md
├── docs/
│   ├── 接口输出规范.md          # 前端 / 分诊对接的输入输出 schema 与字段映射
│   └── data_model.schema.json   # 患者-病灶-时点三层数据模型
└── src/
    ├── tracker.py               # 【对外接口】track() 配准 + 对比 + 指标 + 视图封装
    ├── contracts.py             # 上下游对接契约：识别结果归一化 / ID 对齐 / 分诊与追踪视图
    ├── register.py              # ECC 仿射配准
    ├── analyze_change.py        # 变化量计算 + 可靠性标记
    ├── annotate.py              # 自动标注初筛（冻结特征 + LR 头）
    ├── segment.py               # LAB 阈值病灶 mask + 生长率估计（粗 baseline）
    ├── detect_visualize.py      # LAB 阈值画框占位 demo
    ├── cam_detect.py            # Linear-CAM 热力图占位 demo
    ├── sliding_window.py        # 滑动窗口定位占位 demo
    └── build_sim_db.py          # 由 OPMD 生成模拟多时点数据集（数据准备）
```

运行时生成的 `data/`、`outputs/` 目录已被仓库根 `.gitignore` 忽略，不入库。

## 对外接口

核心函数：`src/tracker.py::track()`

```python
from tracker import track

result = track(
    baseline_path, followup_path,
    lesion_id="P-0001-L01", pair="0-1",
    patient_id="P0001",                 # 内部归一化为团队口径 P-0001
    visit_t0="T01", visit_t1="T02",
    annotation_t0=<上游 /predict 响应或占位 annotation>,
    annotation_t1=<上游 /predict 响应或占位 annotation>,
)
```

输出、字段映射与槽位分工见 `docs/接口输出规范.md`。要点：

- `tracking_view`：前端追踪槽位（`measured` / `area_change_percent` / `notice`）
- `triage_input`：分诊输入块（`image_risk` 由本模块填；`symptom` / `history` / `level` 留空给分诊模块）
- 质量拒识 / OOD 拒识 / 结果缺失的时点不进入趋势对比，并入 `reliability.unreliable_flags`

## 对接现状（W5 适配层）

- 已对齐识别模块 `/predict` 响应字段、`screening_db` 主键口径、前端追踪 / 分诊槽位。
- 当前 `annotation_t0/t1` 仍为本地占位结果；接入识别模块真实服务后直接把 `/predict` 响应传入即可。
- 病灶面积 / 生长率待识别模块实例分割 bbox/mask 到位后，在病灶框内计算；`area_change_percent` 暂为 `null`。

## 复现

数据准备脚本依赖 OPMD 数据集，根目录通过环境变量指定：

```powershell
$env:OPMD_ROOT = "<OPMD 数据集根，含 datasets/opmd/index.json 与 raw/mouth_data>"
python src\build_sim_db.py     # 生成模拟 DB 与扰动图
python src\register.py         # 配准
python src\analyze_change.py   # 变化分析
python src\annotate.py         # 自动标注初筛
python src\segment.py          # mask + 生长率
python src\tracker.py          # 批量出对比 + 指标报告
```

## 已知局限（汇报时必须说明）

- mask 为 LAB 颜色阈值粗分割，非深度学习分割，未在真实 mask 标注上验证精度。
- 自动标注为冻结特征 + LR 头初筛；微调权重未持久化，泛化能力以线性探针水平为准，不夸大。
- 模拟数据由 OPMD 图像扰动生成，非真实多时点临床数据。
- 生长率只是"颜色异常区域面积变化"，不能直接等同肿瘤生长。

## 红线

- 像素变化 ≠ 真实肿瘤生长；必须配准并通过可靠性过滤后再下结论。
- 不提交患者隐私 / 未授权影像 / 数据集 / 密钥 / 模型权重。
- 走 `feature` 分支 → PR → `develop`，不直推 `main`。
