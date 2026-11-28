@echo off
chcp 65001 >nul
cd /d "%~dp0..\frontend"
if not exist node_modules\.bin\vite.cmd (
  call npm ci
  if errorlevel 1 goto failed
)
echo 患者端地址 http://127.0.0.1:5173/patient/login
call npm run dev:patient
if errorlevel 1 goto failed
exit /b 0
:failed
echo 启动未完成，请检查上面的错误信息。请确认 Node.js 为 24.14 或更新的 24.x，并检查 5173、8787 端口。
pause
exit /b 1
