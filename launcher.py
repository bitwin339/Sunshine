#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Точка входа Sunshine Launcher.

Запуск:  python launcher.py
Требования: Python 3.8+ с Tkinter (на Windows 7 — Python 3.8.10).
"""

import os
import sys
import traceback


def main():
    try:
        import tkinter as tk
        from tkinter import messagebox
    except Exception as exc:
        sys.stderr.write("Tkinter не установлен: {}\n".format(exc))
        return 1

    root = None
    try:
        from sunshine.gui import LauncherApp

        root = tk.Tk()
        LauncherApp(root)
        root.mainloop()
        return 0
    except Exception as exc:
        details = traceback.format_exc()
        try:
            messagebox.showerror(
                "Sunshine Launcher — критическая ошибка",
                "Не удалось запустить лаунчер:\n\n{}\n\nПодробности записаны в launcher.log рядом с папкой данных.".format(exc),
                parent=root,
            )
        except Exception:
            try:
                sys.stderr.write(details)
            except Exception:
                pass
        try:
            from sunshine.storage import LauncherStore
            store = LauncherStore()
            with open(str(store.data_dir / "launcher.log"), "a", encoding="utf-8") as fh:
                fh.write(details + "\n")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    # Для запуска из любого каталога (в том числе из .bat и PyInstaller).
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main())
