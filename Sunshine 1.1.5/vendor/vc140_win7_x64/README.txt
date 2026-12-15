Visual C++ 2015-2019 Redistributable (x64), version 14.29.30157.0
====================================================================

Файлы msvcp140.dll, vcruntime140.dll и vcruntime140_1.dll извлечены из
официального установщика Microsoft Visual C++ 2015-2019 Redistributable (x64)
(https://aka.ms/vs/16/release/vc_redist.x64.exe, файл 14.29.30157.0).

Зачем они здесь:
- libtorrent (cp38 win_amd64) зависит от MSVCP140.dll;
- версия MSVCP140.dll из Windows 10/11 импортирует функции CopyFile2 и
  CreateFile2 из KERNEL32.dll, которых нет в Windows 7, из-за чего импорт
  libtorrent на Windows 7 падает с ошибкой DLL load failed;
- версия 14.29.30157.0 совместима с Windows 7 SP1 и экспортирует все символы,
  необходимые libtorrent.

Сборка (build_win7.bat) кладёт эти DLL рядом с exe вместо системных версий.
