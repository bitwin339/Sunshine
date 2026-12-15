@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo === Сборка установщика Sunshine Launcher 1.1.5 ===

if not exist "dist\SunshineLauncher115.exe" (
    echo [Ошибка] Не найден dist\SunshineLauncher115.exe.
    echo Сначала запустите build_win7.bat, затем повторите build_installer.bat.
    pause
    exit /b 1
)

if not exist "installer\SunshineLauncher.iss" (
    echo [Ошибка] Не найден installer\SunshineLauncher.iss.
    pause
    exit /b 1
)

set "ISCC="
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if not defined ISCC (
    where ISCC.exe >nul 2>nul
    if not errorlevel 1 set "ISCC=ISCC.exe"
)

if not defined ISCC (
    echo [Ошибка] Не найден компилятор Inno Setup 6 ^(ISCC.exe^).
    echo Установите Inno Setup 6.7.4: https://jrsoftware.org/isdl.php
    echo После установки запустите build_installer.bat ещё раз.
    pause
    exit /b 1
)

echo Компилятор: %ISCC%
"%ISCC%" "installer\SunshineLauncher.iss"
if errorlevel 1 (
    echo [Ошибка] Не удалось собрать установщик.
    pause
    exit /b 1
)

echo.
echo Готово: dist\SunshineLauncher115-Setup-1.1.5.exe
echo Установщик не требует прав администратора и совместим с Windows 7 SP1 x64 и новее.
pause
