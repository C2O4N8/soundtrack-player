@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "rc=1"
set "base=%~dp0"
if exist "%~dp0app.py" set "base=%~dp0.."
pushd "%base%" || goto :badpath
if not exist "webplayer\requirements.txt" goto :incomplete
if not exist "webplayer\app.py" goto :incomplete
set "venv=.venv\Scripts\python.exe"
set "check=import sys; sys.exit(0 if sys.maxsize > 2**32 and sys.version_info >= (3, 10) else 1)"

echo [1/4] 检查 Python 环境...
if exist "%venv%" goto :verify
py -3.13 -c "%check%" >nul 2>&1
if errorlevel 1 goto :pythonpath
py -3.13 -m venv .venv
if errorlevel 1 goto :venvfailed
goto :verify

:pythonpath
python -c "%check%" >nul 2>&1
if errorlevel 1 goto :nopython
python -m venv .venv
if errorlevel 1 goto :venvfailed

:verify
"%venv%" -c "%check%"
if errorlevel 1 goto :venvfailed
"%venv%" -m pip --version >nul 2>&1
if errorlevel 1 "%venv%" -m ensurepip
if errorlevel 1 goto :pipfailed
echo [2/4] 安装播放器依赖，首次运行需要联网...
"%venv%" -m pip install --disable-pip-version-check -r "webplayer\requirements.txt"
if errorlevel 1 goto :pipfailed
cd webplayer || goto :incomplete
set "venv=..\.venv\Scripts\python.exe"
echo [3/4] 验证本地服务...
"%venv%" -c "import app"
if errorlevel 1 goto :importfailed
echo [4/4] 准备 Windows 桌面窗口...
"%venv%" "native\restore_sdk.py"
if errorlevel 1 goto :webonly
if exist "native\SoundtrackHost.exe" goto :ready
if not exist "native\build.ps1" goto :webonly
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "native\build.ps1"
if errorlevel 1 goto :webonly
if not exist "native\SoundtrackHost.exe" goto :webonly

:ready
echo 安装完成。双击 musicdl-desktop.cmd 打开桌面版，或双击 musicdl-web.cmd 运行浏览器版。
echo 桌面版需要系统安装 Microsoft Edge WebView2 Runtime。
set "rc=0"
goto :done

:badpath
echo 无法打开安装目录。请先将压缩包完整解压到可写目录。
goto :exit
:incomplete
echo 文件不完整。请将整个压缩包解压到同一目录后再运行 setup.cmd。
goto :done
:nopython
echo 找不到兼容的 64 位 Python。建议安装 Python 3.13 x64，勾选 Add Python to PATH 后重试。
goto :done
:venvfailed
echo 无法创建或使用 .venv。请检查目录写入权限和 Python 版本，建议使用 Python 3.13 x64。
goto :done
:pipfailed
echo 依赖安装失败。请查看上方错误，检查网络连接和 Python 版本，再运行 setup.cmd。
goto :done
:importfailed
echo 本地服务加载失败。请查看上方错误，确认文件完整并重新安装。
goto :done
:webonly
echo 桌面组件准备失败。请查看上方错误，检查 NuGet 网络连接和 .NET Framework 后重试。
echo 浏览器版已安装，可双击 musicdl-web.cmd 启动后访问窗口显示的本地地址。
set "rc=2"
:done
popd
:exit
if /i not "%~1"=="--no-pause" pause
exit /b %rc%
