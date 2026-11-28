# 口腔智护 · 第一阶段前端
## 患者端新增入口

患者端现已支持本地账号、健康建档、模拟筛查、报告、预约、治疗资料查看、康复日志、留言和科普收藏。完整清单、接口、数据库及已知限制见 [患者端交付说明](../docs/patient-portal-delivery.md)。

患者端需 Node.js 24.14 或更新的 24.x，在本目录运行 `npm ci` 后运行 `npm run dev:patient`，同时启动 8787 API 与 5173 前端。也可双击 `../scripts/start-patient.bat`。访问 http://127.0.0.1:5173/patient/login 。AI、医院号源及演示医生回复有明确模拟标记。下面保留第一阶段入口与演示说明，供原模块参考。

本地可交互科研原型；React + TypeScript + Vite。门户、业务与平台详情、模拟登录、三角色工作台占位及患者资料确认。未连接真实认证、业务 API 或医学模型。

## 启动
Node.js 22.12+（本次实际使用24.18），npm。
```powershell
cd "D:\Project\Chat GPT\AI+Cancer\GoldenSeed-OralCancer-AI\frontend"
npm ci
npm run dev
```
打开 http://127.0.0.1:5173/ 。默认仅监听本机，不公开发布。
```powershell
npm test
npm run typecheck
npm run build
npm run preview -- --port 4173
```

## 演示
工作人员入口 /staff/login；患者入口 /patient/login。
公开虚构账号：demo.doctor、demo.imaging、demo.patient。统一演示密码 demo123。
也可直接点击角色演示按钮。患者首次进入需核对虚构资料，无需重新填写。
sessionStorage 只保存角色及确认状态；localStorage 可选记住内置演示账号。密码只存在于组件临时状态，提交后清空，不写入存储、不发送请求。
前端角色状态不能作为真实认证或访问控制。

## 目录
src/components：品牌、公共布局、教育模型呈现。
src/pages：门户、说明、登录、确认、角色占位与错误状态。
src/data：产品文案和显式虚构资料。
src/services：独立模拟适配层及演示会话。
src/styles：设计tokens与样式。
tests：核心演示逻辑。
public/assets：授权医学教育素材，详见 ASSETS.md 和 /credits。

## 后续接入
由团队确认正式API、认证与权限协议后替换模拟适配层。后端必须重新验证身份和资源权限。完整医生、影像与患者工作台属于第二阶段。
生产部署须设置SPA回退至index.html，确保直接打开深层地址可用；当前未部署。不要使用 Vite 开发服务器作正式生产服务。

