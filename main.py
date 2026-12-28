#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Точка входа для GUI-версии YouTube2Book. Test commit message
"""
import tkinter as tk
from gui.app import YouTubeConverterApp


if __name__ == '__main__':
    root = tk.Tk()
    try:
        root.iconbitmap('icon.ico')
    except tk.TclError:
        pass
    app = YouTubeConverterApp(root)
    root.mainloop()