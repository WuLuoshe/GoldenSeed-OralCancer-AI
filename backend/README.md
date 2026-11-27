# 口腔智护后端 · 本地演示

V1.0 支持患者门户、跨就诊病灶 ID、模型结果复核以及 CT 重建与空间定位。现有数据库升级到迁移 `0007`。工作台接口见 [联调协议](../docs/backend-workspace-api.md)，任务书对照与合成 CT 演示见 [V1.0 联调说明](docs/v1-workflows.md)。

这是面向工程交接的非临床后端骨架。覆盖模拟患者登记、版本化病史问卷、图像采集和质检、占位病灶识别、纵向可比性检查、规则分诊、随访计划和审计。默认禁止真实患者或未批准影像入库；示例等级和随访日期不能用于实际分诊。

## 启动与验收

在本目录使用支持 `--wait` 的 Docker Compose：

```powershell
python -m scripts.configure
docker compose up --build --wait
python -m scripts.demo --expect-provider local_stub
```

API 绑定 `127.0.0.1:8000`。就绪状态见 `/health`。联调用 [docs/openapi.json](docs/openapi.json)，运行中的 `/openapi.json` 要求管理员令牌。配置脚本在本地 `.env` 中生成四个独立员工密码及数据库和对象存储密码。启动器和演示脚本在项目根目录读取生成的密码，也可由当前进程环境变量覆盖。数据库、Redis、MinIO 无宿主端口。停止服务用 `docker compose down`，数据和本地密钥卷保留。

已有部署升级时，先为四个员工账号配置独立密码。旧员工令牌需重新登录。已有 PostgreSQL 卷须先更新库内的 `oral_owner` 和 `oral_app` 角色密码，再同步修改 `.env`，以继续使用同一数据卷。修改 MinIO 密码时同时更新 MinIO 和应用使用的环境配置。POSIX 主机上的已有 `runtime` 目录须由运行账户拥有且仅该账户可访问，密钥文件与 `.env` 使用 `0600`。Windows 的 `.env` 和运行目录应放在仅当前账户可访问的位置。

首次构建需要访问 Docker Hub、Python 包索引和 Go 模块代理。MinIO 由固定的社区版源码构建，服务运行阶段在本地读写影像。
需要自定义 CA 的环境可通过 Compose 覆盖文件，把可信 CA 作为构建 secret `oral_build_ca` 传给应用和 MinIO 的 `build.secrets`。CA 只在构建时挂载。

迁移 `0003` 从审计表移除原始 IP 字段，迁移 `0005` 清除旧限流计数。新登录限流标识按分钟派生，限流操作和后台调度会清理过期计数。API 响应禁用缓存，API 运行日志省略请求值、后端异常详情和对象引用。已有备份、日志和副本按各自的保留策略处理。

迁移 `0006` 将明文幂等键替换为按账号派生的 HMAC，原客户端重试键仍然可用。升级前停用旧版 API，连接现有数据库并使用原对象映射密钥执行迁移。含任务记录的数据库无法通过降级恢复明文。旧备份及数据库日志中的历史副本按各自的保留策略处理。

没有 Docker 时，用 Python 3.14 在两个终端执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.configure
.\.venv\Scripts\python.exe -m scripts.local
```

```powershell
.\.venv\Scripts\python.exe -m scripts.demo --expect-provider local_stub
.\.venv\Scripts\python.exe -m pytest -q
```

Unix shell 下用 `.venv/bin/python`。备用方式启动独立 API 和轮询 worker，用迁移后的 SQLite 和本地文件系统；状态机、审计及领域逻辑与 Compose 共用。数据、对象和启动密钥位于默认 `runtime/`。可通过 `RUNTIME_DIR` 隔离测试运行。只有演示启动器会创建 SQLite 目录；任何方式都必须运行 Alembic。

| 验收 | 可复现操作 |
|---|---|
| 公开影像管线 | [公开样本说明](docs/public-fixture.md) 记录了 SMART-OM 口腔病灶样本的本地验收和复现方式。也可用随仓库提供的解剖插图快速核对数据流。 |
| 模拟病例 | `python -m scripts.demo`：运行三个病例、拒绝后补拍、记录审核标注、比较两次就诊、生成三类随访、完成一次随访并核验改判与导出审计。 |
| Provider 替换 | 设置 `INFERENCE_PROVIDER=hospital_sim`，重新执行 `docker compose up --build --wait` 或重启本地启动器；执行 `python -m scripts.demo --expect-provider hospital_sim`。如在同一分钟重复验收，临时提高 `UPLOADS_PER_MIN` 或使用新的演示库。 |

## API 与运行机制

- `POST /v1/auth/token` 签发 30 分钟 JWT。采集者只能访问自己登记的患者；医生可以审核全部模拟病例；管理员可以创建问卷、规则版本和查询审计。角色由统一依赖校验，病例归属也在公共函数中校验。
- JSON 请求体最多 1 MiB，影像和 CT 按各自上限读流，请求体读取时限为 30 秒。图片上传和显式任务端点需要 `Idempotency-Key`。同一账户同键同请求复用任务，同键改请求报冲突。默认每账号最多 30 个待执行或正在执行的任务。公开样本必须同时通过文件摘要白名单和同意凭证校验。轮询 `GET /v1/tasks/{task_id}` 可查看四类任务。创建者或管理员可取消未结束任务。质检拒绝是一次成功完成的质检任务，图像状态为 `rejected`。
- `ai_task` 是可恢复的调度源：Beat 周期扫描并投递 Celery，消息只含任务 ID；worker 用原子状态更新领取任务，过期租约由扫描器回收，迟到结果无法越过令牌。失败回调在数据库中记录错误、重试或终态并写审计。分诊记录、随访计划、任务完成和审计同一事务提交。
- 影像元数据只存认证加密的对象引用；对象名与患者 ID 无关。存储驱动维护原始/脱敏两个桶或目录，演示只写脱敏区。对象与 SQL 无跨存储事务；异常提交可能留下无引用对象，交接时需要独立对账清理。
- 规则 JSON 支持 `all/any/not` 和 `image_risk/symptom/history`，采用列表中首条命中的规则，最后一条为默认规则。分诊记录引用检测任务、问卷响应和规则版本。时间轴保留规则分诊等级，医生可记录一次改判，`effective_level` 返回当前等级。管理员可导出单个模拟病例的时间轴 JSON，包含影像元数据。改判和导出均写入审计。
- 演示数据库应视为可重建。仅在可丢弃的库验证回滚；禁止在需保留审计的数据库执行 `alembic downgrade base`。对象映射密钥随数据持久化，丢失后对象无法通过应用找回。

交接：[接口与错误码](docs/api.md) · [ADR](docs/adr.md) · [合规对照](docs/compliance.md) · [未知项与假设](docs/assumptions.md) · [验收记录](docs/verification.md)
