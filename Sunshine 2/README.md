<p align="center">
  <img src="docs/screenshots/icon.png" width="128" alt="Sunshine Launcher 2">
</p>

<h1 align="center">Sunshine Launcher 2</h1>

<p align="center">
  Лёгкий игровой лаунчер для Windows 7 SP1 x64 и новее: библиотека, избранное, коллекции,<br>
  учёт времени игры, встроенный торрент-движок и ссылки Hydra Launcher в один клик.
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-2.2.0-17b8c9?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-7%20SP1%20x64%2B-0078D6?style=flat-square&logo=windows&logoColor=white">
  <img alt="libtorrent" src="https://img.shields.io/badge/libtorrent-2.0.9-3ddc97?style=flat-square">
  <img alt="Tests" src="https://img.shields.io/badge/tests-27%20passed-3ddc97?style=flat-square">
</p>

<p align="center">
  <a href="dist/SunshineLauncher2-Setup-2.2.0.exe"><b>Скачать установщик</b></a>
  &nbsp;·&nbsp;
  <a href="dist/SunshineLauncher2.exe"><b>Портативный exe</b></a>
  &nbsp;·&nbsp;
  <a href="#как-вставить-ссылку-из-hydra-launcher"><b>Ссылка из Hydra</b></a>
  &nbsp;·&nbsp;
  <a href="#сборка-из-исходников"><b>Сборка</b></a>
</p>

---

## Скриншоты

> Все скриншоты сделаны в собранном `SunshineLauncher2.exe` версии 2.2.0. На экранах — демонстрационные данные.

![Библиотека Sunshine Launcher 2](docs/screenshots/library.png)

### Big Picture — ТВ-режим

Кнопка **«Big Picture»** в шапке или клавиша **F11** открывает полноэкранный режим с крупными плитками, выбранной игрой и большой кнопкой запуска. Навигация — стрелками или WASD, запуск — Enter, выход — Esc или F11. Поддерживается геймпад Xbox (XInput): стик или D-pad — выбор, A — запуск, B — выход.

![Big Picture](docs/screenshots/bigpicture.png)

### Ссылка из Hydra Launcher — просто вставить

Вставляете `hydralauncher://...` в строку **«Ссылка»** сверху и нажимаете **«Открыть»** — лаунчер сам открывает окно выбора игр. JSON-источники добавлять не нужно.

![Игры по ссылке Hydra](docs/screenshots/hydra-link.png)

Выбираете игру → открывается список ссылок → **«Скачать»** сразу запускает загрузку в папку по умолчанию, **«Настроить…»** — выбрать папку и название.

![Выбор ссылки на игру](docs/screenshots/source-links.png)

### Остальные экраны

| Загрузки | Sources |
| :---: | :---: |
| ![Загрузки](docs/screenshots/downloads.png) | ![Sources](docs/screenshots/sources.png) |

| Настройки и резервные копии | Добавление игры |
| :---: | :---: |
| ![Настройки](docs/screenshots/settings.png) | ![Добавление игры](docs/screenshots/add-game.png) |

---

## Возможности

- **Библиотека игр**: добавление, редактирование и удаление игр, обложки (PNG/GIF без зависимостей; JPG/BMP/WebP — с Pillow), описание, аргументы запуска, рабочая папка, поиск.
- **Избранное**: кнопка ☆/★ на карточке игры, фильтр «Избранное», счётчик в шапке.
- **Коллекции**: выбранная или новая коллекция у игры, цветной бейдж на карточке, фильтр «Коллекция: …».
- **Учёт времени игры**: замеряется время работы запущенного `.exe`/`.com`; показывается «Наиграно: 2 ч 5 мин», общий итог в шапке и статус «Игра запущена сейчас».
- **Ссылки Hydra Launcher**: `hydralauncher://install-source?urls=...` и другие `hydra://` / `hydralauncher://` ссылки с `url`/`urls`/`magnet`; мгновенный выбор игры и скачивание без JSON-источников.
- **Быстрая вставка ссылок**: `magnet:?xt=...` и `.torrent` сразу запускают загрузку; ссылки Hydra и JSON-фиды открывают окно выбора игр; обычные http(s)-ссылки можно открыть в браузере или попробовать как торрент.
- **Встроенный торрент-движок**: `libtorrent 2.0.9` — прогресс, скорость, пиры, пауза/продолжить, повтор, удаление с файлами или без. Без `libtorrent` лаунчер автоматически передаёт ссылку внешнему торрент-клиенту.
- **Автоимпорт**: после завершения загрузки лаунчер находит подходящий `.exe` игры (игнорируя установщики, `unins*`, `redist`, `DirectX` и т.п.) и добавляет игру в библиотеку.
- **Sources** — единственный встроенный раздел со ссылками: подключение JSON-фидов Hydra (как Download Sources) по URL или из файла, обновление, кэш, поиск по одному или всем источникам, постраничный вывод; поддержка `hydralinks.cloud` через автоматическое зеркало и ручной fallback для Cloudflare. Каталога бесплатных игр нет.
- **Big Picture (ТВ-режим)**: кнопка «Big Picture» в шапке или `F11` — полноэкранный режим с крупными плитками, навигация стрелками/WASD, запуск по Enter, выход по Esc/F11; поддержка геймпада Xbox (XInput): стик/D-pad — выбор, A — запуск, B — выход.
- **Экспорт и импорт библиотеки в JSON**: игры, коллекции, избранное, время и обложки (base64) в одном файле; импорт понимает и простой список `title + exe`.
- **Тёмная тема**, прокрутка колесом мыши, оконный интерфейс на Tkinter.

---

## Как вставить ссылку из Hydra Launcher

1. Скопируйте ссылку из Hydra Launcher. Поддерживаются:
   - `hydralauncher://install-source?urls=<ссылка>` — основной формат ссылки на источник Hydra (закодированный или обычный URL, с `.json` или без);
   - `hydra://...`, `hydralauncher://...`, `sunshine://...` с параметрами `urls`, `url`, `magnet`, `source`;
   - обычные `magnet:?xt=...` и ссылки на `.torrent`;
   - JSON-текст фида из буфера обмена.
2. Вставьте в строку **«Ссылка»** вверху окна и нажмите **«Открыть»** (или Enter).
3. Лаунчер загрузит данные по ссылке и откроет окно **«Игры по ссылке Hydra»** с поиском:
   - выберите игру → откроется список её ссылок;
   - **«Скачать»** — сразу в загрузки с папкой по умолчанию и автоимпортом;
   - **«Настроить…»** — выбрать папку и название вручную.
4. Если по ссылке всего одна игра, окно выбора игр пропускается.

При этом ссылка **не добавляется** в «Sources» и нигде не сохраняется — это разовый импорт. Для `hydralauncher://run?...`, `profile?...`, `install-theme?...` показывается подсказка, что в ссылке нет ссылки на скачивание.

---

## JSON-источники (необязательно)

Страница **«Источники»** в боковом меню (`Ctrl+J`) позволяет вручную подключить JSON-фид в формате Hydra Download Sources:

```json
{
  "name": "Мой источник",
  "downloads": [
    {
      "title": "Название игры",
      "uris": ["magnet:?xt=urn:btih:..."],
      "uploadDate": "2026-01-01T00:00:00.000Z",
      "fileSize": "1.50 GB"
    }
  ]
}
```

Поддерживаются также массив записей в корне и синонимы полей (`items`/`games`, `urls`/`links`, `url`/`magnet`/`uri`, `upload_date`, `file_size` и т.п.). Пример: [`examples/source-example.json`](examples/source-example.json) (демо-запись с нулевым infohash, не для реального скачивания).

- Кнопка **«Искать по всем источникам»** ищет сразу по всем подключённым фидам, записи кэшируются.
- Ссылки `magnet` и `.torrent` скачиваются сразу, остальные http(s)-ссылки открываются в браузере, любую ссылку можно скопировать.
- Встроенных источников нет — вы добавляете только свои фиды.

---

## Установка и запуск

### Готовые файлы

| Файл | Описание |
| --- | --- |
| [`dist/SunshineLauncher2-Setup-2.2.0.exe`](dist/SunshineLauncher2-Setup-2.2.0.exe) | Установщик для Windows 7 SP1 x64 и новее (Inno Setup 6.7.4) |
| [`dist/SunshineLauncher2.exe`](dist/SunshineLauncher2.exe) | Портативный exe (Python 3.8.10 x64, PyInstaller 5.13.2, внутри libtorrent 2.0.9 и Pillow 10.4.0) |

Установщик:

- ставит приложение **для текущего пользователя** в `%LOCALAPPDATA%\Programs\Sunshine Launcher 2` — без прав администратора и UAC;
- создаёт ярлыки в меню «Пуск» и на рабочем столе;
- кладёт `README.md` и `examples/source-example.json`;
- при удалении спрашивает, удалять ли данные в `%APPDATA%\SunshineLauncher2` (в тихом режиме данные сохраняются).

Тихая установка:

```bat
SunshineLauncher2-Setup-2.2.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

Можно указать папку `/DIR="D:\Sunshine 2"` или отключить ярлыки `/NOICONS`, `/TASKS=""`.

> Exe и установщик не подписаны сертификатом, поэтому SmartScreen может показать предупреждение «Неизвестный издатель» — это нормально для самосборного приложения.

### Запуск из исходников

```bat
python launcher.py
```

или двойной клик по `run.bat`. Нужен Python 3.8+ с Tkinter; обязательных внешних зависимостей нет.

Необязательные компоненты:

```bat
pip install libtorrent   :: встроенный торрент-движок
pip install Pillow       :: обложки JPG/BMP/WebP (PNG и GIF работают и без него)
```

---

## Горячие клавиши

| Клавиши | Действие |
| --- | --- |
| `Ctrl+T` | Добавить торрент |
| `Ctrl+N` | Добавить игру |
| `Ctrl+J` | Добавить JSON-источник |
| `F5` | Обновить текущую страницу |
| `F11` | Открыть / закрыть Big Picture |
| `Enter` в строке «Ссылка» | Открыть вставленную ссылку |

В режиме **Big Picture**: `←` `↑` `↓` `→` или `WASD` — выбор игры, `Enter` / `Пробел` — запуск, `Esc` / `F11` — выход. Для геймпада Xbox (XInput): стик или D-pad — выбор, `A` / `Start` — запуск, `B` — выход.

---

## Windows 7

- Официально последняя версия Python для Windows 7 — **Python 3.8.10** (нужен Windows 7 **SP1**). Код проекта совместим с Python 3.8 и проверяется синтаксическим тестом.
- В exe включены совместимые с Windows 7 DLL Visual C++ 2015–2019 x64 **14.29.30157.0** из [`vendor/vc140_win7_x64/`](vendor/vc140_win7_x64/): `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.
  - `MSVCP140.dll` из Windows 10/11 импортирует `CopyFile2` и `CreateFile2` из `KERNEL32.dll`, которых нет в Windows 7, из-за чего `libtorrent` падал с `DLL load failed`. Версия 14.29 совместима с Windows 7 и содержит все символы, нужные `libtorrent`.
- Если `libtorrent` всё же не загрузится, лаунчер перейдёт в режим внешнего торрент-клиента, а причину покажет в боковой панели, в «Настройках» и в `launcher.log`.
- Установщик собран Inno Setup 6.7.4 с `MinVersion=6.1sp1`.

---

## Сборка из исходников

### Exe

Нужен установленный Python 3.8.10. Запустите:

```bat
build_win7.bat
```

Скрипт создаст окружение `.venv_win7`, установит `pyinstaller==5.13.2`, `Pillow==10.4.0` и `libtorrent`, подставит DLL из `vendor\vc140_win7_x64` и соберёт `dist\SunshineLauncher2.exe` (`--onefile --windowed`, иконка `assets\app.ico`).

### Установщик

1. Установите [Inno Setup 6.7.4](https://jrsoftware.org/isdl.php) (подойдёт любой Inno Setup 6.x).
2. Убедитесь, что собран `dist\SunshineLauncher2.exe`.
3. Запустите:

```bat
build_installer.bat
```

Скрипт компилирует `installer\SunshineLauncher.iss` в `dist\SunshineLauncher2-Setup-2.2.0.exe`. Вручную:

```bat
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\SunshineLauncher.iss
```

---

## Где хранятся данные

`%APPDATA%\SunshineLauncher2\`:

- `settings.json` — настройки;
- `library.json` — библиотека (включая `collection`, `favorite`, `playtime_seconds`);
- `downloads.json` — список загрузок;
- `sources.json` и `sources_cache\` — JSON-источники и их кэш (только если вы добавляли их вручную);
- `covers\` — обложки;
- `torrents\` — кэш `.torrent`;
- `launcher.log` — журнал ошибок.

Переменная окружения `SUNSHINE_DATA_DIR` переопределяет папку данных. Данные первой версии (`%APPDATA%\SunshineLauncher`) не изменяются.

---

## Структура проекта

```text
Sunshine 2/
├── launcher.py                    — точка входа
├── run.bat                        — запуск без консоли
├── build_win7.bat                 — сборка SunshineLauncher2.exe на Python 3.8
├── build_installer.bat            — сборка установщика (Inno Setup)
├── installer/SunshineLauncher.iss — скрипт установщика Inno Setup 6
├── requirements.txt               — примечание об отсутствии обязательных зависимостей
├── assets/app.ico                 — иконка v2
├── docs/screenshots/              — скриншоты для README
├── examples/source-example.json   — пример JSON-источника (демо)
├── vendor/vc140_win7_x64/         — MSVC-рантайм 14.29 для Windows 7
├── sunshine/
│   ├── __init__.py                — название и версия 2.2.0
│   ├── storage.py                 — JSON-хранилище, избранное, коллекции, playtime, экспорт/импорт
│   ├── torrents.py                — ссылки, libtorrent-движок, внешний клиент, поиск .exe
│   ├── sources.py                 — Sources: JSON-источники Hydra и разбор ссылок hydralauncher://
│   ├── theme.py                   — палитра v2 и стили
│   ├── widgets.py                 — кнопки, поля, скролл, прогресс-бар
│   ├── bigpicture.py              — режим Big Picture (ТВ-режим, клавиатура и XInput)
│   └── gui.py                     — окно, страницы и диалоги
├── tests/test_core.py             — 30 тестов логики и синтаксиса Python 3.8
└── tests/test_bigpicture.py       — 11 тестов навигации, сетки и геймпада Big Picture
```

---

## Тесты

```bat
python -m unittest discover -s tests -v
```

41 тест: 30 основных (хранилище, избранное, коллекции, время игры, экспорт/импорт библиотеки, JSON-источники Hydra, зеркало и Cloudflare-детект, разбор обычных и `hydralauncher://` ссылок, поиск `.exe`, скачивание `.torrent`, синтаксис Python 3.8) и 11 тестов Big Picture (навигация по плиткам, раскладка под разрешение экрана, прокрутка, геймпад XInput). Тесты проходят на Python 3.8 и Python 3.14.

---

## Известные ограничения

- Время игры считается для запущенных `.exe`/`.com`. Для `.bat`, `.cmd` и `.lnk`, открываемых через системный `startfile`, время не замеряется.
- Если закрыть лаунчер во время игры, уже прошедшее время сохранится, но дальнейшее время этой сессии учтено не будет. Сама игра при закрытии лаунчера не закрывается.
- Встроенные загрузки требуют `libtorrent`; без него используется внешний торрент-клиент. Сидирование после завершения не поддерживается.
- При закрытии лаунчера активные встроенные загрузки останавливаются и продолжаются при следующем запуске.
- Обложки без Pillow: только PNG/GIF; остальные форматы заменяются заглушкой с буквами названия.
- Ссылки на файлообменники (gofile, pixeldrain, MediaFire, FileKeeper и т.п.) не скачиваются напрямую: для обычных http(s)-ссылок лаунчер предлагает открыть их в браузере. Torrent/magnet-ссылки и ссылки Hydra Launcher скачиваются встроенным движком.

---

## Дисклеймер

Лаунчер не содержит пиратского контента, не ищет раздачи и не подключается к warez-сайтам. Он работает с теми ссылками и фидами, которые вы добавляете сами. Скачивайте только тот контент, на который у вас есть право.
