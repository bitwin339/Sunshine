<p align="center">
  <img src="Sunshine 2/docs/screenshots/icon.png" width="128" alt="Sunshine Launcher 2">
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
  <a href="Sunshine 2/dist/SunshineLauncher2-Setup-2.2.0.exe"><b>Скачать установщик</b></a>
  &nbsp;·&nbsp;
  <a href="Sunshine 2/dist/SunshineLauncher2.exe"><b>Портативный exe</b></a>
  &nbsp;·&nbsp;
  <a href="Sunshine 2/README.md"><b>Полная документация v2</b></a>
  &nbsp;·&nbsp;
  <a href="README_v1.md"><b>Первая версия</b></a>
</p>

---

## Скриншоты

> Скриншоты сделаны в собранном `SunshineLauncher2.exe` версии 2.2.0 с демонстрационными данными.

![Библиотека Sunshine Launcher 2](Sunshine 2/docs/screenshots/library.png)

### Ссылка из Hydra Launcher — просто вставить

Вставляете `hydralauncher://...` в строку **«Ссылка»** сверху и нажимаете **«Открыть»** — лаунчер открывает окно выбора игр. JSON-источники добавлять не нужно.

![Игры по ссылке Hydra](Sunshine 2/docs/screenshots/hydra-link.png)

Выбираете игру → список ссылок → **«Скачать»** сразу запускает загрузку, **«Настроить…»** — выбрать папку и название.

![Выбор ссылки](Sunshine 2/docs/screenshots/source-links.png)

### Остальные экраны

| Загрузки | Источники JSON (необязательно) |
| :---: | :---: |
| ![Загрузки](Sunshine 2/docs/screenshots/downloads.png) | ![Источники JSON](Sunshine 2/docs/screenshots/sources.png) |

| Каталог бесплатных игр | Настройки и резервные копии |
| :---: | :---: |
| ![Каталог](Sunshine 2/docs/screenshots/catalog.png) | ![Настройки](Sunshine 2/docs/screenshots/settings.png) |

![Добавление игры](Sunshine 2/docs/screenshots/add-game.png)

---

## Что это

В репозитории две версии лаунчера:

- **`Sunshine 2/`** — актуальная вторая версия (v2.2.0): отдельный exe, установщик, свои данные в `%APPDATA%\SunshineLauncher2`. Полное описание — в [`Sunshine 2/README.md`](Sunshine 2/README.md).
- **корень репозитория** — первая версия (v1.0.0), её описание сохранено в [`README_v1.md`](README_v1.md). Версии можно использовать и устанавливать одновременно.

### Возможности второй версии

- **Библиотека игр**: добавление/редактирование/удаление, обложки, описания, аргументы запуска, поиск и фильтры.
- **Избранное и коллекции**: ☆/★ на карточке, цветные бейджи коллекций, фильтры «Избранное» и «Коллекция: …».
- **Учёт времени игры**: «Наиграно: 2 ч 5 мин» в карточке и общий итог в шапке.
- **Ссылки Hydra Launcher**: `hydralauncher://install-source?urls=...` и другие `hydra://` / `hydralauncher://` ссылки открывают окно «Игры по ссылке Hydra» с поиском; выбранная игра скачивается сразу, без добавления JSON-источников.
- **Быстрая вставка**: `magnet:` и `.torrent` сразу запускают загрузку; обычные http(s)-ссылки — «Открыть в браузере» или «Как торрент».
- **Торрент-движок**: `libtorrent 2.0.9` (прогресс, скорость, пиры, пауза/продолжить, повтор, удаление с файлами или без). Без `libtorrent` — автоматический переход на внешний торрент-клиент.
- **Автоимпорт**: после загрузки лаунчер находит `.exe` игры и добавляет её в библиотеку.
- **JSON-источники Hydra** — необязательная страница для ручного подключения фидов, поиск по всем источникам, кэш.
- **Каталог бесплатных игр** со ссылками на официальные сайты.
- **Экспорт/импорт библиотеки в JSON** (игры, коллекции, избранное, время, обложки).
- **Windows 7 SP1 x64**: Python 3.8.10, совместимые DLL Visual C++ 14.29 в `Sunshine 2/vendor/vc140_win7_x64/`.

---

## Быстрый старт

| Файл | Описание |
| --- | --- |
| [`Sunshine 2/dist/SunshineLauncher2-Setup-2.2.0.exe`](Sunshine 2/dist/SunshineLauncher2-Setup-2.2.0.exe) | Установщик (Inno Setup 6.7.4), без прав администратора |
| [`Sunshine 2/dist/SunshineLauncher2.exe`](Sunshine 2/dist/SunshineLauncher2.exe) | Портативный exe (Python 3.8.10 x64, libtorrent 2.0.9, Pillow 10.4.0) |

Тихая установка:

```bat
SunshineLauncher2-Setup-2.2.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

Запуск из исходников:

```bat
cd "Sunshine 2"
python launcher.py
```

Сборка:

```bat
cd "Sunshine 2"
build_win7.bat        :: собрать dist\SunshineLauncher2.exe (нужен Python 3.8.10)
build_installer.bat   :: собрать установщик (нужен Inno Setup 6.x)
```

---

## Тесты

```bat
cd "Sunshine 2"
python -m unittest discover -s tests -v
```

27 тестов проходят на Python 3.8 и Python 3.14.

---

## Дисклеймер

Лаунчер не содержит пиратского контента, не ищет раздачи и не подключается к warez-сайтам. Он работает с теми ссылками и фидами, которые вы добавляете сами. Каталог содержит только официальные сайты бесплатных/открытых игр. Скачивайте только тот контент, на который у вас есть право.
