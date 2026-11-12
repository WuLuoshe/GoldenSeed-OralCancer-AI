@echo off
chcp 65001 >nul
setlocal DisableDelayedExpansion
set "FRONTEND=%USERPROFILE%\GoldenSeed-OralCancer-AI\frontend"
echo.
echo === 口腔智护：启动前端 ===
where node >nul 2>&1
if errorlevel 1 goto no_node
where npm >nul 2>&1
if errorlevel 1 goto no_node
node -e "const v=process.versions.node.split('.').map(Number); process.exit(v[0]>22 || v[0]===22 && v[1]>=12 || v[0]===20 && v[1]>=19 ? 0 : 1)"
if errorlevel 1 goto old_node
if not exist "%FRONTEND%\package.json" goto no_project
if not exist "%FRONTEND%\package-lock.json" goto no_lock
cd /d "%FRONTEND%"
if errorlevel 1 goto no_project
if not exist "node_modules" goto install
if not exist "node_modules\.bin\vite.cmd" goto confirm_install
node -e "const fs=require('fs'),c=require('crypto');try{const hash=c.createHash('sha256').update(fs.readFileSync('package-lock.json')).digest('hex');process.exit(fs.readFileSync('node_modules/.oralcare-lock-sha256','utf8').trim()===hash?0:1)}catch(e){process.exit(1)}"
if errorlevel 1 goto confirm_install
call npm ls --depth=0 >nul 2>&1
if errorlevel 1 goto confirm_install
goto launch
:confirm_install
echo 检测到依赖锁文件变化、缺少安装记录或现有依赖不完整。
echo 重新安装会替换 node_modules 文件夹，不会修改项目源码。
choice /c YN /n /m "是否现在重新安装依赖？[Y/N] "
if errorlevel 2 goto install_skipped
if errorlevel 1 goto install
goto install_skipped
:install
echo 正在按项目锁定的版本安装依赖，首次运行可能需要几分钟……
call npm ci
if errorlevel 1 goto install_failed
node -e "const fs=require('fs'),c=require('crypto');fs.writeFileSync('node_modules/.oralcare-lock-sha256',c.createHash('sha256').update(fs.readFileSync('package-lock.json')).digest('hex'))"
if errorlevel 1 goto install_failed
:launch
echo.
echo 前端启动中。请在浏览器打开：http://127.0.0.1:5173/
echo 展示期间请保持此窗口打开；结束时关闭窗口即可。
call npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
echo.
echo 前端已停止。如果没有成功启动，请检查上面的错误信息或联系项目负责人。
pause
exit /b 1
:no_node
echo 未找到 Node.js 或 npm。请从 https://nodejs.org/ 下载安装 LTS 版本。
echo 安装完成后关闭此窗口，重新双击本文件。
goto fail
:old_node
echo Node.js 版本过旧。请安装 Node.js 20.19 或更新的受支持 LTS 版本。
goto fail
:no_project
echo 没有找到项目。请先双击“一键获取项目.bat”下载项目。
goto fail
:no_lock
echo 项目缺少 package-lock.json，无法按锁定版本安装依赖，请联系项目负责人。
goto fail
:install_failed
echo 依赖安装失败。请检查网络、Node.js 版本或联系项目负责人，然后重试。
goto fail
:install_skipped
echo 已取消重新安装，前端未启动。准备好后请重新运行本文件。
goto fail
:fail
echo.
pause
exit /b 1
