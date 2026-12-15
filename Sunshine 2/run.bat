@echo off
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    py -3.8 -c "import sys" >nul 2>nul
    if not errorlevel 1 (
        where pyw >nul 2>nul
        if not errorlevel 1 (
            start "" pyw -3.8 launcher.py
            exit /b 0
        )
        start "" py -3.8 launcher.py
        exit /b 0
    )
)

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw launcher.py
    exit /b 0
)

python launcher.py
if errorlevel 1 pause
