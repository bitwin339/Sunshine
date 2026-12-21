<p align="center">
  <img src="docs/screenshots/icon.png" width="128" alt="Sunshine Launcher 1.1.5">
</p>

<h1 align="center">Sunshine Launcher 1.1.5</h1>

<p align="center">
  Новый интерфейс в стиле <b>Windows 11 Fluent</b> и библиотека-сетка обложек <b>как в Hydra Launcher</b>.<br>
  Внутри — все возможности Sunshine Launcher 2.2.0: избранное, коллекции, время игры, торренты и ссылки Hydra в один клик.
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-1.1.5-60cdff?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-7%20SP1%20x64%2B-0078D6?style=flat-square&logo=windows&logoColor=white">
  <img alt="UI" src="https://img.shields.io/badge/UI-Windows%2011%20Fluent%20%2B%20Hydra-17b8c9?style=flat-square">
  <img alt="Tests" src="https://img.shields.io/badge/tests-30%20passed-3ddc97?style=flat-square">
</p>

---

## Что нового в 1.1.5

- **Дизайн в стиле Windows 11 (Fluent / Mica Dark)**:
  - тёмная палитра `#1c1c1c` / `#202020`, системный акцент Windows 11 `#60CDFF`;
  - скруглённые кнопки с hover-эффектом, скруглённые поля ввода и чекбоксы с галочкой;
  - тонкие скруглённые полосы прогресса и скроллбар;
  - аккуратная навигация с акцентной полоской и скруглённой подсветкой активного раздела.
- **Библиотека как в Hydra Launcher**:
  - вместо списка — **сетка вертикальных обложек** (адаптируется под ширину окна);
  - на обложке: бейдж коллекции, кнопка **★** (избранное) и круглая кнопка **▶** (запуск игры);
  - под обложкой — название, коллекция и наигранное время;
  - **клик по обложке открывает карточку игры** в стиле Hydra: большая обложка, описание, бейджи, время игры, кнопки «Играть», «В избранное», «Папка», «Изменить», «Удалить».
- **Только Sources вместо каталога бесплатных игр**: раздел «Каталог» с бесплатными играми полностью убран. В боковом меню остались **Библиотека**, **Загрузки**, **Sources** и **Настройки**.
- **Big Picture (ТВ-режим)**: кнопка «Big Picture» в шапке или `F11` — полноэкранный режим с крупными плитками, навигация стрелками/WASD, запуск по Enter, выход по Esc/F11; поддержка геймпада Xbox (XInput): стик/D-pad — выбор, A — запуск, B — выход.
- **Все возможности 2.2.0 сохранены**: ссылки Hydra Launcher без JSON-источников, быстрая вставка magnet/`.torrent`, встроенный `libtorrent 2.0.9`, автоимпорт, Sources (JSON-источники Hydra), экспорт/импорт библиотеки, учёт времени игры.
- **Отдельная установка**: своя папка `Sunshine 1.1.5`, свой exe `SunshineLauncher115.exe`, свой установщик и свои данные в `%APPDATA%\SunshineLauncher115`. Не конфликтует с версиями 1.0.0 и 2.2.0.

---

## Скриншоты

> Скриншоты сделаны в собранном `SunshineLauncher115.exe` версии 1.1.5 с демонстрационными данными.

![Библиотека Sunshine Launcher 1.1.5](docs/screenshots/library.png)

### Big Picture — ТВ-режим

Кнопка **«Big Picture»** в шапке или клавиша **F11** открывает полноэкранный режим с крупными плитками, выбранной игрой и большой кнопкой запуска. Навигация — стрелками или WASD, запуск — Enter, выход — Esc или F11. Поддерживается геймпад Xbox (XInput): стик или D-pad — выбор, A — запуск, B — выход.

![Big Picture](docs/screenshots/bigpicture.png)

### Карточка игры (клик по обложке)

![Карточка игры](docs/screenshots/game-details.png)

### Ссылка из Hydra Launcher — просто вставить

Вставляете `hydralauncher://...` в строку «Ссылка» сверху и нажимаете «Открыть» — открывается окно выбора игр, JSON-источники добавлять не нужно.

| Игры по ссылке Hydra | Выбор ссылки |
| :---: | :---: |
| ![Игры по ссылке Hydra](docs/screenshots/hydra-link.png) | ![Выбор ссылки](docs/screenshots/source-links.png) |

### Остальные экраны

| Загрузки | Sources |
| :---: | :---: |
| ![Загрузки](docs/screenshots/downloads.png) | ![Sources](docs/screenshots/sources.png) |

| Настройки и резервные копии | Добавление игры |
| :---: | :---: |
| ![Настройки](docs/screenshots/settings.png) | ![Добавление игры](docs/screenshots/add-game.png) |

---

## Возможности

- **Библиотека**: сетка обложек, карточка игры, добавление/редактирование/удаление, обложки (PNG/GIF без зависимостей; JPG/BMP/WebP — с Pillow), описания, аргументы запуска, рабочая папка, поиск.
- **Избранное и коллекции**: ★ на обложке, бейджи коллекций, фильтры «Избранное» и «Коллекция: …».
- **Учёт времени игры**: «Наиграно: 2 ч 5 мин» в карточке и общий итог в шапке; статус «Запущена» на обложке.
- **Ссылки Hydra Launcher**: `hydralauncher://install-source?urls=...`, а также `hydra://`/`hydralauncher://` с `url`/`urls`/`magnet`, обычные `magnet:` и `.torrent`, JSON-текст из буфера — всё открывается в окне выбора игр и скачивается в один клик, без добавления JSON-источников.
- **Торрент-движок `libtorrent 2.0.9`**: прогресс, скорость, пиры, пауза/продолжить, повтор, удаление с файлами или без. Без `libtorrent` — автоматическая передача во внешний торрент-клиент.
- **Автоимпорт**: после завершения загрузки лаунчер находит `.exe` игры и добавляет её в библиотеку.
- **Sources** — единственный встроенный раздел со ссылками: подключение JSON-фидов Hydra по URL или из файла, обновление, кэш, поиск по одному или всем источникам; поддержка `hydralinks.cloud` через автоматическое зеркало и ручной fallback для Cloudflare. Каталога бесплатных игр нет.
- **Экспорт/импорт библиотеки в JSON**: игры, коллекции, избранное, время и обложки (base64) в одном файле.
- **Горячие клавиши**: `Ctrl+T` — добавить торрент, `Ctrl+N` — добавить игру, `Ctrl+J` — добавить JSON-источник, `F5` — обновить страницу, `F11` — открыть/закрыть Big Picture.

---

### Если сайт защищён Cloudflare (`hydralinks.cloud` и подобные)

Некоторые сайты (например, `https://hydralinks.cloud/sources/fitgirl.json`) закрыты Cloudflare-проверкой и отвечают **HTTP 403** на запросы программ. Для `hydralinks.cloud` лаунчер **автоматически пробует публичное зеркало фида на GitHub** (`voip1337/hydralinks-backup`, основной и через jsDelivr) — ссылка `https://hydralinks.cloud/sources/fitgirl.json` работает сразу, без ручных действий. Зеркало может немного отставать от оригинала.

Если зеркало недоступно или сайт не из `hydralinks.cloud`, лаунчер покажет окно **«Сайт защищён Cloudflare»** и предложит простой способ:

1. Нажмите **«Открыть в браузере»** — браузер сам пройдёт проверку и покажет JSON.
2. На странице нажмите `Ctrl+A`, затем `Ctrl+C` — JSON скопируется в буфер обмена.
3. Вернитесь в лаунчер и нажмите **«Вставить»** в строке «Ссылка» сверху — лаунчер сразу откроет список игр.

Другой способ: сохраните страницу как файл `.json` и вставьте путь к нему в строку «Ссылка» (или добавьте файл на странице «Источники»). Лаунчер не обходит Cloudflare-защиту.

---

## Установка и запуск

| Файл | Описание |
| --- | --- |
| [`dist/SunshineLauncher115-Setup-1.1.5.exe`](dist/SunshineLauncher115-Setup-1.1.5.exe) | Установщик (Inno Setup 6.7.4, Windows 7 SP1 x64+) |
| [`dist/SunshineLauncher115.exe`](dist/SunshineLauncher115.exe) | Портативный exe (Python 3.8.10 x64, PyInstaller 5.13.2, libtorrent 2.0.9, Pillow 10.4.0) |

Установщик ставит приложение для текущего пользователя в `%LOCALAPPDATA%\Programs\Sunshine Launcher 1.1.5` без прав администратора, создаёт ярлыки и при удалении спрашивает, удалять ли данные в `%APPDATA%\SunshineLauncher115`.

Тихая установка:

```bat
SunshineLauncher115-Setup-1.1.5.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

Запуск из исходников:

```bat
python launcher.py
```

или двойной клик по `run.bat`. Нужен Python 3.8+ с Tkinter; обязательных внешних зависимостей нет.

Необязательные компоненты:

```bat
pip install libtorrent   :: встроенный торрент-движок
pip install Pillow       :: обложки JPG/BMP/WebP и скруглённые обложки в сетке (PNG и GIF работают и без Pillow)
```

---

## Windows 7

- Официально последняя версия Python для Windows 7 — **Python 3.8.10** (нужен Windows 7 **SP1**). Код совместим с Python 3.8 и проверяется синтаксическим тестом.
- В exe включены совместимые с Windows 7 DLL Visual C++ 2015–2019 x64 **14.29.30157.0** из [`vendor/vc140_win7_x64/`](vendor/vc140_win7_x64/): `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.
- Если `libtorrent` не загрузится, лаунчер перейдёт в режим внешнего торрент-клиента и покажет причину в боковой панели, в «Настройках» и в `launcher.log`.
- Установщик собран Inno Setup 6.7.4 с `MinVersion=6.1sp1`.

---

## Сборка

```bat
build_win7.bat        :: собрать dist\SunshineLauncher115.exe (нужен Python 3.8.10)
build_installer.bat   :: собрать dist\SunshineLauncher115-Setup-1.1.5.exe (нужен Inno Setup 6.x)
```

Скрипт `build_win7.bat` создаёт `.venv_win7`, ставит `pyinstaller==5.13.2`, `Pillow==10.4.0`, `libtorrent`, использует DLL из `vendor\vc140_win7_x64` и иконку `assets\app.ico`. `build_installer.bat` компилирует `installer\SunshineLauncher.iss` (Inno Setup 6.7.4).

---

## Где хранятся данные

`%APPDATA%\SunshineLauncher115\`:

- `settings.json` — настройки;
- `library.json` — библиотека (`collection`, `favorite`, `playtime_seconds`);
- `downloads.json` — загрузки;
- `sources.json` и `sources_cache\` — JSON-источники (если добавляли вручную);
- `covers\` — обложки;
- `torrents\` — кэш `.torrent`;
- `launcher.log` — журнал ошибок.

Переменная окружения `SUNSHINE_DATA_DIR` переопределяет папку данных. Данные версий 1.0.0 (`SunshineLauncher`) и 2.2.0 (`SunshineLauncher2`) не затрагиваются.

---

## Структура проекта

```text
Sunshine 1.1.5/
├── launcher.py                    — точка входа
├── run.bat                        — запуск без консоли
├── build_win7.bat                 — сборка SunshineLauncher115.exe на Python 3.8
├── build_installer.bat            — сборка установщика (Inno Setup)
├── installer/SunshineLauncher.iss — скрипт установщика Inno Setup 6
├── assets/app.ico                 — иконка в стиле Windows 11
├── docs/screenshots/              — скриншоты для README
├── examples/source-example.json   — пример JSON-источника (демо)
├── vendor/vc140_win7_x64/         — MSVC-рантайм 14.29 для Windows 7
├── sunshine/
│   ├── __init__.py                — название и версия 1.1.5
│   ├── storage.py                 — JSON-хранилище, избранное, коллекции, playtime
│   ├── torrents.py                — ссылки, libtorrent-движок, внешний клиент, поиск .exe
│   ├── sources.py                 — Sources: JSON-источники Hydra и разбор hydralauncher://
│   ├── theme.py                   — палитра Windows 11 Fluent
│   ├── widgets.py                 — скруглённые кнопки, поля, чекбоксы, прогресс-бар
│   ├── bigpicture.py              — режим Big Picture (ТВ-режим, клавиатура и XInput)
│   └── gui.py                     — окно, сетка библиотеки, карточка игры и диалоги
├── tests/test_core.py             — 30 тестов логики и синтаксиса Python 3.8
└── tests/test_bigpicture.py       — 11 тестов навигации, сетки и геймпада Big Picture
```

---

## Тесты

```bat
python -m unittest discover -s tests -v
```

41 тест проходят на Python 3.8 и Python 3.14 (30 основных + 11 тестов Big Picture: навигация по плиткам, раскладка под разрешение экрана, прокрутка, геймпад XInput).

---

## Известные ограничения

- Скруглённые обложки в сетке требуют Pillow; без Pillow обложки показываются прямоугольными (PNG/GIF), а при отсутствии файла рисуется заглушка.
- Время игры считается для запущенных `.exe`/`.com`; для `.bat`, `.cmd` и `.lnk` не замеряется.
- Если закрыть лаунчер во время игры, уже прошедшее время сохранится, а дальнейшее время сессии — нет.
- Ссылки на файлообменники (gofile, pixeldrain, MediaFire, FileKeeper и т.п.) не скачиваются напрямую — для них предлагается открыть страницу в браузере. Magnet/`.torrent` и ссылки Hydra Launcher скачиваются встроенным движком.
- Exe и установщик не подписаны — SmartScreen может показать предупреждение «Неизвестный издатель».

---

## Дисклеймер

Лаунчер не содержит пиратского контента, не ищет раздачи и не подключается к warez-сайтам. Он работает с теми ссылками и фидами, которые вы добавляете сами. Скачивайте только тот контент, на который у вас есть право.
