@echo off
cd /d "%~dp0desktop_app"
if not exist ".venv\Scripts\python.exe" (
    echo Ilk kurulum: Python sanal ortami ve paketler yukleniyor...
    python -m venv ".venv"
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\pip.exe" install -r "requirements.txt"
)
start "" ".venv\Scripts\pythonw.exe" "main.py"
