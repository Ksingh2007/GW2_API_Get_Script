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

def check_selection(selected, langs, include_common):
    if not selected:
        return ("No Endpoints are Ticked. \n\n"
                "Tick at least one endpoint in the list, or press 'Select All'."), None
    by_language = [e for e in selected if e["locale_aware"]]
    independent = [e for e in selected if not e["locale_aware"]]

    lost = []
    if by_language and not langs:
        lost.append(f" - Language-specific endpoints ticked:{len(by_language)}"
                    f"(For example {by_language[0]["path"]}). Ticked at least one Langauge.")
    if independent and not include_common:
        lost.append(f" - Language-independent endpoint ticked: {len(independent)}"
                    f"(for example {independent[0]["path"]})"
                    "Tick 'Language-independent data'.")
    language_group_runs = bool(by_language) and bool(langs)
    common_group_runs = bool(independent) and include_common
    if not language_group_runs and not common_group_runs:
        return "Nothing would be downloaded with these settings:\n\n" + "\n".join(lost), None
    if lost:
        return None, "Some ticked endpoints will be skipped: \n\n" + "\n".join(lost)
    return None, None

class App:
#The window, it is a class so the buttons can all share the same variables.
    def __init__(self, root, plan):
        self.root = root
        self.selectable = [e for e in plan if e["category"] in ("static", "dynamic")]
        self.static = [e for e in self.selectable if e["category"] == "static"]
        self.static_lang = [e for e in self.static if e["locale_aware"]]
        self.common = [e for e in self.static if not e["locale_aware"]]
        self.dynamic = [e for e in self.selectable if e["category"] == "dynamic"]

        self.out_var = tk.StringVar(value="gw2_data")
        self.lang_vars = {code: tk.BooleanVar(value=(code == "en")) for code in LANGUAGES}
        self.common_var = tk.BooleanVar(value=True)
        self.dynamic_var = tk.BooleanVar(value=False)
        self.ep_vars = {e["path"]: tk.BooleanVar(value=(e["category"] == "static")) for e in self.selectable}

        self.queue = queue.Queue()
        self.worker = None
        self.log_file = None
        self.log_path = None
        self.out_root = None
        self.started_at = 0.0
        self.poll_id = None
        self.count_var = tk.StringVar()

        '''Actions to build the window'''
        self.build_window()
        self.poll_queue()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

#Building the Window
    def build_window(self):
        root = self.root
        root.title("GW2 API Downloader")

        top = ttk.Frame(root, padding=10)
        top.pack(fill="x")

        #Left Side
        left = ttk.Frame(top)
        left.pack(side="left", anchor="n")

        out_box = ttk.LabelFrame(left, text="Output folder", padding=8)
        out_box.pack(fill="x", pady=(0, 8))
        ttk.Entry(out_box, textvariable=self.out_var, width=26).pack(side="left")
        ttk.Button(out_box, text="Browse", command=self.browse).pack(side="left", padx=(6, 0))

        lang_box = ttk.LabelFrame(left, text="Languages", padding=8)
        lang_box.pack(fill="x", pady=(0, 8))
        for code, name in LANGUAGES.items():
            ttk.Checkbutton(lang_box, text=f"{name} ({code})", variable=self.lang_vars[code]).pack(anchor="w")

        opt_box = ttk.LabelFrame(left, text="Options", padding=8)
        opt_box.pack(fill="x")
#        ttk.Checkbutton(opt_box, text="Language-independent data (common)", variable=self.common_var).pack(anchor="w")
        ttk.Checkbutton(opt_box, text="Include common endpoints", variable=self.common_var, command=self.on_common_toggle).pack(anchor="w")
        ttk.Checkbutton(opt_box, text="Include dynamic endpoints", variable=self.dynamic_var, command=self.on_dynamic_toggle).pack(anchor="w")

        #Right Side
        right = ttk.LabelFrame(top, text="Endpoints to Download", padding=8)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))

        list_area = ttk.Frame(right)
        list_area.pack(fill="both", expand="True")
        inner = self.make_scrollable(list_area)

        bold = tkfont.nametofont("TkDefaultFont").copy()
        bold.configure(weight="bold")

#        ttk.Label(inner, text="Static Data", font=bold).pack(anchor="w")
 #       for e in self.static:
  #          ttk.Checkbutton(inner, text=e["path"], variable=self.ep_vars[e["path"]], command=self.update_count).pack(anchor="w")
        ttk.Label(inner, text="Static Data", font=bold).pack(anchor="w")
        for e in self.static_lang:
            ttk.Checkbutton(inner, text=e["path"], variable=self.ep_vars[e["path"]], command=self.update_count).pack(anchor="w")
        ttk.Label(inner, text="").pack()
        ttk.Label(inner, text="Common Data", font=bold).pack(anchor="w")
        for e in self.common:
            ttk.Checkbutton(inner, text=e["path"], variable=self.ep_vars[e["path"]], command=self.update_count).pack(anchor="w")

        ttk.Label(inner, text="").pack()
        ttk.Label(inner, text="Dynamic Data (Chnages often, unticked by default)", font=bold).pack(anchor="w")
        for e in self.dynamic:
            ttk.Checkbutton(inner, text=f"{e["path"]} ({e["group"]})",
                            variable=self.ep_vars[e["path"]], command=self.update_count).pack(anchor="w")
            
        select_row = ttk.Frame(right)
        select_row.pack(fill="x", pady=(8, 0))
        ttk.Button(select_row, text="Select All (Static)", command=self.select_static).pack(side="left")
        ttk.Button(select_row, text="Clear All", command=self.clear_all).pack(side="left", padx=(6,0))
        ttk.Label(select_row, textvariable=self.count_var).pack(side="right")

        #button
        row = ttk.Frame(root, padding=(10, 0))
        row.pack(fill="x")
        self.start_btn = ttk.Button(row, text="Start", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(row, text="Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=(6, 0))
        self.log_btn = ttk.Button(row, text="Open Log", state="disabled", command=lambda: open_path(self.log_path))
        self.log_btn.pack(side="left", padx=(6, 0))
        self.dir_btn = ttk.Button(row, text="Open Folder", state="disabled", command=lambda: open_path(self.out_root))
        self.dir_btn.pack(side="left", padx=(6, 0))
        ttk.Button(row, text="Exit", command=self.on_close).pack(side="right")

        #log box
        self.log_box = ScrolledText(root, height=14, state="disabled", wrap="word")
        self.log_box.pack(fill="both", expand=True, padx=10, pady=10)

        self.update_count()

    def make_scrollable(self, parent):
        #A box that scrolls
        canvas = tk.Canvas(parent, width=380, height=330, highlightthickness=0)
        self.canvas = canvas
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)

        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        def on_wheel(event):
        #Only scroll when the mouse is over the list
            if not str(event.widget).startswith(str(canvas)):
                return
            if event.num == 4:
                step = -1
            elif event.num == 5:
                step = 1
            else:
                step = -1 if event.delta > 0 else 1
            canvas.yview_scroll(step, "units")

        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(sequence, on_wheel, add="+")

        return inner

    #Smaller Buttons
    def browse(self):
        folder = filedialog.askdirectory(title="Choose the output Folder")
        if folder:
            self.out_var.set(folder)

    def on_dynamic_toggle(self):
        #one click ticks or unticks every dynamic endpoint in the list
        ticked = self.dynamic_var.get()
        for e in self.dynamic:
            self.ep_vars[e["path"]].set(ticked)
        if ticked:
            self.canvas.yview_moveto(1.0)
        self.update_count()

    def on_common_toggle(self):
        ticked = self.common_var.get()
        for e in self.common:
            self.ep_vars[e["path"]].set(ticked)
        self.update_count()

    def select_static(self):
        for e in self.static:
            self.ep_vars[e["path"]].set(True)
        self.common_var.set(True)
        self.update_count()

    def clear_all(self):
        for var in self.ep_vars.values():
            var.set(False)
        self.common_var.set(False)
        self.dynamic_var.set(False)
        self.update_count()

    def update_count(self):
        ticked = sum(1 for e in self.selectable if self.ep_vars[e["path"]].get())
        dynamic = sum(1 for e in self.dynamic if self.ep_vars[e["path"]].get())
        text = f"{ticked} of {len(self.selectable)} endpoints ticked"
        if dynamic:
            text += f" ({dynamic} dynamic)"
        self.count_var.set(text)

    #Log box
    def append_log(self, text):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def poll_queue(self):
        #take anything downloaded and put it into the log box
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self.append_log(payload)
                elif kind == "done":
                    self.finish()
        except queue.Empty:
            pass
        self.poll_id = self.root.after(100, self.poll_queue)

    #Start / Stop / Finish

    def set_running(self, running):
        self.start_btn.configure(state="disabled" if running else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")

    def end_logging(self):
        #Put print() back to normal and clsoe the log file
        sys.stdout = sys.__stdout__
        sys.stderr = sys.__stderr__
        if self.log_file:
            self.log_file.close()
            self.log_file = None

    def start(self):
        langs = [code for code in LANGUAGES if self.lang_vars[code].get()]
        selected = [e for e in self.selectable if self.ep_vars[e["path"]].get()]
        include_common = any(not e["locale_aware"] for e in selected) 
        #include_common = self.common_var.get()
        #selected = [e for e in self.selectable if self.ep_vars[e["path"]].get()]

        problem, warning = check_selection(selected, langs, include_common)
        if problem:
            messagebox.showwarning("Nothing to download", problem)
            return
        if warning and not messagebox.askokcancel("Some endpoints will be skipped", warning + "\n\nStart anyway?"):
            return

   #     will_download = [
    #        e for e in selected
     #       if (e["locale_aware"] and langs) or (not e["locale_aware"] and include_common)
      #  ]

       # if not will_download:
        #    messagebox.showinfo(
         #       "Nothing Selected",
          #      "Nothing to Download with These Settings. \n \n"
           #     "Tick at least one Endpoint, and either a language or the\n"
            #    "language-independent option"
            #)
            #return

        try:
            self.out_root = Path(self.out_var.get().strip() or "gw2_data")
            self.out_root.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
            self.log_path = self.out_root / f"download_log_{stamp}.txt"
            self.log_file = open(self.log_path, "w", encoding="utf-8")
        except OSError as e:
            messagebox.showerror("Cannot create the output folder",
                                 f"Could not create the folder or the log file in:\n"
                                 f"{self.out_var.get()}\n\nWindows says: {e}")
            return

        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")
        self.log_btn.configure(state="disabled")
        self.dir_btn.configure(state="disabled")

        #Everything printed after this goes to the log box AND the log fle
        sys.stdout = sys.stderr = script.Tee(QueueWriter(self.queue), self.log_file)

        script.stop_event.clear()
        self.started_at = time.time()
        self.set_running(True)
        self.worker = threading.Thread(
            target=work,
            args=(self.queue, langs, self.out_root, selected, include_common),
            daemon=True,
        )
        self.worker.start()

    def stop(self):
        script.stop_event.set()
        self.stop_btn.configure(state="disabled")
        print("Stopping...")

    def finish(self):
        elapsed = int(time.time() - self.started_at)
        hours, rest = divmod(elapsed, 3600)
        minutes, seconds = divmod(rest, 60)
        print(f"it took {hours:02}:{minutes:02}:{seconds:02} time")
        print(f"Log saved to {self.log_path}")
        self.end_logging()
        self.set_running(False)
        self.log_btn.configure(state="normal")
        self.dir_btn.configure(state="normal")

    def on_close(self):
        if self.worker is not None and self.worker.is_alive():
            script.stop_event.set()
            self.worker.join(timeout=10) # Give it time to notice the stop
        self.end_logging()
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id) #Stop the timer
        self.root.destroy()

def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    root.withdraw()
    if sys.platform != "win32":
        ttk.Style().theme_use("clam")

    try:
        plan = script.build_plan()
    except (SystemExit, Exception) as e:
        messagebox.showerror("GW2 API Downloader",
                             f"Could not load the endpoint list: \n{e}\n\n"
                             "Check your internet connection and try again.")
        root.destroy()
        return

    App(root, plan)
    root.deiconify()
    root.mainloop()

if __name__ == "__main__":
    main()