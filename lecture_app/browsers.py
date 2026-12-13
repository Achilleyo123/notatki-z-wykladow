"""Find installed web browsers on Windows and open the app in the one the user picked.

Standard library only, because the project hub imports it with its own Python, outside the app's venv.
"""

import json
import subprocess
import webbrowser
from pathlib import Path

try:
    import winreg
except ImportError:  # Not Windows: only the system default browser is offered.
    winreg = None

DEFAULT = "Domyślna przeglądarka systemu"
CONFIG = Path(__file__).resolve().parent.parent / "data" / "config" / "launcher.json"
# Firefox can share a tab, but not the tab's sound, so a lecture would be transcribed as silence.
NO_TAB_AUDIO = ("firefox",)


def command_executable(command: str) -> str:
    command = command.strip()
    if command.startswith('"'):
        return command[1:].split('"', 1)[0]
    return command.split(" -", 1)[0].strip()


def installed() -> dict:
    """Map a browser's display name to its executable, from the Windows browser registration."""
    found = {}
    if winreg is None:
        return found
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            root = winreg.OpenKey(hive, r"SOFTWARE\Clients\StartMenuInternet")
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(root, index)
                except OSError:
                    break
                index += 1
                if name.upper() == "IEXPLORE.EXE":
                    continue
                try:
                    with winreg.OpenKey(root, name) as key:
                        label = winreg.QueryValue(key, None) or name
                    with winreg.OpenKey(root, name + r"\shell\open\command") as key:
                        executable = command_executable(winreg.QueryValue(key, None))
                except OSError:
                    continue
                if executable and Path(executable).exists():
                    found.setdefault(label, executable)
    return dict(sorted(found.items(), key=lambda item: item[0].casefold()))


def choices(browsers: dict) -> list:
    return [DEFAULT, *browsers]


def lacks_tab_audio(label: str) -> bool:
    return any(name in label.casefold() for name in NO_TAB_AUDIO)


def load_choice(path: Path = CONFIG) -> str:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("browser") or DEFAULT
    except (OSError, ValueError, AttributeError):
        return DEFAULT


def save_choice(label: str, path: Path = CONFIG) -> None:
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"browser": label}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # Remembering the choice is a convenience; opening the app must still work.


def open_url(url: str, label: str, browsers: dict = None) -> None:
    browsers = installed() if browsers is None else browsers
    executable = browsers.get(label)
    if executable:
        try:
            subprocess.Popen([executable, url], close_fds=True)
            return
        except OSError:
            pass
    webbrowser.open(url)


def ask(browsers: dict, current: str):
    """Small window shown by start.bat; returns the chosen label or None when closed."""
    import tkinter as tk
    from tkinter import ttk

    options = choices(browsers)
    result = {"value": None}
    window = tk.Tk()
    window.title("Transkrypcja wykładów")
    window.resizable(False, False)
    window.attributes("-topmost", True)
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="W jakiej przeglądarce otworzyć aplikację?", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    selected = tk.StringVar(value=current if current in options else DEFAULT)
    box = ttk.Combobox(frame, textvariable=selected, values=options, state="readonly", width=40)
    box.pack(fill="x", pady=(10, 4))
    note = ttk.Label(frame, text="", foreground="#9a4a12", wraplength=330)
    note.pack(anchor="w")
    remember = tk.BooleanVar(value=True)
    ttk.Checkbutton(frame, text="Zapamiętaj wybór", variable=remember).pack(anchor="w", pady=(6, 10))

    def refresh(*_):
        note.config(text="Firefox nie udostępnia dźwięku karty — wybierz Chrome lub Edge."
                    if lacks_tab_audio(selected.get()) else "")

    def confirm(*_):
        result["value"] = selected.get()
        if remember.get():
            save_choice(result["value"])
        window.destroy()

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x")
    ttk.Button(buttons, text="Anuluj", command=window.destroy).pack(side="right")
    ttk.Button(buttons, text="Otwórz", command=confirm).pack(side="right", padx=(0, 8))
    box.bind("<<ComboboxSelected>>", refresh)
    window.bind("<Return>", confirm)
    window.bind("<Escape>", lambda _: window.destroy())
    refresh()
    window.update_idletasks()
    x = (window.winfo_screenwidth() - window.winfo_width()) // 2
    y = (window.winfo_screenheight() - window.winfo_height()) // 3
    window.geometry(f"+{x}+{y}")
    box.focus_set()
    window.mainloop()
    return result["value"]
