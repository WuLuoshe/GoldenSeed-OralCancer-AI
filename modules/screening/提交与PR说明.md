# 提交与 PR 说明

> 口腔智护 V1.0 · 杨人杰｜2026-11-16
> 目标：把第 1、2 项交付按协作规范推入远程仓库，并发 PR 到 `develop`。

## 1. 现状与前置条件

| 项 | 状态 |
|---|---|
| 远程仓库 | `https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI`（私有，未登录访问返回 404） |
| 本地工作目录 | `E:\金种子\GoldenSeed-OralCancer-AI-develop`，**不是 git 仓库**（无 `.git`），是下载的源码包 |
| 本机 git | 未安装（PATH 中无 git，常见安装目录也无） |
| GitHub Desktop | 已安装（3.6.7），可用于 clone / 提交 / 推送 |

**结论**：必须先具备 git 能力（安装 Git 或使用 GitHub Desktop），再把 `modules/screening/` 迁入克隆下来的仓库，才能提交。

## 2. 分支与提交规划

- 分支名：`feature/yangrenjie-screening`
- 基线分支：`develop`（若无此分支，先从 `main` 建 `develop` 再由其拉 feature，符合「feature → develop → main」规范）
- 建议拆成 2 个提交，便于审查：

```text
commit 1  feat(screening): 症状与病史采集接口、字段字典与文档
          新增 modules/screening/api、tests/test_api.py、docs/01~03、测试记录.md

commit 2  feat(screening): 多模态融合与辅助提示（合成数据验证）
          新增 modules/screening/fusion、docs/04~07、README.md
```

提交信息示例（commit 1）：

```text
feat(screening): 症状与病史采集接口、字段字典与文档

- 33 字段分 4 组的字段字典，作为单一事实来源，接口直接返回
- 缺失分 block/warn/optional 三档，来源区分 patient/clinician/system
- authorization_status 与 data_source_tag 强制成对校验，不一致 422
- FastAPI + SQLite 原型，6 个接口，11 个 pytest 用例通过
```

提交信息示例（commit 2）：

```text
feat(screening): 多模态融合与辅助提示（合成数据验证）

- 影像 31 维统计特征 + 症状 29 维编码，融合 60 维；含影像/症状单支消融
- 合成数据生成、温度校准、红旗规则、逐特征贡献解释
- 推理接口 health / model-info / infer / review，真实 HTTP 冒烟通过
- 测试集 n=500：融合 acc5 0.992，仅影像 0.876，仅症状 0.958
- 22 个融合用例 + 11 个采集用例，共 33 passed
```

提交信息示例（commit 3）：

```text
feat(screening): 影像路径白名单 + 交叉验证与鲁棒性下界

- preprocess 增加 resolve_within：本地影像只允许读 image_root 之下，越界 40002
- infer 相对路径按 image_root 解析；model-info 暴露 image_policy
- 新增 fusion/validate.py：5 折 CV（每类 600）与缺失/噪声扫描，产出 validation.json 与两张图
- 融合 acc5 0.9803 ± 0.0100（CV）；症状缺失 30% → 0.75，影像加性噪声 0.5σ 仅 -0.8pp
- 33 passed（22 融合 + 11 采集）
```

## 3. PR 标题与正文模板

标题：`feat(screening): 癌前多模态辅助分诊——症状采集与融合提示（v0.1）`

正文：

```markdown
## 范围
任务书第 1 项（症状与病史信息采集）与第 2 项（多模态融合与辅助提示）。

## 做了什么
- 字段字典 + 采集/存储/缺失校验接口（33 字段、三档缺失、来源留痕、授权与来源成对校验）
- 融合模型：31 维影像 + 29 维症状 → 五类辅助提示概率 + 高风险概率 + 复核优先级 + 红旗 + 特征贡献
- 合成数据生成、训练脚本、推理接口、演示脚本

## 验证
- `pytest tests fusion/tests -q` → 33 passed（22 融合 + 11 采集）
- 真实 uvicorn 冒烟：health / model-info / infer 200，缺主诉 422，未知 record_id 404
- 指标见 docs/05-实验报告.md；测试细节见 fusion/测试记录.md

## 数据合规
全部为程序生成合成样例（synthetic_simulated），不含真实影像与病历；接口固定 review_required=true 与免责声明，不输出确诊结论。

## 未完成项
见 docs/07-未完成项说明.md（真实数据、BiomedCLIP 骨干、复核页迁移正式前端、鉴权联调、字段冻结）。

## 审查关注点
1. 融合特征口径是否与字段字典一致
2. 缺失校验分级是否过严（block 仅主诉与部位）
3. artifacts 入库口径：`model.pkl`（6.8KB）已入库，`metrics.json` / `dataset_manifest.json` 为文本产物，均可由 `fusion.train` 再生
```

## 4. 入仓前检查清单

- [ ] 不含 `.venv-04/`、`__pycache__/`、`.pytest_cache/`、`data/triage.db`
- [ ] 不含真实患者信息、影像、密钥（已扫描：无）
- [ ] 无 >2MB 文件（当前最大为 `fusion/artifacts/sample_images.png` 1.2MB，属合成样例展示图，可提交）
- [ ] `.gitignore` 已覆盖 `.venv-04/`、`data/*.db`、`*.pt` 等权重格式
- [ ] 文档与代码口径一致（31 维影像 / 29 维症状 / 60 维融合；33 用例）
- [ ] `docs/07-未完成项说明.md` 已随提交附上

## 5. 操作步骤（具备 git 后）

```powershell
# 1) 克隆到独立目录，避免覆盖现有工作副本
cd E:\金种子
git clone https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI.git repo
cd repo
git switch -c feature/yangrenjie-screening origin/develop   # 无 develop 则用 main

# 2) 只迁入模块，不带虚拟环境与运行期数据
robocopy "E:\金种子\GoldenSeed-OralCancer-AI-develop\modules\screening" ".\modules\screening" /E `
  /XD ".venv-04" "__pycache__" ".pytest_cache" "data"

# 3) 提交（按第 2 节拆两次）
git add modules/screening/api modules/screening/tests modules/screening/docs/01-字段说明.md modules/screening/docs/02-采集流程.md modules/screening/docs/03-接口约定.md modules/screening/测试记录.md
git commit -m "feat(screening): 症状与病史采集接口、字段字典与文档"

git add modules/screening/fusion modules/screening/docs modules/screening/README.md
git commit -m "feat(screening): 多模态融合与辅助提示（合成数据验证）"

# 4) 推送并开 PR
git push -u origin feature/yangrenjie-screening
```

推送后到仓库页面发起 PR：`feature/yangrenjie-screening` → `develop`，粘贴第 3 节正文，指定审查人。

## 6. 若改用 GitHub Desktop

1. `File → Clone repository`，选 `WuLuoshe/GoldenSeed-OralCancer-AI`，克隆到 `E:\金种子\repo`；
2. 在 `Current branch` 下拉里基于 `develop` 新建 `feature/yangrenjie-screening`；
3. 用资源管理器把 `modules\screening` 拷进克隆目录（排除 `.venv-04`、`__pycache__`、`data`）；
4. 在 Changes 里勾选文件，分两次 Summary 提交（文案同第 2 节）；
5. 点 `Push origin`，再点 `Create Pull Request` 打开网页填写第 3 节正文。

## 7. 验收证据索引

| 证据 | 位置 |
|---|---|
| 第 1 项 11 用例运行输出 | `测试记录.md` |
| 融合 22 用例 + HTTP 冒烟（含路径白名单） | `fusion/测试记录.md` |
| 指标、消融、误差、校准 | `docs/05-实验报告.md`、`fusion/artifacts/metrics.json` |
| 数据构成与许可 | `docs/04-数据与许可说明.md` |
| 接口约定与真实响应 | `docs/03-接口约定.md`、`docs/06-推理接口.md` |
| 未完成项 | `docs/07-未完成项说明.md` |
| 混淆矩阵 / 样例图 | `fusion/artifacts/confusion_matrix.png`、`sample_images.png` |
| 交叉验证与鲁棒性下界 | `fusion/artifacts/validation.json`、`cv_box.png`、`robustness_curve.png` |
