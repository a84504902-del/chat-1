@echo off
chcp 65001 >nul
echo ====================================
echo    AI Chat - 一键打包脚本 (Windows)
echo ====================================
echo.

cd /d "%~dp0"

set "PYEXE=.venv\Scripts\python.exe"
if not exist "%PYEXE%" (
    echo [Error] 未找到项目虚拟环境 .venv
    echo 请先在本目录执行：
    echo     uv venv -p 3.11
    echo     uv pip install -r requirements.txt
    pause
    exit /b 1
)

echo [1/3] 检查并安装 PyInstaller ...
"%PYEXE%" -c "import PyInstaller; print('OK')" 2>nul
if errorlevel 1 (
    echo    未检测到 PyInstaller，正在安装 ...
    "%PYEXE%" -m pip install --upgrade pip
    "%PYEXE%" -m pip install pyinstaller
) else (
    echo    PyInstaller 已安装。
)

echo.
echo [2/3] 安装项目依赖（PySide6 / requests） ...
"%PYEXE%" -m pip install -r requirements.txt

echo.
echo [3/3] 开始打包（单文件 exe，无命令行窗口） ...
"%PYEXE%" -m PyInstaller ^
  --noconfirm ^
  --onefile ^
  --windowed ^
  --collect-all PySide6 ^
  --name "AI-Chat" ^
  main.py

echo.
echo ====================================
echo    打包完成！
echo    可执行文件位置：dist\AI-Chat.exe
echo ====================================
echo.
pause
