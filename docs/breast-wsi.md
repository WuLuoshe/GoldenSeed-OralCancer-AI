# 乳腺肿瘤平台 WSI 演示

从工作人员登录页进入「影像工作人员演示」。左上角选择公开切片。滚轮或工具栏调整缩放，拖动可平移，右下角缩略图可以定位。「全览」恢复整张切片的视图。工具栏显示相对全览的缩放倍数。

选「框选」，在切片上拖出矩形，再点「保存框选」。右栏可以定位和删除已有标注。标注以原图左上角为原点，保存整数像素坐标 `x / y / width / height`。同一浏览器和站点刷新后可恢复。切片文件名、大小或修改时间变化时，模块会按新切片处理。

这一页用于公开切片展示和人工标注演示。病例档案关联在统一接口联调阶段接入。

## 配置切片目录

在仓库之外准备切片目录。只放用于本机演示的合规研究样本，原始切片留在 Git 仓库之外。目录结构如下，每个数据集至少有一张可读切片时才会出现在工作台。

```text
datasets-public/
  CAMELYON/normal_108.tif
  ACROBAT/<切片>.tif
  BCNB/<切片>.tif
```

- **CAMELYON**。示范样本 [normal_108.tif](https://camelyon-dataset.s3.us-west-2.amazonaws.com/CAMELYON16/images/normal_108.tif) 约 327 MB，下载完整后放到 `CAMELYON` 目录。这是乳腺癌相关淋巴结的 H&E 切片，`normal` 是数据集的淋巴结标签。 [官方数据说明](https://camelyon17.grand-challenge.org/Data/)
- **ACROBAT**。从 [SND 官方数据页](https://researchdata.se/en/catalogue/dataset/2022-190-1/1) 获取一个数据包，将其中的通用分块 TIFF 解压到 `ACROBAT` 目录。官方全分辨率层为 10×。首次试用只需挑一张切片。
- **BCNB**。按[官方页面](https://bupt-ai-cz.github.io/BCNB/)的流程取得用于研究的全视野 JPEG。保留原始宽高，用 libvips 转成分块金字塔 TIFF，再放入 `BCNB` 目录。样本仓库里的肿瘤区域预览只覆盖局部。数据留在获准使用的本机环境。

BCNB 全切片转换示例。输入为已获准使用的全视野 JPEG。

```powershell
vips tiffsave path/to/slide.jpg path/to/datasets-public/BCNB/slide.tif --tile --pyramid --bigtiff --compression deflate
```

按 [T0 交接文档](breast-platform-t0-handoff.md) 启动项目。安装更新后的 Python 依赖，在启动 Python 后端的同一终端设置切片目录。

```powershell
# backend 目录
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:WSI_DATA_DIR = 'D:/workspace/codex/datasets-public'
.\.venv\Scripts\python.exe -m scripts.local
```

```powershell
# 另一个终端，frontend 目录
npm ci
npm run dev
```

打开 [工作人员登录页](http://127.0.0.1:5173/staff/login)。若目录为空，准备好切片后点「刷新切片库」。接口使用本机演示库配置，公开切片目录无需患者或病例凭据。

## 接口

- `GET /v1/wsi/slides` 返回样本目录。
- `GET /v1/wsi/slides/{dataset}/{id}` 返回切片宽高、瓦片参数和最高层编号。
- `GET /v1/wsi/slides/{dataset}/{id}/tiles/{level}/{column}_{row}.jpg` 按需返回 JPEG 瓦片。


## 第 2 棒验收记录

CAMELYON16 的 `normal_108.tif` 已以官方 MD5 核对。OpenSlide 读得原图 45,056 × 35,840 px，共 8 个原生图像层。Python 接口在概览层和最高层返回 JPEG 瓦片，越界请求返回 404。

桌面浏览器已通过缩放、平移、框选保存、刷新恢复、定位和删除检查。浏览器实测缩放时请求了更细的瓦片，标注的原图坐标保持一致。另检查了 390 px 宽度下的布局。ACROBAT 与 BCNB 的完整切片待按上面的方式接入验收。
