# 乳腺智护 · 乳腺肿瘤全程管理平台

## 项目简介

乳腺智护是面向金种子杯的科研原型，覆盖良性和恶性乳腺肿瘤的评估、诊疗管理与随访。医生、患者和影像病理工作人员可围绕同一份患者档案协作。

[查看演示分支与启动说明](https://github.com/WuLuoshe/GoldenSeed-Breast-Platform/tree/feature/breast-public-frontend#readme)

## 建设目标

让医生能从检查资料追溯到分流依据、诊疗记录和随访反馈，让患者能查看随访计划并提交反馈。

## 功能方向

- **前期检查与评估**：整理症状、影像和病理资料，供医生复核，记录待定、良性、恶性或排除肿瘤的分流结果。
- **中期诊疗管理**：分别展示良性与恶性肿瘤的管理流程，记录诊疗事件和阶段评估。
- **后期随访与康复**：医生制定随访计划，患者提交反馈，医生复评并更新记录。

演示分支使用模拟数据展示 AI 辅助阅片流程。演示指标不能用于评价真实模型的性能。

## 技术栈

演示前端使用 React、TypeScript 和 Vite，后端使用 Python、FastAPI 和 SQLAlchemy，本地演示使用 SQLite。

## 项目目录规划

当前 `main` 分支仅包含项目说明和协作配置。运行演示请使用上方链接中的演示分支。

```text
.
├── README.md
├── CONTRIBUTING.md
├── .gitignore
└── .github/
    └── PULL_REQUEST_TEMPLATE.md
```

## 团队协作

`main` 保存稳定版本，`develop` 用于日常集成。队员从 `develop` 创建 `feature/*` 或 `fix/*` 分支，通过 Pull Request 合并至 `develop`；项目负责人审核后再通过 Pull Request 将 `develop` 合并至 `main`。详见 [协作规范](CONTRIBUTING.md)。

## 免责声明

本项目属于竞赛科研原型，不构成临床诊断或治疗建议，不得直接用于临床决策。