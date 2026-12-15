@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo === Сборка SunshineLauncher115.exe (Sunshine Launcher 1.1.5) для Windows 7 ===
echo Нужен установленный Python 3.8.10 (последняя официальная версия для Windows 7).
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo [Ошибка] Не найден запускатель py. Установите Python 3.8.10 с python.org.
    pause
    exit /b 1
)

py -3.8 -c "import sys; print(sys.version)" >nul 2>nul
if errorlevel 1 (
    echo [Ошибка] Python 3.8 не найден. Установите Python 3.8.10 (x86 или x64) для Windows 7.
    pause
    exit /b 1
)

if not exist ".venv_win7\Scripts\python.exe" (
    echo Создаю виртуальное окружение .venv_win7 ...
    py -3.8 -m venv .venv_win7
    if errorlevel 1 (
        echo [Ошибка] Не удалось создать виртуальное окружение.
        pause
        exit /b 1
    )
)

call ".venv_win7\Scripts\activate.bat"
python -m pip install --upgrade "pip<25.1"
python -m pip install "pyinstaller==5.13.2"
if errorlevel 1 (
    echo [Ошибка] Не удалось установить PyInstaller.
    pause
    exit /b 1
)

echo Устанавливаю необязательные компоненты: Pillow (обложки JPG) и libtorrent (встроенные загрузки)...
python -m pip install "Pillow==10.4.0"
if errorlevel 1 echo [Предупреждение] Pillow не установлен — PNG/GIF-обложки продолжат работать.
python -m pip install libtorrent
if errorlevel 1 echo [Предупреждение] libtorrent не установлен — exe будет открывать торренты во внешнем клиенте.

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

set EXTRA=
python -c "import libtorrent" >nul 2>nul
if not errorlevel 1 set EXTRA=--collect-all libtorrent

pyinstaller --noconfirm --clean --onefile --windowed --name SunshineLauncher115 --icon assets\app.ico ^
    --add-binary "vendor\vc140_win7_x64\msvcp140.dll;." ^
    --add-binary "vendor\vc140_win7_x64\vcruntime140.dll;." ^
    --add-binary "vendor\vc140_win7_x64\vcruntime140_1.dll;." ^
    %EXTRA% launcher.py
if errorlevel 1 (
    echo [Ошибка] Сборка не удалась.
    pause
    exit /b 1
)

echo.
echo Готово: dist\SunshineLauncher115.exe
echo Этот файл можно скопировать на Windows 7 SP1 (x64) без установленного Python.
pause
