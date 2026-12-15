@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

echo === Загрузка проекта Sunshine на GitHub (bitwin339/Sunshine) ===
echo.

set "GIT="
where git >nul 2>nul
if not errorlevel 1 set "GIT=git"
if not defined GIT if exist "%LOCALAPPDATA%\SunshineTools\PortableGit\cmd\git.exe" set "GIT=%LOCALAPPDATA%\SunshineTools\PortableGit\cmd\git.exe"
if not defined GIT if exist "C:\Program Files\Git\cmd\git.exe" set "GIT=C:\Program Files\Git\cmd\git.exe"
if not defined GIT (
    echo [Ошибка] Git не найден.
    echo Установите Git for Windows: https://git-scm.com/download/win
    echo Или GitHub Desktop: https://desktop.github.com/
    echo После установки запустите upload_to_github.bat ещё раз.
    pause
    exit /b 1
)
echo Git: %GIT%

set "REPO_URL=https://github.com/bitwin339/Sunshine.git"
set "WORK=%TEMP%\SunshineGitUpload"

if not exist "%WORK%\.git" (
    if exist "%WORK%" rmdir /s /q "%WORK%"
    echo Клонирую репозиторий во временную папку...
    "%GIT%" clone "%REPO_URL%" "%WORK%"
    if errorlevel 1 (
        echo [Ошибка] Не удалось клонировать репозиторий. Проверьте интернет и доступ к GitHub.
        pause
        exit /b 1
    )
) else (
    echo Использую уже подготовленную временную копию.
    "%GIT%" -C "%WORK%" pull --ff-only origin main >nul 2>nul
)

echo Копирую файлы проекта (включая папки Sunshine 2, sunshine, dist, docs, vendor, tests)...
robocopy "%~dp0" "%WORK%" /E /XD .git .venv .venv_win7 build __pycache__ /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
    echo [Ошибка] Не удалось скопировать файлы проекта.
    pause
    exit /b 1
)

cd /d "%WORK%"
"%GIT%" config user.name >nul 2>nul
if errorlevel 1 "%GIT%" config user.name "bitwin339"
"%GIT%" config user.email >nul 2>nul
if errorlevel 1 "%GIT%" config user.email "bitwin339@users.noreply.github.com"

"%GIT%" add -A
"%GIT%" commit -m "Add full Sunshine Launcher project (v1 and v2)"
if errorlevel 1 (
    echo Новых изменений для коммита нет или коммит не удался.
)
"%GIT%" pull --rebase origin main >nul 2>nul

echo.
echo Отправляю изменения на GitHub (сейчас откроется вход в GitHub — войдите как bitwin339)...
"%GIT%" push -u origin main
if errorlevel 1 (
    echo.
    echo [Ошибка] Не удалось отправить изменения.
    echo Проверьте, что вы вошли в GitHub под аккаунтом bitwin339, и повторите запуск.
    echo Временная копия осталась здесь: %WORK%
    pause
    exit /b 1
)

echo.
echo Готово! Все файлы загружены в https://github.com/bitwin339/Sunshine
echo Временная копия: %WORK% (можно удалить).
pause
