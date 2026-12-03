"""
GUI front end for GW2 data downloader
"""

import os
import queue
import subprocess
import sys
import threading
import time
import traceback

from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont
from tkinter.scrolledtext import ScrolledText

import script

LANGUAGES = {
    "en": "English",
    "de": "German",
    "es": "Spanish",
    "fr": "French",
    "zh": "Chinese",
}

class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(("log", text))

    def flush(self):
        pass


def open_path(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)])
        else:
            subprocess.run(["xdg-open", str(path)])
    except Exception as e:
        messagebox.showerror("GW2 API Downloader", f"Could not open {path}\n{e}")

def work(q, langs, out_root, selected, include_common):
    try:
        print(f"Languages: {', '.join(langs) or 'none'} | endpoints ticked: {len(selected)}")
        script.run(langs, out_root, selected=selected, include_common=include_common)
        print("\nDone.")
    except script.Cancelled:
        print("\nStopped by user.")
    except Exception:
        traceback.print_exc()
    finally:
        q.put(("done", None))