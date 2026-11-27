# 公开数据集与非患者样本

## SMART-OM 口腔黏膜数据集

第一级验收使用 SMART-OM v1 标注分组中的一张口腔病灶 JPEG。论文记载，所有参与者均在检查和拍摄影像前书面同意匿名影像用于研究和公开共享，发布数据的影像采集排除了面部特征。数据集发布页提供 CC BY 4.0 许可。来源见 [论文与伦理说明](https://www.nature.com/articles/s41597-026-06954-5) 和 [Figshare 数据集 v1](https://doi.org/10.6084/m9.figshare.31341790.v1)。

此前验收选取了一张公开样本，在本机重编码 JPEG 以移除 EXIF 和其他来源元数据，并使用虚拟就诊、文件摘要白名单和独立的授权证据引用。本机验收样本、标注副本和临时数据库已清理。源码交付包只附带下文的非患者插图。

来源标注为 VIA 格式。验收时把一张图和对应的一个多边形转换为本地 COCO 子集，检查了图像尺寸、坐标范围和非零面积。质检 API 读取 JPEG，COCO 标注用于核对该图的来源和几何信息。

复现时，从指定版本选择样本，在本地核对发布授权并清理元数据。将处理后文件的实际 SHA-256 加入 `APPROVED_PUBLIC_IMAGE_SHA256` 后启动服务，多个摘要用空格分隔。新样本需登记自己的证据 UUID，再运行以下命令。

```powershell
python -m scripts.demo --public-image <已核验的本地JPEG> --public-evidence-ref <该样本的证据UUID>
```

演示脚本核对对象回读字节、任务终态、质检结果持久化和同意 ID 审计。质检模型仍使用占位 Provider。

## 随仓库提供的公开解剖插图

本次使用 Wikimedia Commons 收录的 [Mouth and salivary gland ku](https://commons.wikimedia.org/wiki/File:Mouth_and_salivary_gland_ku.png)，原作 OpenStax，Commons 版本由 Biyolojiyabikurdi 上传，页面列为 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。仓库 `fixtures/public-mouth.png` 是从来源下载的原字节，没有再编辑。SHA-256：

```text
93fc0120ddc2f438ec173061764c0aeed14d30bb6310926787ae86e8df433388
```

这张公开口腔解剖图可用于快速检查数据流。

已核查两个候选：[MeMoSA 论文](https://www.nature.com/articles/s41597-026-06998-7) 指向需要登录的 [Workbench](https://workbench.memosa.my/)；[Zenodo 的口腔癌标注数据集](https://zenodo.org/records/10664056) 公开目录，但限制下载图像文件。未申请权限，也未导入这两个临床数据集。

PowerShell 下，启动前设置：

```powershell
$env:APPROVED_PUBLIC_IMAGE_SHA256='93fc0120ddc2f438ec173061764c0aeed14d30bb6310926787ae86e8df433388'
docker compose up --build --wait
python -m scripts.demo --public-image fixtures/public-mouth.png --expect-provider local_stub
```

本地备用模式在启动器的终端设置相同变量并重启。脚本验证上传、对象字节一致性、任务结束、质量结果写入及访问/推理审计。后端不会从互联网自动下载任何样本。

内置插图使用许可记录编号 `59d1fe05-09b9-422b-9f92-08bd143ef006` 关联本页出处。对其他样本，先核对数据集条款、适用的影像单独同意和样本的去标识情况，将核验材料保存在本地并为其登记 UUID。启动前将样本的 SHA-256 加入 `APPROVED_PUBLIC_IMAGE_SHA256`，再运行 `python -m scripts.demo --public-image <本地样本文件> --public-evidence-ref <已登记的UUID>`。摘要只证明文件与核验时一致。带实际患者影像的样本仍需有覆盖其分析用途的单独同意证据。

历史公开样本如果没有关联凭证，新的推理请求会返回 `CONSENT_REQUIRED`。核验凭证后可重新上传。
