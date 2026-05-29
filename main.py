"""Desktop floating window for real-time earnings tracking.

Entry point: python main.py
"""

import os
import sys
import tkinter as tk

from config import ConfigManager
from calculator import EarningsCalculator
from ui.floating_window import FloatingWindow


def get_config_path():
    app_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(app_dir, "data", "config.json")


def set_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def check_single_instance():
    try:
        import ctypes
        # Create a named mutex to detect duplicate instances
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "TimeIsMoneyAppMutex")
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            ctypes.windll.user32.MessageBoxW(0,
                "程序已在运行中", "时间就是金钱", 0x40)
            return False
    except Exception:
        pass
    return True


def main():
    set_dpi_awareness()

    if not check_single_instance():
        sys.exit(0)

    config_path = get_config_path()
    config_mgr = ConfigManager(config_path)
    calc = EarningsCalculator()
    calc.rebuild(config_mgr.get_items())

    root = tk.Tk()
    root.withdraw()  # Hide root window

    app = FloatingWindow(root, calc, config_mgr)
    root.mainloop()


if __name__ == "__main__":
    main()
