from __future__ import annotations
import os
import sys
import tempfile
import traceback
from datetime import datetime
import tkinter as tk
import re
from typing import Optional

# --- Boot marker (helps diagnose silent exits) ---
try:
    with open(os.path.join(tempfile.gettempdir(), 'tmgui_boot.log'), 'a', encoding='utf-8') as _f:
        _f.write(datetime.utcnow().strftime('%Y-%m-%d %H:%M:%SZ') + ' boot\n')
except Exception:
    pass


# --- Crash logging (helps when running via pythonw / double-click) ---
def _log_crash(exc: BaseException) -> str:
    """Write a crash log to a guaranteed-writable location and return the path."""
    # Prefer a guaranteed-writable location first
    candidates = []
    try:
        candidates.append(os.path.join(os.path.dirname(__file__), 'tmgui_crash.log'))
    except Exception:
        pass
    candidates.append(os.path.join(os.getcwd(), 'tmgui_crash.log'))
    candidates.append(os.path.join(tempfile.gettempdir(), 'tmgui_crash.log'))

    stamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%SZ')
    tb = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    msg = f"[{stamp}] {type(exc).__name__}: {exc}\n{tb}\n"

    last_err = None
    for log_path in candidates:
        try:
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(msg)
            return log_path
        except Exception as e:
            last_err = e
            continue
    return candidates[-1]

def _tk_report_callback_exception(exc, val, tb):
    # Log Tk callback exceptions (often otherwise silent under pythonw)
    err = ''.join(traceback.format_exception(exc, val, tb))
    try:
        log_path = os.path.join(tempfile.gettempdir(), 'tmgui_crash.log')
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(f"[{datetime.utcnow().strftime('%Y-%m-%d %H:%M:%SZ')}] TK CALLBACK\n{err}\n")
    except Exception:
        pass
    try:
        messagebox.showerror('TM Editor error', err)
    except Exception:
        pass

    try:
        root.report_callback_exception = _tk_report_callback_exception  # type: ignore[attr-defined]
    except Exception:
        pass
    try:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    try:
        App(root)
    except Exception as e:
        err = _log_crash(e)
        try:
            messagebox.showerror('TM Editor crashed on startup', err)
        except Exception:
            pass
        raise
    root.geometry("1040x700")
    root.mainloop()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        _log_crash(e)
        raise