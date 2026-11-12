@echo off
chcp 65001 >nul
setlocal DisableDelayedExpansion
set "REPO_URL=https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI.git"
rem 项目统一切换到 develop 后，只需将下一行改为 develop。
set "TARGET_BRANCH=feature/fe-round01-final-fixes"
set "PROJECT_DIR=%USERPROFILE%\GoldenSeed-OralCancer-AI"
echo.
echo === 口腔智护：获取或更新项目 ===
where git >nul 2>&1
if errorlevel 1 goto no_git
if exist "%PROJECT_DIR%" goto existing
echo 首次下载可能要求使用你自己的 GitHub 账号登录，请按 Git 提示操作。
git clone --branch "%TARGET_BRANCH%" --single-branch "%REPO_URL%" "%PROJECT_DIR%"
if errorlevel 1 goto clone_failed
if not exist "%PROJECT_DIR%\frontend\package.json" goto clone_failed
goto success

:existing
if not exist "%PROJECT_DIR%\.git" goto not_repository
git -C "%PROJECT_DIR%" rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 goto not_repository
for /f "delims=" %%R in ('git -C "%PROJECT_DIR%" remote get-url origin 2^>nul') do set "ACTUAL_REMOTE=%%R"
if not "%ACTUAL_REMOTE%"=="%REPO_URL%" goto wrong_remote
for /f "delims=" %%B in ('git -C "%PROJECT_DIR%" branch --show-current 2^>nul') do set "ACTUAL_BRANCH=%%B"
if not "%ACTUAL_BRANCH%"=="%TARGET_BRANCH%" goto wrong_branch
git -C "%PROJECT_DIR%" status --porcelain --untracked-files=all >nul 2>&1
if errorlevel 1 goto update_failed
for /f "delims=" %%S in ('git -C "%PROJECT_DIR%" status --porcelain --untracked-files^=all') do goto dirty
for /f "delims=" %%H in ('git -C "%PROJECT_DIR%" rev-parse HEAD 2^>nul') do set "BEFORE_HEAD=%%H"
if not defined BEFORE_HEAD goto update_failed
echo 正在检查远端更新；如有登录提示，请使用你自己的 GitHub 账号。
git -C "%PROJECT_DIR%" fetch origin "%TARGET_BRANCH%"
if errorlevel 1 goto update_failed
for /f "delims=" %%H in ('git -C "%PROJECT_DIR%" rev-parse FETCH_HEAD 2^>nul') do set "REMOTE_HEAD=%%H"
if not defined REMOTE_HEAD goto update_failed
git -C "%PROJECT_DIR%" merge-base --is-ancestor "%BEFORE_HEAD%" "%REMOTE_HEAD%"
if errorlevel 1 goto local_ahead
git -C "%PROJECT_DIR%" diff --no-renames --name-only --diff-filter=A "%BEFORE_HEAD%" "%REMOTE_HEAD%" -- >nul
if errorlevel 1 goto update_failed
for /f "eol=| delims=" %%F in ('git -C "%PROJECT_DIR%" -c core.quotepath^=false diff --no-renames --name-only --diff-filter^=A "%BEFORE_HEAD%" "%REMOTE_HEAD%" --') do if exist "%PROJECT_DIR%\%%F" goto file_collision
git -C "%PROJECT_DIR%" pull --ff-only . "%REMOTE_HEAD%"
if errorlevel 1 goto update_failed
if not exist "%PROJECT_DIR%\frontend\package.json" goto update_failed
for /f "delims=" %%H in ('git -C "%PROJECT_DIR%" rev-parse HEAD 2^>nul') do set "AFTER_HEAD=%%H"
if not defined AFTER_HEAD goto update_failed
if not "%AFTER_HEAD%"=="%REMOTE_HEAD%" goto local_ahead
if "%BEFORE_HEAD%"=="%AFTER_HEAD%" echo 当前已经是最新版本。
if not "%BEFORE_HEAD%"=="%AFTER_HEAD%" echo 已安全更新到最新版本。
goto success

:success
echo.
echo 获取成功："%PROJECT_DIR%"
echo 当前分支和版本：
git -C "%PROJECT_DIR%" branch --show-current
git -C "%PROJECT_DIR%" log -1 --format="%%h %%s"
echo 接下来请双击“一键启动前端.bat”。
start "" explorer.exe "%PROJECT_DIR%"
pause
exit /b 0
:no_git
echo 未找到 Git。请从 https://git-scm.com/download/win 下载安装 Git for Windows。
echo 安装完成后关闭此窗口，重新双击本文件。
goto fail
:not_repository
echo 目标文件夹已存在，但不是有效的 Git 项目："%PROJECT_DIR%"
echo 为保护现有文件，请先自行检查该文件夹；本工具不会覆盖它。
goto fail
:wrong_remote
echo 目标文件夹的远程仓库与本项目不一致，已停止更新。
goto fail
:wrong_branch
echo 当前项目不在本工具指定的分支，已停止更新，不会自动切换分支。
goto fail
:local_ahead
echo 本地基线与远端版本不一致，可能包含本地提交；未覆盖，请联系项目负责人。
goto fail
:file_collision
echo 远端新增文件与本地已有文件冲突，已停止更新并保留本地文件。
echo 请联系项目负责人确认冲突后再更新。
goto fail
:dirty
echo 项目中有未提交或未跟踪的文件，已停止更新，未覆盖你的修改。
echo 请联系项目负责人协助保存或整理更改。
goto fail
:clone_failed
echo 下载失败。请确认网络正常、你的 GitHub 账号有私有仓库访问权限，并完成 Git 登录。
echo 如果留下了不完整的目标文件夹，请先自行检查并处理后重试。
goto fail
:update_failed
echo 更新失败。可能是网络、登录或分支历史不一致；未强制覆盖，请联系项目负责人。
goto fail
:fail
echo.
pause
exit /b 1
