@echo off
chcp 65001 >nul
echo ====================================
echo    AI Chat - 一键打包脚本 (Windows)
echo ====================================
echo.

cd /d "%~dp0"

echo [1/3] 检查并安装 PyInstaller ...
python -c "import PyInstaller; print('OK')" 2>nul
if errorlevel 1 (
    echo    未检测到 PyInstaller，正在安装 ...
    python -m pip install --upgrade pip
    python -m pip install pyinstaller
) else (
    echo    PyInstaller 已安装。
)

echo.
echo [2/3] 安装项目依赖（PySide6 / requests） ...
python -m pip install -r requirements.txt

echo.
echo [3/3] 开始打包（单文件 exe，无命令行窗口） ...
pyinstaller ^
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
