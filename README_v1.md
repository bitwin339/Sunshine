<p align="center">
  <img src="v1-icon.png" width="128" alt="Sunshine Launcher">
</p>

<h1 align="center">Sunshine Launcher <small>(v1.0.0)</small></h1>

<p align="center">
  Первая версия лёгкого игрового лаунчера для Windows 7 SP1 x64 и новее:<br>
  библиотека игр, торрент-загрузки, JSON-источники Hydra и каталог бесплатных игр.
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-1.0.0-7b61ff?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-7%20SP1%20x64%2B-0078D6?style=flat-square&logo=windows&logoColor=white">
  <img alt="libtorrent" src="https://img.shields.io/badge/libtorrent-2.0.9-3ddc97?style=flat-square">
  <img alt="Tests" src="https://img.shields.io/badge/tests-21%20passed-3ddc97?style=flat-square">
</p>

<p align="center">
  <a href="dist/inst/SunshineLauncher-Setup-1.0.0.exe"><b>Скачать установщик v1</b></a>
  &nbsp;·&nbsp;
  <a href="dist/SunshineLauncher.exe"><b>Портативный exe v1</b></a>
  &nbsp;·&nbsp;
  <a href="README.md"><b>Актуальная версия 2</b></a>
  &nbsp;·&nbsp;
  <a href="Sunshine%202/README.md"><b>Документация v2</b></a>
</p>

> **Это первая версия.** Актуальная вторая версия находится в папке [`Sunshine 2/`](Sunshine%202/README.md) и описана в основном [`README.md`](README.md): в ней добавлены избранное, коллекции, учёт времени игры, быстрая вставка ссылок Hydra Launcher, экспорт/импорт библиотеки и бирюзовое оформление. Версии можно устанавливать и использовать одновременно — у них разные папки данных.

---

## Скриншоты v1

> Скриншоты сделаны в собранном `SunshineLauncher.exe` версии 1.0.0 с демонстрационными данными.

![Библиотека Sunshine Launcher v1](v1-library.png)

| Загрузки | Источники JSON |
| :---: | :---: |
| ![Загрузки v1](v1-downloads.png) | ![Источники JSON v1](v1-sources.png) |

| Выбор ссылки | Каталог бесплатных игр |
| :---: | :---: |
| ![Выбор ссылки v1](v1-source-links.png) | ![Каталог v1](v1-catalog.png) |

| Настройки | Добавление игры |
| :---: | :---: |
| ![Настройки v1](v1-settings.png) | ![Добавление игры v1](v1-add-game.png) |

---

## Возможности v1

- **Библиотека игр**: добавление, редактирование и удаление игр, обложки (PNG/GIF без зависимостей; JPG/BMP/WebP — с Pillow), описание, аргументы запуска, рабочая папка, поиск.
- **Торрент-ссылки**: `magnet:?xt=...`, прямые `http(s)`-ссылки на `.torrent`, локальные `.torrent`-файлы.
  - с `libtorrent` — встроенные загрузки: прогресс, скорость, пиры, пауза/продолжить, повтор, удаление с файлами или без;
  - без `libtorrent` — ссылка открывается во внешнем торрент-клиенте, игру потом можно импортировать из папки.
- **Автоимпорт**: после завершения загрузки лаунчер находит подходящий `.exe` игры (игнорируя установщики, `unins*`, `redist`, `DirectX` и т.п.) и добавляет игру в библиотеку.
- **JSON-источники (формат Download Sources как в Hydra Launcher)**: подключение фида по URL или из файла, фоновое обновление, кэш, поиск, постраничный вывод, выбор ссылки (magnet/`.torrent` — в загрузки, остальные http(s) — в браузере, копирование).
- **Каталог бесплатных игр**: 0 A.D., SuperTuxKart, Xonotic, The Battle for Wesnoth, Luanti, OpenTTD, Shattered Pixel Dungeon, Veloren, Endless Sky, Hedgewars.
- **Настройки**: папка загрузок, автоимпорт, внешний клиент, папка данных, статус движков.
- **Горячие клавиши**: `Ctrl+T` — добавить торрент, `Ctrl+N` — добавить игру, `Ctrl+J` — добавить JSON-источник, `F5` — обновить страницу.
- Тёмная фиолетовая тема, прокрутка колесом мыши.

---

## Установка и запуск v1

| Файл | Описание |
| --- | --- |
| [`dist/inst/SunshineLauncher-Setup-1.0.0.exe`](dist/inst/SunshineLauncher-Setup-1.0.0.exe) | Установщик v1 (Inno Setup 6.7.4, Windows 7 SP1 x64+) |
| [`dist/SunshineLauncher.exe`](dist/SunshineLauncher.exe) | Портативный exe v1 (Python 3.8.10 x64, libtorrent 2.0.9, Pillow 10.4.0) |

Установщик ставит приложение для текущего пользователя в `%LOCALAPPDATA%\Programs\Sunshine Launcher`, создаёт ярлыки и при удалении спрашивает, удалять ли данные.

Запуск из исходников:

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

## Windows 7

- Официально последняя версия Python для Windows 7 — **Python 3.8.10** (нужен Windows 7 **SP1**).
- В exe включены совместимые с Windows 7 DLL Visual C++ 2015–2019 x64 **14.29.30157.0** из [`vendor/vc140_win7_x64/`](vendor/vc140_win7_x64/): `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`. Версия `MSVCP140.dll` из Windows 10/11 требует функций `CopyFile2`/`CreateFile2`, которых нет в Windows 7, из-за чего `libtorrent` падал с `DLL load failed`.
- Если `libtorrent` всё же не загрузится, лаунчер перейдёт в режим внешнего торрент-клиента и покажет причину в «Настройках» и в `launcher.log`.

---

## Сборка v1

```bat
build_win7.bat        :: собрать dist\SunshineLauncher.exe (нужен Python 3.8.10)
build_installer.bat   :: собрать установщик (нужен Inno Setup 6.x)
```

Скрипты создают окружение `.venv_win7`, ставят `pyinstaller==5.13.2`, `Pillow==10.4.0` и `libtorrent`, используют DLL из `vendor\vc140_win7_x64` и компилируют `installer\SunshineLauncher.iss`.

---

## Где хранятся данные v1

`%APPDATA%\SunshineLauncher\`:

- `settings.json` — настройки;
- `library.json` — библиотека игр;
- `downloads.json` — список загрузок;
- `sources.json` и `sources_cache\` — JSON-источники и их кэш;
- `covers\` — обложки;
- `torrents\` — кэш `.torrent`;
- `launcher.log` — журнал ошибок.

Переменная окружения `SUNSHINE_DATA_DIR` переопределяет папку данных. Данные второй версии хранятся отдельно — в `%APPDATA%\SunshineLauncher2`.

---

## Тесты v1

```bat
python -m unittest discover -s tests -v
```

21 тест: хранилище, JSON-источники Hydra, разбор ссылок, форматирование размеров, поиск `.exe`, скачивание `.torrent`, синтаксис Python 3.8. Тесты проходят на Python 3.8 и Python 3.14.

---

## Дисклеймер

Лаунчер не содержит пиратского контента, не ищет раздачи и не подключается к warez-сайтам. Он работает с теми ссылками и фидами, которые вы добавляете сами. Каталог содержит только официальные сайты бесплатных/открытых игр. Скачивайте только тот контент, на который у вас есть право.
