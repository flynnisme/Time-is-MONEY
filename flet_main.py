"""Time Is Money - Flet-based Real-time Earnings Tracker.

Entry point: python flet_main.py
"""

import flet as ft
from flet import Page

from config import ConfigManager
from calculator import EarningsCalculator
from flet_app import FloatingWindowApp

_instance_mutex = None


def get_config_path():
    import os
    app_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(app_dir, "data", "config.json")


def set_dpi_awareness():
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def check_single_instance():
    global _instance_mutex
    try:
        import ctypes

        _instance_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "TimeIsMoneyFletAppMutex")
        return ctypes.windll.kernel32.GetLastError() != 183
    except Exception:
        return True


async def main(page: Page):
    config_path = get_config_path()
    config_mgr = ConfigManager(config_path)
    calc = EarningsCalculator()
    calc.rebuild(config_mgr.get_items())

    display = config_mgr.get_display()
    theme_name = display.get("theme", "dark")
    always_on_top = display.get("always_on_top", True)

    # Window settings
    page.title = "时间就是金钱"
    page.window.width = 340
    page.window.height = 164
    page.window.min_width = 280
    page.window.min_height = 130
    page.window.max_width = 1200
    page.window.max_height = 900
    page.window.always_on_top = always_on_top
    page.window.movable = True
    page.window.resizable = True
    page.window.title_bar_hidden = True
    page.window.frameless = True
    page.window.skip_task_bar = True
    page.window.bgcolor = ft.Colors.TRANSPARENT
    await page.window.center()

    # Theme
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(font_family="Microsoft YaHei UI")
    page.bgcolor = ft.Colors.TRANSPARENT
    page.padding = 0
    page.spacing = 0

    FloatingWindowApp(page, calc, config_mgr, theme_name)
    page.update()


if __name__ == "__main__":
    set_dpi_awareness()
    if check_single_instance():
        ft.run(main, view=ft.AppView.FLET_APP)
