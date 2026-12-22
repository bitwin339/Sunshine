<p align="center">
  <img src="icon.png" width="128" alt="Sunshine Launcher 2">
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
  <img alt="Tests" src="https://img.shields.io/badge/tests-65%20passed-3ddc97?style=flat-square">
</p>

<p align="center">
  <a href="Sunshine%202/dist/SunshineLauncher2-Setup-2.2.0.exe"><b>Скачать установщик</b></a>
  &nbsp;·&nbsp;
  <a href="Sunshine%202/dist/SunshineLauncher2.exe"><b>Портативный exe</b></a>
  &nbsp;·&nbsp;
  <a href="Sunshine%202/README.md"><b>Полная документация v2</b></a>
  &nbsp;·&nbsp;
  <a href="README_v1.md"><b>Первая версия</b></a>
</p>

---

## Скриншоты

> Скриншоты сделаны в собранном `SunshineLauncher2.exe` версии 2.2.0 с демонстрационными данными.

![Библиотека Sunshine Launcher 2](library.png)

### Big Picture — ТВ-режим в стиле Hydra

Кнопка **«Big Picture»** в шапке или клавиша **F11** открывает полноэкранный ТВ-режим: узкий рельс разделов, большой hero-баннер выбранной игры с размытой обложкой, описанием и кнопками **«▶ Играть»**, **«Подробнее»**, **«☆ В избранное»**, а ниже — горизонтальные карусели **«Популярное в библиотеке»** и **«Из подключённых Sources»**. Выбор постера сразу меняет hero-баннер; у игр из Sources показывается число источников и открывается список ссылок для скачивания. **Tab** переключает «Главную» и «Библиотеку» (сетка крупных обложек). Навигация — стрелками или WASD, запуск — Enter/Пробел, `I` — подробнее, `F` — в избранное, выход — Esc/F11. Поддерживается геймпад Xbox (XInput): стик/D-pad, A, X, Y, Start, B.

![Big Picture Sunshine Launcher 2](bigpicture.png)

![Big Picture — ряд Sources](bigpicture-sources.png)

### Каталог источников и автоподключение по ссылке

В разделе **Sources** кнопка **«Каталог источников»** открывает встроенный список публичных JSON-источников Hydra Launcher — **RuTracker, FitGirl, DODI Repacks, Xatab (ByXatab), Online-Fix, SteamRip, GOG, KaOsKrew, Repack-Games, Atop Games, Empress, TinyRepacks** — с кнопкой **«Установить»** в один клик, без ручного ввода JSON. Старая ссылка RuTracker `KekitU/rutracker-hydra-links` (репозиторий удалён) автоматически заменяется живым зеркалом. Вставленная в строку «Ссылка» ссылка `hydralauncher://install-source?urls=...`, URL на `.json` или локальный файл/JSON-текст теперь **сами подключаются к Sources** (без дубликатов) и сразу открывают игры. Записи-агрегаторы со ссылками на другие JSON-фиды (например, `2.json` со списком RuTracker, FitGirl, DODI) помечаются как **«JSON-источник»** и подключаются кнопкой **«Подключить»**; битые ссылки показывают понятную ошибку с адресом. Если Sources пуст, Big Picture показывает карточку «Каталог источников».

![Каталог источников](catalog.png)

### Каталог игр из Sources

В боковом меню появился раздел **«Каталог»** — все игры из подключённых источников в одном месте: обложки (из полей `cover`/`image`/`poster`/`banner` JSON-источника, из библиотеки при совпадении названия, а если обложки нет — автоматический поиск в Steam по названию с кэшем `catalog_covers/`), иконки источников (`icon`/`logo` или цветные монограммы), число источников и размер. Есть поиск, фильтр по источнику и «Показать ещё». Записи-агрегаторы JSON-ссылок в каталог не попадают.

Клик по игре открывает **карточку игры**: сначала только **«＋ Добавить в библиотеку»** (игра появляется в библиотеке с пометкой «Ожидает загрузки»), и **только после этого** становится доступна кнопка **«⬇ Скачать»** со списком ссылок. После завершения загрузки автоимпорт привязывает найденный `.exe` к уже добавленной игре без дубля — кнопка меняется на **«▶ Играть»**, и игру можно запускать из библиотеки и Big Picture.

![Карточка игры из каталога](catalog-card.png)

![Каталог игр из Sources](catalog-games.png)

### Ссылка из Hydra Launcher — просто вставить

Вставляете `hydralauncher://...` в строку **«Ссылка»** сверху и нажимаете **«Открыть»** — лаунчер сам подключает источник к Sources и открывает окно выбора игр. Отдельный JSON создавать не нужно.

![Игры по ссылке Hydra](hydra-link.png)

Выбираете игру → список ссылок → **«Скачать»** сразу запускает загрузку, **«Настроить…»** — выбрать папку и название.

![Выбор ссылки](source-links.png)

### Остальные экраны

| Загрузки | Sources |
| :---: | :---: |
| ![Загрузки](downloads.png) | ![Sources](sources.png) |

| Настройки и резервные копии | Добавление игры |
| :---: | :---: |
| ![Настройки](settings.png) | ![Добавление игры](add-game.png) |

### Версия 1.1.5 — Windows 11 Fluent + Hydra-сетка

Отдельная версия с новым дизайном: тёмная палитра Windows 11 Mica, акцент `#60CDFF`, скруглённые кнопки и поля, а библиотека — сетка вертикальных обложек как в Hydra Launcher (бейджи коллекций, ★ избранное, ▶ запуск на обложке и карточка игры по клику). Каталог бесплатных игр убран — в лаунчере остались **Библиотека**, **Загрузки**, **Sources** и **Настройки**. Есть **Big Picture** в стиле Hydra: кнопка в шапке или `F11` — полноэкранный ТВ-режим с hero-баннером, каруселями «Популярное в библиотеке» и «Из подключённых Sources», карточкой игры, списком ссылок и управлением стрелками/WASD/Enter и геймпадом Xbox (XInput). В **Sources** есть встроенный каталог источников (FitGirl, DODI, Xatab, Online-Fix и др.) с установкой в один клик, а вставленная ссылка сама подключает источник. Раздел **«Каталог»** показывает игры из всех подключённых Sources с обложками и иконками источников. Подробности — в [`Sunshine 1.1.5/README.md`](Sunshine%201.1.5/README.md).

![Библиотека 1.1.5 — сетка как в Hydra](Sunshine%201.1.5/docs/screenshots/library.png)

![Big Picture 1.1.5](Sunshine%201.1.5/docs/screenshots/bigpicture.png)

| Карточка игры | Ссылка Hydra Launcher |
| :---: | :---: |
| ![Карточка игры](Sunshine%201.1.5/docs/screenshots/game-details.png) | ![Игры по ссылке Hydra](Sunshine%201.1.5/docs/screenshots/hydra-link.png) |

| Загрузки 1.1.5 | Sources 1.1.5 |
| :---: | :---: |
| ![Загрузки 1.1.5](Sunshine%201.1.5/docs/screenshots/downloads.png) | ![Sources 1.1.5](Sunshine%201.1.5/docs/screenshots/sources.png) |

### Скриншоты первой версии (v1.0.0)

Первая версия в фиолетовой теме: библиотека, загрузки, Sources (JSON-источники) и настройки. Каталог бесплатных игр убран. Отдельный exe — `dist/SunshineLauncher.exe`, установщик — `dist/inst/SunshineLauncher-Setup-1.0.0.exe`, подробности — в [`README_v1.md`](README_v1.md).

![Библиотека Sunshine Launcher v1](v1-library.png)

| Загрузки v1 | Sources v1 |
| :---: | :---: |
| ![Загрузки v1](v1-downloads.png) | ![Sources v1](v1-sources.png) |

| Выбор ссылки v1 | Настройки v1 |
| :---: | :---: |
| ![Выбор ссылки v1](v1-source-links.png) | ![Настройки v1](v1-settings.png) |

![Добавление игры v1](v1-add-game.png)

---

## Что это

В репозитории три версии лаунчера:

- **`Sunshine 1.1.5/`** — версия с новым дизайном **Windows 11 Fluent** и библиотекой-сеткой **как в Hydra Launcher** (v1.1.5): отдельный exe `SunshineLauncher115.exe`, установщик, данные в `%APPDATA%\SunshineLauncher115`. Полное описание — в [`Sunshine 1.1.5/README.md`](Sunshine%201.1.5/README.md).
- **`Sunshine 2/`** — вторая версия (v2.2.0): классический список игр, бирюзовая тема, отдельный exe, установщик, данные в `%APPDATA%\SunshineLauncher2`. Полное описание — в [`Sunshine 2/README.md`](Sunshine%202/README.md).
- **корень репозитория** — первая версия (v1.0.0, фиолетовая тема), её описание сохранено в [`README_v1.md`](README_v1.md). Все версии можно использовать и устанавливать одновременно.

### Возможности второй версии

- **Библиотека игр**: добавление/редактирование/удаление, обложки, описания, аргументы запуска, поиск и фильтры.
- **Избранное и коллекции**: ☆/★ на карточке, цветные бейджи коллекций, фильтры «Избранное» и «Коллекция: …».
- **Учёт времени игры**: «Наиграно: 2 ч 5 мин» в карточке и общий итог в шапке.
- **Ссылки Hydra Launcher**: `hydralauncher://install-source?urls=...` и другие `hydra://` / `hydralauncher://` ссылки открывают окно «Игры по ссылке Hydra» с поиском; выбранная игра скачивается сразу, без добавления JSON-источников.
- **Быстрая вставка**: `magnet:` и `.torrent` сразу запускают загрузку; обычные http(s)-ссылки — «Открыть в браузере» или «Как торрент».
- **Торрент-движок**: `libtorrent 2.0.9` (прогресс, скорость, пиры, пауза/продолжить, повтор, удаление с файлами или без). Без `libtorrent` — автоматический переход на внешний торрент-клиент.
- **Автоимпорт**: после загрузки лаунчер находит `.exe` игры и добавляет её в библиотеку.
- **Big Picture (ТВ-режим в стиле Hydra)**: кнопка «Big Picture» в шапке или `F11` — hero-баннер выбранной игры, карусели «Популярное в библиотеке» и «Из подключённых Sources», карточка игры и список ссылок в оверлеях; `Tab` переключает на сетку «Библиотеки»; навигация стрелками/WASD, запуск по Enter, поддержка геймпада Xbox (XInput).
- **Каталог игр из Sources**: отдельная страница в меню — игры из всех подключённых источников с обложками (`cover`/`image`/`poster`/`banner`, библиотека или автопоиск в Steam по названию с кэшем), иконками источников (`icon`/`logo` и монограммы), поиском, фильтром и пагинацией. Карточка игры: **«Добавить в библиотеку» → «Скачать» → «Играть»**; до добавления в библиотеку скачивание недоступно, после загрузки `.exe` привязывается к добавленной игре без дубля.
- **Sources** — единственный встроенный раздел со ссылками: встроенный каталог публичных источников Hydra (FitGirl, DODI, Xatab, Online-Fix, SteamRip, GOG и др.) с установкой в один клик, автоподключение источника при вставке `hydralauncher://install-source?urls=...` или `.json`, поиск по всем источникам, кэш; поддержка `hydralinks.cloud` через автоматическое зеркало. Каталог бесплатных игр полностью убран.
- **Экспорт/импорт библиотеки в JSON** (игры, коллекции, избранное, время, обложки).
- **Windows 7 SP1 x64**: Python 3.8.10, совместимые DLL Visual C++ 14.29 в `Sunshine 2/vendor/vc140_win7_x64/`.

---

## Быстрый старт

| Версия | Установщик | Портативный exe |
| --- | --- | --- |
| **v1.1.5 (Windows 11 Fluent + Hydra-сетка)** | [`Sunshine 1.1.5/dist/SunshineLauncher115-Setup-1.1.5.exe`](Sunshine%201.1.5/dist/SunshineLauncher115-Setup-1.1.5.exe) | [`Sunshine 1.1.5/dist/SunshineLauncher115.exe`](Sunshine%201.1.5/dist/SunshineLauncher115.exe) |
| v2.2.0 (бирюзовая, список игр) | [`Sunshine 2/dist/SunshineLauncher2-Setup-2.2.0.exe`](Sunshine%202/dist/SunshineLauncher2-Setup-2.2.0.exe) | [`Sunshine 2/dist/SunshineLauncher2.exe`](Sunshine%202/dist/SunshineLauncher2.exe) |
| v1.0.0 (фиолетовая, первая) | [`dist/inst/SunshineLauncher-Setup-1.0.0.exe`](dist/inst/SunshineLauncher-Setup-1.0.0.exe) | [`dist/SunshineLauncher.exe`](dist/SunshineLauncher.exe) |

Все версии собраны на Python 3.8.10 x64 с `libtorrent 2.0.9` и `Pillow 10.4.0`, совместимы с Windows 7 SP1 x64 и новее. Ставятся и работают независимо друг от друга.

Тихая установка:

```bat
SunshineLauncher2-Setup-2.2.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

Запуск из исходников:

```bat
cd "Sunshine 1.1.5"   :: или "Sunshine 2"
python launcher.py
```

Сборка:

```bat
cd "Sunshine 1.1.5"   :: или "Sunshine 2"
build_win7.bat        :: собрать exe (нужен Python 3.8.10)
build_installer.bat   :: собрать установщик (нужен Inno Setup 6.x)
```

---

## Тесты

```bat
cd "Sunshine 2"
python -m unittest discover -s tests -v
```

65 тестов проходят на Python 3.8 и Python 3.14 (v1.1.5 и v2.2.0; v1.0.0 — 24 теста).

---

## Дисклеймер

Лаунчер не содержит пиратского контента, не ищет раздачи и не подключается к warez-сайтам. Он работает с теми ссылками и фидами, которые вы добавляете сами. Скачивайте только тот контент, на который у вас есть право.
