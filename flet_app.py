"""Flet desktop UI for the real-time earnings tracker."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from io import BytesIO
import re
import time
import uuid

import flet as ft
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from config import ITEM_KINDS, ITEM_PERIODS, ITEM_RANGE_TYPES

try:
    import flet_charts as fch
except ImportError:
    fch = None


THEMES = {
    "apple": {
        "panel": "#1c1c1e", "surface": "#242426", "card": "#2c2c2e",
        "border": "#48484a", "value": "#d8c3a5", "title": "#aeaeb2",
        "accent": "#30d158", "btn_fg": "#8e8e93", "topmost_active": "#0a84ff",
    },
    "dark": {
        "panel": "#1c1c1e", "surface": "#242426", "card": "#2c2c2e",
        "border": "#38383a", "value": "#f5f5f7", "title": "#98989d",
        "accent": "#30d158", "btn_fg": "#98989d", "topmost_active": "#0a84ff",
    },
    "light": {
        "panel": "#f2f2f7", "surface": "#ffffff", "card": "#e5e5ea",
        "border": "#c7c7cc", "value": "#1c1c1e", "title": "#636366",
        "accent": "#34c759", "btn_fg": "#8e8e93", "topmost_active": "#007aff",
    },
    "blue": {
        "panel": "#1c2533", "surface": "#263449", "card": "#30435c",
        "border": "#2d4a6f", "value": "#e8f0fe", "title": "#7bafd4",
        "accent": "#4fc3f7", "btn_fg": "#7bafd4", "topmost_active": "#4fc3f7",
    },
    "warm": {
        "panel": "#2c2220", "surface": "#382b28", "card": "#463531",
        "border": "#4a3632", "value": "#f5e6d3", "title": "#b89a85",
        "accent": "#ff9800", "btn_fg": "#b89a85", "topmost_active": "#ff9800",
    },
}

DEFAULT_WIDTH = 360
DEFAULT_HEIGHT = 164
COMPACT_HEIGHT = 92
OVERVIEW_HEIGHT = 245
DETAIL_HEIGHT = 330
FONT_FAMILY = "Microsoft YaHei UI"
FIELD_BG = "#242426"
FIELD_BORDER = "#454549"
FIELD_FOCUS = "#0a84ff"
SETTINGS_BG = "#151517"
SETTINGS_SURFACE = "#202023"
SETTINGS_CARD = "#29292d"


async def center_window(page: ft.Page):
    await page.window.center()


async def close_window(page: ft.Page):
    await page.window.close()


async def resize_window(page: ft.Page, edge):
    await page.window.start_resizing(edge)


def _clamp(value, low, high):
    return max(low, min(high, value))


def _valid_color(color: str) -> bool:
    return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", color.strip()))


def _blend_color(foreground: str, opacity: float, background: str) -> str:
    def rgb(color):
        return tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))

    fg = rgb(foreground)
    bg = rgb(background)
    mixed = tuple(round(fg[index] * opacity + bg[index] * (1 - opacity)) for index in range(3))
    return f"#{mixed[0]:02x}{mixed[1]:02x}{mixed[2]:02x}"


class FloatingWindowApp:
    """Floating panel plus settings and chart views."""

    THEMES = THEMES

    def __init__(self, page: ft.Page, calculator, config_manager, theme_name: str):
        self.page = page
        self.calculator = calculator
        self.config = config_manager
        display = self.config.get_display()
        self.theme_name = theme_name if theme_name in THEMES else "apple"
        self.theme_colors = THEMES[self.theme_name]
        self.font_color = display.get("font_color", self.theme_colors["value"])
        self.font_opacity = float(display.get("font_opacity", 1.0))
        self.window_opacity = float(display.get("opacity", 1.0))
        self.always_on_top = bool(display.get("always_on_top", True))
        self.minimized = False
        self.overview_open = False
        self.income_details_open = False
        self.expense_details_open = False
        self.active_view = "main"
        self.secondary_view = None

        self._build_main_view()
        self._restore_geometry()
        self.page.window.on_event = self._on_window_event
        self.page.run_task(self._tick)

    def _build_main_view(self):
        colors = self.theme_colors
        self.title_text = ft.Text("今日收益", size=14, weight=ft.FontWeight.W_600)
        self.status_dot = ft.Text("●", size=8)
        self.status_text = ft.Text("实时", size=10)
        self.value_text = ft.Text("¥ 0.00", size=27, weight=ft.FontWeight.BOLD)
        self.collapsed_hint = ft.Text("＋ 展开", size=12, weight=ft.FontWeight.BOLD, visible=False)
        self.collapsed_button = ft.TextButton(
            content=self.collapsed_hint,
            visible=False,
            on_click=self._toggle_minimized,
        )

        header = ft.Row(
            [
                ft.WindowDragArea(
                    expand=True,
                    content=ft.Row([self.title_text, self.status_dot, self.status_text], spacing=6),
                ),
                ft.Row(
                    [
                        self._icon_button(ft.Icons.PUSH_PIN, "置顶", self._toggle_always_on_top),
                        self._icon_button(ft.Icons.REMOVE, "折叠", self._toggle_minimized),
                        self._icon_button(ft.Icons.CLOSE, "关闭", self._close),
                    ],
                    spacing=0,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        self.overview_toggle = self._icon_button(
            ft.Icons.KEYBOARD_ARROW_DOWN,
            "展开收支概览",
            self._toggle_overview,
        )
        self.income_label = ft.Text("收入截至目前", size=11, weight=ft.FontWeight.BOLD)
        self.expense_label = ft.Text("支出截至目前", size=11, weight=ft.FontWeight.BOLD)
        self.income_amount = ft.Text("¥ 0.00", size=12, weight=ft.FontWeight.W_600)
        self.expense_amount = ft.Text("¥ 0.00", size=12, weight=ft.FontWeight.W_600)
        self.income_detail_button = ft.TextButton("展开", on_click=self._toggle_income_details)
        self.expense_detail_button = ft.TextButton("展开", on_click=self._toggle_expense_details)
        self.income_items = ft.Column(spacing=2, visible=False)
        self.expense_items = ft.Column(spacing=2, visible=False)
        self.overview_column = ft.Column(
            [
                self._summary_row(self.income_label, self.income_amount, self.income_detail_button),
                self.income_items,
                self._summary_row(self.expense_label, self.expense_amount, self.expense_detail_button),
                self.expense_items,
            ],
            spacing=1,
            visible=False,
        )

        self.opacity_slider = ft.Slider(
            min=5,
            max=100,
            value=round(self.window_opacity * 100),
            width=150,
            on_change=self._change_window_opacity,
        )
        bottom_row = ft.Row(
            [
                ft.Row(
                    [
                        self._icon_button(ft.Icons.SETTINGS, "设置", self._open_settings),
                        self._icon_button(ft.Icons.SHOW_CHART, "今日净收益走势", self._open_chart),
                        self.opacity_slider,
                    ],
                    spacing=0,
                ),
                ft.GestureDetector(
                    mouse_cursor=ft.MouseCursor.RESIZE_DOWN_RIGHT,
                    content=ft.Icon(ft.Icons.DRAG_HANDLE, size=17),
                    on_pan_start=lambda _: self.page.run_task(
                        resize_window, self.page, ft.WindowResizeEdge.BOTTOM_RIGHT
                    ),
                    on_double_tap=lambda _: self._reset_window_size(),
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        self.main_container = ft.Container(
            expand=True,
            padding=ft.Padding(left=10, top=10, right=10, bottom=16),
            border_radius=14,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Column(
                [
                    header,
                    self.value_text,
                    self.collapsed_button,
                    self.overview_toggle,
                    self.overview_column,
                    bottom_row,
                ],
                spacing=4,
                tight=True,
            ),
        )
        self.page.add(self.main_container)
        self._apply_theme_controls()

    def _summary_row(self, label, amount, button):
        return ft.Row(
            [
                label,
                ft.Row([button, amount], spacing=2),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

    def _icon_button(self, icon, tooltip, on_click):
        return ft.IconButton(
            icon=icon,
            icon_size=15,
            tooltip=tooltip,
            width=28,
            height=28,
            padding=0,
            on_click=on_click,
        )

    def _restore_geometry(self):
        display = self.config.get_display()
        self.page.window.width = int(display.get("window_width") or DEFAULT_WIDTH)
        self.page.window.height = max(DEFAULT_HEIGHT, int(display.get("window_height") or DEFAULT_HEIGHT))
        x = display.get("window_x")
        y = display.get("window_y")
        if x is not None and y is not None:
            self.page.window.left = int(x)
            self.page.window.top = int(y)
        else:
            self.page.run_task(center_window, self.page)
        self.page.window.always_on_top = self.always_on_top
        self.page.window.opacity = self.window_opacity
        self.page.update()

    def _main_height(self):
        if self.minimized:
            return COMPACT_HEIGHT
        if self.income_details_open or self.expense_details_open:
            return DETAIL_HEIGHT
        if self.overview_open:
            return OVERVIEW_HEIGHT
        return DEFAULT_HEIGHT

    def _set_main_size(self):
        self.page.window.width = max(DEFAULT_WIDTH, self.page.window.width or DEFAULT_WIDTH)
        self.page.window.height = self._main_height()
        self.page.update()

    def _toggle_minimized(self, _=None):
        self.minimized = not self.minimized
        if self.minimized:
            self.overview_open = False
            self.income_details_open = False
            self.expense_details_open = False
        self.value_text.visible = not self.minimized
        self.collapsed_button.visible = self.minimized
        self.collapsed_hint.visible = self.minimized
        self.overview_toggle.visible = not self.minimized
        self.overview_column.visible = self.overview_open and not self.minimized
        self._sync_detail_visibility()
        self._set_main_size()

    def _toggle_overview(self, _=None):
        if self.minimized:
            self._toggle_minimized()
        self.overview_open = not self.overview_open
        if not self.overview_open:
            self.income_details_open = False
            self.expense_details_open = False
        self.overview_column.visible = self.overview_open
        self.overview_toggle.icon = (
            ft.Icons.KEYBOARD_ARROW_UP if self.overview_open else ft.Icons.KEYBOARD_ARROW_DOWN
        )
        self._sync_detail_visibility()
        self._set_main_size()

    def _toggle_income_details(self, _=None):
        self.income_details_open = not self.income_details_open
        self._sync_detail_visibility()
        self._set_main_size()

    def _toggle_expense_details(self, _=None):
        self.expense_details_open = not self.expense_details_open
        self._sync_detail_visibility()
        self._set_main_size()

    def _sync_detail_visibility(self):
        self.income_items.visible = self.overview_open and self.income_details_open
        self.expense_items.visible = self.overview_open and self.expense_details_open
        self.income_detail_button.content = "收起" if self.income_details_open else "展开"
        self.expense_detail_button.content = "收起" if self.expense_details_open else "展开"

    def _render_items(self, target, items):
        title = _blend_color(self.theme_colors["title"], self.font_opacity, self.theme_colors["panel"])
        value = _blend_color(self.font_color, self.font_opacity, self.theme_colors["panel"])
        if not items:
            target.controls = [ft.Text("暂无明细", size=10, italic=True, color=title)]
            return
        target.controls = [
            ft.Row(
                [
                    ft.Text(item["name"], size=10, color=title),
                    ft.Text(f"¥ {item['amount']:,.2f}", size=10, color=value),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            )
            for item in items
        ]

    def _toggle_always_on_top(self, _=None):
        self.set_always_on_top(not self.always_on_top, save=True)

    def set_always_on_top(self, enabled, save=False):
        self.always_on_top = bool(enabled)
        self.page.window.always_on_top = self.always_on_top
        if save:
            self.config.update_display("always_on_top", self.always_on_top)
        self.page.update()

    def _change_window_opacity(self, event):
        opacity = _clamp(float(event.control.value) / 100, 0.05, 1.0)
        self.window_opacity = opacity
        self.page.window.opacity = opacity
        self.config.update_display("opacity", round(opacity, 2))
        self.page.update()

    def _reset_window_size(self, _=None):
        self.page.window.width = DEFAULT_WIDTH
        self.page.window.height = self._main_height()
        self.page.update()

    def _open_settings(self, _=None):
        if self.secondary_view is not None:
            return
        self.secondary_view = SettingsView(self)
        self._show_secondary(self.secondary_view.container, 1180, 780)

    def _open_chart(self, _=None):
        if self.secondary_view is not None:
            return
        self.secondary_view = ChartView(self)
        self._show_secondary(self.secondary_view.container, 900, 610)

    def _show_secondary(self, container, width, height):
        self.active_view = "secondary"
        self.main_container.visible = False
        self.page.overlay.append(container)
        self.page.window.width = width
        self.page.window.height = height
        self.page.run_task(center_window, self.page)
        self.page.update()

    def close_secondary(self):
        if self.secondary_view and self.secondary_view.container in self.page.overlay:
            self.page.overlay.remove(self.secondary_view.container)
        self.secondary_view = None
        self.active_view = "main"
        self.main_container.visible = True
        self.page.window.width = DEFAULT_WIDTH
        self.page.window.height = self._main_height()
        self.page.run_task(center_window, self.page)
        self.page.update()

    def apply_display_preview(self, theme=None, font_color=None, font_opacity=None, always_on_top=None):
        if theme in THEMES:
            self.theme_name = theme
            self.theme_colors = THEMES[theme]
        if font_color and _valid_color(font_color):
            self.font_color = font_color
        if font_opacity is not None:
            self.font_opacity = _clamp(float(font_opacity), 0.0, 1.0)
        if always_on_top is not None:
            self.set_always_on_top(always_on_top, save=False)
        self._apply_theme_controls()

    def _apply_theme_controls(self):
        colors = self.theme_colors
        effective_value = _blend_color(self.font_color, self.font_opacity, colors["panel"])
        title = _blend_color(colors["title"], self.font_opacity, colors["panel"])
        button = _blend_color(colors["btn_fg"], self.font_opacity, colors["panel"])
        self.main_container.bgcolor = colors["panel"]
        self.value_text.color = effective_value
        self.collapsed_hint.color = effective_value
        self.title_text.color = title
        self.status_dot.color = "#7FAFC8"
        self.status_text.color = "#9AA8B8"
        for control in self._walk(self.main_container):
            if isinstance(control, ft.IconButton):
                control.icon_color = button
            elif isinstance(control, ft.Icon):
                control.color = button
        self.income_amount.color = effective_value
        self.expense_amount.color = effective_value
        self.income_label.color = title
        self.expense_label.color = title
        self.page.update()

    def _walk(self, control):
        yield control
        for child in getattr(control, "controls", []):
            yield from self._walk(child)
        content = getattr(control, "content", None)
        if isinstance(content, ft.Control):
            yield from self._walk(content)

    def _on_window_event(self, event):
        if event.type in (ft.WindowEventType.MOVED, ft.WindowEventType.RESIZED):
            self._save_geometry()

    def _save_geometry(self):
        if self.active_view != "main":
            return
        display = self.config.data.setdefault("display", {})
        display["window_x"] = self.page.window.left
        display["window_y"] = self.page.window.top
        display["window_width"] = self.page.window.width
        display["window_height"] = self.page.window.height
        display["manual_width"] = True
        display["manual_height"] = True
        self.config.save()

    def _close(self, _=None):
        self._save_geometry()
        self.page.run_task(close_window, self.page)

    def notify(self, message):
        self.page.show_dialog(ft.SnackBar(ft.Text(message), show_close_icon=True))

    async def _tick(self):
        while True:
            breakdown = self.calculator.get_daily_breakdown(datetime.now())
            self.value_text.value = f"¥ {breakdown['net_total']:,.2f}"
            self.income_amount.value = f"¥ {breakdown['income_total']:,.2f}"
            self.expense_amount.value = f"¥ {breakdown['expense_total']:,.2f}"
            if self.income_details_open:
                self._render_items(self.income_items, breakdown["income_items"])
            if self.expense_details_open:
                self._render_items(self.expense_items, breakdown["expense_items"])
            self.page.update()
            await asyncio.sleep(0.1)


class SettingsView:
    """Settings view with the same item model as the Tkinter implementation."""

    def __init__(self, app: FloatingWindowApp):
        self.app = app
        self.page = app.page
        self.config = app.config
        self.calculator = app.calculator
        display = self.config.get_display()
        self.original = {
            "theme": app.theme_name,
            "font_color": app.font_color,
            "font_opacity": app.font_opacity,
            "always_on_top": app.always_on_top,
        }
        self.item_cards = []
        self.theme = ft.Dropdown(
            value=app.theme_name,
            width=168,
            options=[ft.dropdown.Option(key, label) for key, label in (
                ("apple", "Apple"), ("dark", "深色"), ("light", "浅色"),
                ("blue", "蓝色"), ("warm", "暖色"),
            )],
            on_select=self._preview_display,
            dense=True,
            text_size=12,
            height=42,
            border_radius=8,
            border_width=1,
            border_color=FIELD_BORDER,
            focused_border_color=FIELD_FOCUS,
            focused_border_width=1,
            filled=True,
            fill_color=FIELD_BG,
            content_padding=10,
        )
        self.font_opacity = ft.Slider(
            min=0, max=100, divisions=100, value=round(app.font_opacity * 100),
            width=250, label="{value}%", on_change=self._preview_display,
        )
        self.font_color = self._field("字体颜色", app.font_color, 150)
        self.font_color.on_change = self._preview_display
        self.always_on_top = ft.Checkbox(
            label="始终置顶", value=app.always_on_top, on_change=self._preview_display,
            active_color="#0a84ff",
        )
        self.items_column = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        for item in self.config.get_items():
            self._add_item_card(item)
        if not self.item_cards:
            self._add_item()
        self.container = self._build()

    def _build(self):
        header = ft.Row(
            [
                ft.Column([
                    ft.Text("收入与支出", size=21, weight=ft.FontWeight.BOLD),
                    ft.Text("设置收入、支出与计算时间范围", size=11, color="#8e8e93"),
                ], spacing=2),
                ft.Row([
                    self._button("取消", ft.Icons.CANCEL, self.cancel),
                    self._button("保存", ft.Icons.SAVE, self.save, primary=True),
                ], spacing=8),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )
        swatches = ft.Row([
            ft.Container(
                width=24, height=24, bgcolor=color, border_radius=4,
                on_click=lambda _, value=color: self._pick_color(value),
            )
            for color in ("#f5f5f7", "#aeaeb2", "#0a84ff", "#30d158", "#ff9f0a")
        ])
        display = ft.Row(
            [
                self._settings_group(
                    "界面主题",
                    "切换悬浮窗配色",
                    ft.Icons.PALETTE_OUTLINED,
                    self.theme,
                    width=236,
                ),
                self._settings_group(
                    "文字样式",
                    "调整金额文字的颜色与透明度",
                    ft.Icons.FORMAT_COLOR_TEXT,
                    ft.Column([
                        ft.Row([self.font_color, swatches], spacing=12),
                        self.font_opacity,
                    ], spacing=4),
                    expand=True,
                ),
                self._settings_group(
                    "窗口行为",
                    "保持悬浮窗显示在最前方",
                    ft.Icons.PUSH_PIN_OUTLINED,
                    self.always_on_top,
                    width=230,
                ),
            ],
            spacing=12,
        )
        return ft.Container(
            left=8, top=8, width=1164, height=764, bgcolor=SETTINGS_BG, padding=20,
            border_radius=18,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Column([
                header,
                self._section_title("显示设置", "主题、字体与窗口行为"),
                display,
                ft.Row([
                    self._section_title("收入与支出项目", "每个项目分别配置金额与参与计算的时间规则"),
                    self._button("添加项目", ft.Icons.ADD, self._add_item),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                self.items_column,
            ], spacing=10, expand=True),
        )

    def _field(self, label, value="", width=150):
        return ft.TextField(
            value=str(value or ""),
            label=label,
            width=width,
            height=42,
            dense=True,
            text_size=12,
            label_style=ft.TextStyle(size=11, color="#aeb4bd"),
            filled=True,
            fill_color=FIELD_BG,
            border_radius=8,
            border_width=1,
            border_color=FIELD_BORDER,
            focused_border_color=FIELD_FOCUS,
            focused_border_width=1,
            content_padding=10,
        )

    def _dropdown(self, value, options, width):
        return ft.Dropdown(
            value=value,
            width=width,
            height=42,
            dense=True,
            text_size=12,
            options=[ft.dropdown.Option(key, label) for key, label in options.items()],
            filled=True,
            fill_color=FIELD_BG,
            border_radius=8,
            border_width=1,
            border_color=FIELD_BORDER,
            focused_border_color=FIELD_FOCUS,
            focused_border_width=1,
            content_padding=10,
        )

    def _button(self, label, icon, on_click, primary=False):
        return ft.Button(
            label,
            icon=icon,
            height=38,
            color="#ffffff",
            bgcolor="#0a84ff" if primary else "#303034",
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
            on_click=on_click,
        )

    def _section_title(self, title, subtitle):
        return ft.Column([
            ft.Text(title, size=13, weight=ft.FontWeight.BOLD, color="#f5f5f7"),
            ft.Text(subtitle, size=10, color="#8e8e93"),
        ], spacing=1)

    def _settings_group(self, title, subtitle, icon, content, width=None, expand=False):
        return ft.Container(
            width=width,
            expand=expand,
            bgcolor=SETTINGS_SURFACE,
            border=ft.Border.all(1, "#303034"),
            border_radius=12,
            padding=14,
            content=ft.Column([
                ft.Row([
                    ft.Icon(icon, size=16, color="#8e8e93"),
                    ft.Text(title, size=12, weight=ft.FontWeight.BOLD, color="#f5f5f7"),
                ], spacing=7),
                ft.Text(subtitle, size=10, color="#8e8e93"),
                content,
            ], spacing=7),
        )

    def _add_item_card(self, item=None, _=None):
        item = item or {}
        card = {
            "id": item.get("id", ""),
            "kind": self._dropdown(item.get("kind", "income"), ITEM_KINDS, 126),
            "frequency": self._dropdown(item.get("frequency", item.get("period", "month")), ITEM_PERIODS, 126),
            "range_type": self._dropdown(item.get("range_type", "all"), ITEM_RANGE_TYPES, 146),
            "name": self._field("名称", item.get("name", ""), 210),
            "amount": self._field("金额", item.get("amount", 0), 142),
            "enabled": ft.Switch(
                value=item.get("enabled", True),
                scale=0.72,
                active_color="#ffffff",
                active_track_color="#30d158",
                inactive_track_color="#48484a",
            ),
            "start_time": self._field("生效开始", item.get("start_time", ""), 194),
            "end_time": self._field("生效结束", item.get("end_time", ""), 194),
            "work_start": self._field("每日开始", self._format_work_hour(item.get("work_start")), 122),
            "work_end": self._field("每日结束", self._format_work_hour(item.get("work_end")), 122),
        }
        delete_button = ft.IconButton(
            ft.Icons.DELETE_OUTLINE,
            icon_size=18,
            icon_color="#8e8e93",
            tooltip="删除项目",
            hover_color="#3a2428",
            width=34,
            height=34,
            on_click=lambda _: self._remove_card(card),
        )
        delete_button.on_hover = lambda event: self._hover_delete(delete_button, event)
        card["container"] = ft.Container(
            bgcolor=SETTINGS_CARD,
            border=ft.Border.all(1, "#38383d"),
            border_radius=12,
            padding=14,
            content=ft.Row([
                ft.Column([
                    self._card_heading("基础信息", "定义项目名称、类型和金额"),
                    ft.Row([card["kind"], card["frequency"], card["name"], card["amount"]], spacing=10),
                    self._card_heading("计算规则", "指定参与计算的日期与每日时间段"),
                    ft.Row([
                        card["range_type"], card["start_time"], card["end_time"],
                        card["work_start"], card["work_end"],
                    ], spacing=10),
                    ft.Text("日期支持 YYYY-MM-DD 或 YYYY-MM-DD HH:MM；每日时间使用 HH:MM，留空表示全天。", size=10, color="#8e8e93"),
                ], spacing=8, expand=True),
                ft.Container(
                    width=112,
                    bgcolor="#242427",
                    border_radius=10,
                    padding=10,
                    content=ft.Column([
                        ft.Text("操作", size=11, weight=ft.FontWeight.BOLD, color="#aeb4bd"),
                        ft.Row([ft.Text("启用", size=11, color="#d1d1d6"), card["enabled"]], spacing=0),
                        ft.Divider(height=1, color="#38383d"),
                        delete_button,
                    ], spacing=8),
                ),
            ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.START),
        )
        self.item_cards.append(card)
        self.items_column.controls.append(card["container"])
        self.page.update()

    def _card_heading(self, title, subtitle):
        return ft.Row([
            ft.Text(title, size=11, weight=ft.FontWeight.BOLD, color="#f5f5f7"),
            ft.Text(subtitle, size=10, color="#8e8e93"),
        ], spacing=8)

    def _hover_delete(self, button, event):
        button.icon_color = "#ff453a" if str(event.data).lower() == "true" else "#8e8e93"
        self.page.update()

    def _add_item(self, _=None):
        self._add_item_card({"name": f"项目 {len(self.item_cards) + 1}"})

    def _remove_card(self, card):
        if card in self.item_cards:
            self.item_cards.remove(card)
            self.items_column.controls.remove(card["container"])
            self.page.update()

    def _pick_color(self, color):
        self.font_color.value = color
        self._preview_display()
        self.page.update()

    def _preview_display(self, _=None):
        self.app.apply_display_preview(
            theme=self.theme.value,
            font_color=self.font_color.value,
            font_opacity=float(self.font_opacity.value) / 100,
            always_on_top=self.always_on_top.value,
        )

    def _format_work_hour(self, value):
        if value is None:
            return ""
        total_minutes = round(float(value) * 60)
        return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"

    def _parse_work_hour(self, value):
        value = value.strip()
        if not value:
            return None
        parts = value.split(":")
        if len(parts) != 2:
            raise ValueError("每日时间必须使用 HH:MM 格式")
        hour, minute = int(parts[0]), int(parts[1])
        if not 0 <= hour <= 24 or not 0 <= minute < 60 or (hour == 24 and minute != 0):
            raise ValueError("每日时间范围必须在 00:00 到 24:00 之间")
        return hour + minute / 60

    def _parse_datetime(self, value):
        value = value.strip()
        return datetime.fromisoformat(value).isoformat() if value else ""

    def _collect_items(self):
        items = []
        for card in self.item_cards:
            name = card["name"].value.strip() or f"项目 {len(items) + 1}"
            amount = float(card["amount"].value or 0)
            start_time = self._parse_datetime(card["start_time"].value)
            end_time = self._parse_datetime(card["end_time"].value)
            if start_time and end_time and datetime.fromisoformat(start_time) > datetime.fromisoformat(end_time):
                raise ValueError(f"项目“{name}”的生效开始时间不能晚于结束时间")
            work_start = self._parse_work_hour(card["work_start"].value)
            work_end = self._parse_work_hour(card["work_end"].value)
            if (work_start is None) != (work_end is None):
                raise ValueError(f"项目“{name}”的每日开始和结束必须同时填写")
            if work_start is not None and not 0 <= work_start < work_end <= 24:
                raise ValueError(f"项目“{name}”的每日时间必须满足开始 < 结束")
            item = {
                "id": card["id"] or uuid.uuid4().hex[:8],
                "kind": card["kind"].value,
                "frequency": card["frequency"].value,
                "range_type": card["range_type"].value,
                "name": name,
                "amount": amount,
                "enabled": bool(card["enabled"].value),
            }
            if start_time:
                item["start_time"] = start_time
            if end_time:
                item["end_time"] = end_time
            if work_start is not None:
                item["work_start"] = work_start
                item["work_end"] = work_end
            items.append(item)
        if not items:
            raise ValueError("至少需要保留一个收支项目")
        return items

    def save(self, _=None):
        try:
            if not _valid_color(self.font_color.value):
                raise ValueError("字体颜色请填写 #RRGGBB，例如 #d8c3a5")
            items = self._collect_items()
        except (TypeError, ValueError) as error:
            self.app.notify(str(error))
            return
        self.config.data["items"] = items
        display = self.config.data.setdefault("display", {})
        display["theme"] = self.theme.value
        display["font_color"] = self.font_color.value
        display["font_opacity"] = round(float(self.font_opacity.value) / 100, 2)
        display["always_on_top"] = bool(self.always_on_top.value)
        self.config.save()
        self.calculator.rebuild(items)
        self.app.apply_display_preview(
            theme=display["theme"],
            font_color=display["font_color"],
            font_opacity=display["font_opacity"],
            always_on_top=display["always_on_top"],
        )
        self.app.close_secondary()
        self.app.notify(f"已保存 {len(items)} 个项目")

    def cancel(self, _=None):
        self.app.apply_display_preview(**self.original)
        self.app.close_secondary()


class LegacyPillowChartView:
    """Live dashboard for today's accumulated net income."""

    SAMPLE_COUNT = 120
    SCALE = 3
    CHART_SIZE = (800, 250)
    POSITIVE = "#34c759"
    NEGATIVE = "#ff5a52"
    NEUTRAL = "#d1d1d6"
    MUTED = "#8e8e93"
    GRID = "#36363a"
    CARD_BG = "#202023"
    CHART_BG = "#1b1b1e"

    def __init__(self, app: FloatingWindowApp):
        self.app = app
        self.page = app.page
        self.calculator = app.calculator
        now = datetime.now()
        breakdown = self._get_breakdown(now)
        rate = self._get_current_rate(now)
        self.amount = ft.Text("¥ 0.00", size=52, weight=ft.FontWeight.BOLD)
        self.updated = ft.Text("更新时间", size=12, color="#8b8b90")
        self.metric_values = {}
        self.hover_index = None
        self._last_hover_at = 0.0
        self._last_points = []
        self._last_projected = []
        self._last_now = now
        self._base_chart_image = None
        self._base_chart_png = None
        self._base_chart_context = None
        self._font_cache = {}
        metrics = ft.Row(
            [
                self._metric_card("今日收入", "income_total", breakdown["income_total"], self.POSITIVE),
                self._metric_card("今日支出", "expense_total", breakdown["expense_total"], self.NEGATIVE),
                self._metric_card("今日净收益", "net_total", breakdown["net_total"], self._value_color(breakdown["net_total"])),
                self._metric_card("当前每秒净收益", "rate", rate, self._value_color(rate), suffix="/ 秒", precision=4),
            ],
            spacing=10,
        )
        self.chart_image = ft.Image(
            src=self._render(now),
            fit=ft.BoxFit.FILL,
            width=self.CHART_SIZE[0],
            height=self.CHART_SIZE[1],
        )
        self.chart_pointer_layer = ft.GestureDetector(
            content=self.chart_image,
            width=self.CHART_SIZE[0],
            height=self.CHART_SIZE[1],
            mouse_cursor=ft.MouseCursor.PRECISE,
            hover_interval=90,
            on_hover=self._on_chart_hover,
            on_exit=self._on_chart_exit,
        )
        self.container = ft.Container(
            left=8, top=8, width=884, height=594, bgcolor="#111214", padding=28,
            border_radius=18,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Column([
                ft.TextButton(
                    "‹  返回主界面",
                    style=ft.ButtonStyle(
                        color="#aeb4bd",
                        text_style=ft.TextStyle(size=14, font_family=FONT_FAMILY),
                        padding=0,
                    ),
                    on_click=lambda _: self.app.close_secondary(),
                ),
                ft.Column([
                    ft.Text("今日净收益", size=15, color="#a1a1a6"),
                    self.amount,
                    self.updated,
                ], spacing=1),
                metrics,
                ft.Container(
                    expand=True,
                    bgcolor=self.CARD_BG,
                    border_radius=16,
                    padding=12,
                    content=ft.Column([
                        ft.Text("今日净收益走势", size=15, weight=ft.FontWeight.BOLD, color="#e5e5ea"),
                        self.chart_pointer_layer,
                    ], spacing=6, expand=True),
                ),
            ], spacing=10),
        )
        self.page.run_task(self._refresh)

    async def _refresh(self):
        while self.app.secondary_view is self:
            now = datetime.now()
            breakdown = self._get_breakdown(now)
            total = breakdown["net_total"]
            rate = self._get_current_rate(now)
            self.amount.value = f"¥ {total:,.2f}"
            self.amount.color = self._value_color(total)
            self.updated.value = f"更新时间  {now:%H:%M:%S}"
            self._update_metric("income_total", breakdown["income_total"], self.POSITIVE)
            self._update_metric("expense_total", breakdown["expense_total"], self.NEGATIVE)
            self._update_metric("net_total", total, self._value_color(total))
            self._update_metric("rate", rate, self._value_color(rate), suffix="/ 秒", precision=4)
            self.chart_image.src = self._render(now, hover_index=self.hover_index)
            self.page.update()
            await asyncio.sleep(1)

    def _get_breakdown(self, now):
        breakdown = self.calculator.get_daily_breakdown(now) or {}
        return {
            "income_total": float(breakdown.get("income_total", 0.0) or 0.0),
            "expense_total": float(breakdown.get("expense_total", 0.0) or 0.0),
            "net_total": float(breakdown.get("net_total", 0.0) or 0.0),
        }

    def _get_current_rate(self, now):
        rates = self.calculator.get_active_rates(now) or {}
        return float(sum(rates.values()))

    def _metric_card(self, label, key, value, color, suffix="", precision=2):
        text = ft.Text(self._format_money(value, suffix, precision), size=19, weight=ft.FontWeight.BOLD, color=color)
        self.metric_values[key] = text
        return ft.Container(
            expand=True,
            bgcolor=self.CARD_BG,
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=13, vertical=10),
            content=ft.Column([
                ft.Text(label, size=12, color="#8e8e93"),
                text,
            ], spacing=3),
        )

    def _update_metric(self, key, value, color, suffix="", precision=2):
        text = self.metric_values[key]
        text.value = self._format_money(value, suffix, precision)
        text.color = color

    def _format_money(self, value, suffix="", precision=2):
        return f"¥ {value:,.{precision}f}{suffix}"

    def _value_color(self, value):
        if value > 0:
            return self.POSITIVE
        if value < 0:
            return self.NEGATIVE
        return self.NEUTRAL

    def _render(self, now, hover_index=None):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elapsed = max(1.0, (now - midnight).total_seconds())
        points = [
            (
                midnight + timedelta(seconds=elapsed * index / self.SAMPLE_COUNT),
                self.calculator.get_daily_total(midnight + timedelta(seconds=elapsed * index / self.SAMPLE_COUNT)),
            )
            for index in range(self.SAMPLE_COUNT + 1)
        ]
        return self._draw_profit_chart(points, now, hover_index=hover_index)

    def _draw_profit_chart(self, points, now, hover_index=None):
        """使用 3 倍分辨率绘制后缩小，减少曲线与文字锯齿。"""
        width, height = self.CHART_SIZE
        scale = self.SCALE
        image = Image.new("RGB", (width * scale, height * scale), self.CHART_BG)
        draw = ImageDraw.Draw(image)
        self._rounded_rect(draw, (0, 0, width, height), 14, fill=self.CHART_BG)
        if not points:
            self._draw_text(draw, (width / 2, height / 2), "暂无收益数据", 14, self.MUTED, anchor="mm")
            return self._downsample(image)

        left, top, right, bottom = 76, 24, 22, 40
        graph_width = width - left - right
        graph_height = height - top - bottom
        values = [float(value) for _, value in points]
        value_min, value_max = self._value_range(values)
        y_ticks = self._get_chart_ticks(value_min, value_max, 5)

        for tick in y_ticks:
            y = self._project_y(tick, value_min, value_max, top, graph_height)
            draw.line(
                (left * scale, y * scale, (width - right) * scale, y * scale),
                fill=self.GRID,
                width=scale,
            )
            self._draw_text(draw, (left - 10, y), f"{tick:,.2f}", 11, self.MUTED, anchor="rm")

        self._draw_x_axis(draw, now, left, top, graph_width, graph_height)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        projected = [
            (
                left + (sample_time - midnight).total_seconds() / 86400 * graph_width,
                self._project_y(float(value), value_min, value_max, top, graph_height),
            )
            for sample_time, value in points
        ]
        self._last_points = points
        self._last_projected = projected
        self._last_now = now

        color = self._value_color(values[-1])
        smooth_points = self._smooth_curve(projected)
        self._draw_gradient_fill(image, smooth_points, top + graph_height, color)
        self._draw_glowing_line(image, smooth_points, color)
        draw = ImageDraw.Draw(image)
        self._draw_markers(draw, projected, values, color, width, height)
        # 悬停时复用缓存底图，只叠加辅助线和 tooltip。
        self._base_chart_image = image.copy()
        self._base_chart_context = (points, projected, top, top + graph_height, width, height, color)
        self._base_chart_png = self._downsample(self._base_chart_image)
        if hover_index is not None and 0 <= hover_index < len(projected):
            self._draw_hover_overlay(draw, projected[hover_index], points[hover_index], top, top + graph_height, width, height, color)
            return self._downsample(image)
        return self._base_chart_png

    def _smooth_curve(self, points):
        """使用 Catmull-Rom 插值获得更柔和的金融曲线。"""
        if len(points) < 3:
            return points
        result = []
        padded = [points[0], *points, points[-1]]
        for index in range(1, len(padded) - 2):
            p0, p1, p2, p3 = padded[index - 1:index + 3]
            for step in range(8):
                t = step / 8
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                result.append((x, y))
        result.append(points[-1])
        return result

    def _draw_gradient_fill(self, image, points, baseline, color):
        if len(points) < 2:
            return
        scale = self.SCALE
        rgb = self._hex_rgb(color)
        mask = Image.new("L", image.size, 0)
        mask_draw = ImageDraw.Draw(mask)
        polygon = [(round(x * scale), round(y * scale)) for x, y in points]
        polygon.extend([(polygon[-1][0], round(baseline * scale)), (polygon[0][0], round(baseline * scale))])
        mask_draw.polygon(polygon, fill=255)
        gradient = Image.new("RGBA", image.size, (0, 0, 0, 0))
        gradient_draw = ImageDraw.Draw(gradient)
        top = min(y for _, y in points)
        span = max(1.0, baseline - top)
        for y in range(round(top * scale), round(baseline * scale) + 1):
            alpha = round(54 * max(0.0, 1 - (y / scale - top) / span))
            gradient_draw.line((0, y, image.width, y), fill=rgb + (alpha,))
        gradient.putalpha(ImageChops.multiply(gradient.getchannel("A"), mask))
        image.paste(gradient.convert("RGB"), (0, 0), gradient.getchannel("A"))

    def _draw_glowing_line(self, image, points, color):
        if len(points) < 2:
            return
        scale = self.SCALE
        scaled_points = [(round(x * scale), round(y * scale)) for x, y in points]
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow)
        glow_draw.line(scaled_points, fill=self._hex_rgb(color) + (115,), width=8 * scale, joint="curve")
        glow = glow.filter(ImageFilter.GaussianBlur(5 * scale))
        image.paste(glow.convert("RGB"), (0, 0), glow)
        draw = ImageDraw.Draw(image)
        draw.line(scaled_points, fill=color, width=4 * scale, joint="curve")

    def _on_chart_hover(self, event):
        if not self._last_projected:
            return
        now = time.monotonic()
        if now - self._last_hover_at < 0.08:
            return
        self._last_hover_at = now
        x = float(event.local_position.x)
        y = float(event.local_position.y)
        nearest = min(
            range(len(self._last_projected)),
            key=lambda index: abs(self._last_projected[index][0] - x),
        )
        point_x, point_y = self._last_projected[nearest]
        if abs(point_y - y) > 42:
            self._clear_hover()
            return
        if nearest == self.hover_index:
            return
        self.hover_index = nearest
        self.chart_image.src = self._render_hover(nearest)
        self.page.update()

    def _on_chart_exit(self, _event):
        self._clear_hover()

    def _clear_hover(self):
        if self.hover_index is None:
            return
        self.hover_index = None
        if self._base_chart_png is not None:
            self.chart_image.src = self._base_chart_png
        self.page.update()

    def _render_hover(self, hover_index):
        if self._base_chart_image is None or self._base_chart_context is None:
            return self._draw_profit_chart(self._last_points, self._last_now, hover_index=hover_index)
        points, projected, top, bottom, width, height, color = self._base_chart_context
        if not 0 <= hover_index < len(projected):
            return self._base_chart_png
        image = self._base_chart_image.copy()
        draw = ImageDraw.Draw(image)
        self._draw_hover_overlay(draw, projected[hover_index], points[hover_index], top, bottom, width, height, color)
        return self._downsample(image)

    def _draw_hover_overlay(self, draw, point, sample, top, bottom, width, height, color):
        x, y = point
        sample_time, value = sample
        scale = self.SCALE
        draw.line(
            (round(x * scale), round(top * scale), round(x * scale), round(bottom * scale)),
            fill="#66666d",
            width=scale,
        )
        self._draw_glowing_point(draw, x, y, color, radius=6)
        text = f"{sample_time:%H:%M:%S}   ¥ {float(value):,.2f}"
        font = self._font(12, bold=True)
        text_box = draw.textbbox((0, 0), text, font=font)
        box_width = (text_box[2] - text_box[0]) / scale + 22
        box_height = 29
        label_x = _clamp(x + 12, 4, width - box_width - 4)
        label_y = _clamp(y - box_height - 13, 4, height - box_height - 4)
        self._rounded_rect(draw, (label_x, label_y, label_x + box_width, label_y + box_height), 10, fill="#303035", outline="#5a5a62")
        self._draw_text(draw, (label_x + 11, label_y + box_height / 2), text, 12, "#f5f5f7", bold=True, anchor="lm")

    def _draw_x_axis(self, draw, now, left, top, graph_width, graph_height):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        ticks = [(0, "00:00"), (6, "06:00"), (12, "12:00"), (18, "18:00")]
        current_hour = (now - midnight).total_seconds() / 3600
        if all(abs(current_hour - hour) > 0.8 for hour, _ in ticks):
            ticks.append((current_hour, now.strftime("%H:%M")))
        for hour, label in ticks:
            x = left + graph_width * hour / 24
            draw.line(
                (x * self.SCALE, top * self.SCALE, x * self.SCALE, (top + graph_height) * self.SCALE),
                fill="#2c2c30",
                width=self.SCALE,
            )
            anchor = "lm" if hour == 0 else "rm" if hour >= 23 else "mm"
            self._draw_text(draw, (x, top + graph_height + 22), label, 11, self.MUTED, anchor=anchor)

    def _draw_markers(self, draw, projected, values, color, width, height):
        if not projected:
            return
        high_index = max(range(len(values)), key=values.__getitem__)
        low_index = min(range(len(values)), key=values.__getitem__)
        marker_specs = [
            ("最高", high_index, self.POSITIVE),
            ("最低", low_index, self.NEGATIVE),
            ("当前", len(values) - 1, color),
        ]
        occupied = []
        for index, (label, point_index, marker_color) in enumerate(marker_specs):
            x, y = projected[point_index]
            radius = 4 if label != "当前" else 5
            self._draw_glowing_point(draw, x, y, marker_color, radius)
            self._draw_marker_label(draw, x, y, f"{label}  ¥ {values[point_index]:,.2f}", marker_color, width, height, occupied, index)

    def _draw_glowing_point(self, draw, x, y, color, radius=5):
        """用多层半透明圆模拟克制的发光点。"""
        scale = self.SCALE
        rgb = self._hex_rgb(color)
        for extra, alpha in ((8, 26), (5, 42), (2, 72)):
            outer = radius + extra
            draw.ellipse(
                ((x - outer) * scale, (y - outer) * scale, (x + outer) * scale, (y + outer) * scale),
                fill=self._blend_hex(rgb, alpha / 255, self._hex_rgb(self.CHART_BG)),
            )
        draw.ellipse(
            ((x - radius) * scale, (y - radius) * scale, (x + radius) * scale, (y + radius) * scale),
            fill=color,
            outline="#f5f5f7",
            width=scale,
        )

    def _draw_marker_label(self, draw, x, y, text, color, width, height, occupied, index):
        font = self._font(11, bold=True)
        text_box = draw.textbbox((0, 0), text, font=font)
        box_width = (text_box[2] - text_box[0]) / self.SCALE + 18
        box_height = 25
        label_x = _clamp(x - box_width / 2, 4, width - box_width - 4)
        label_y = y - box_height - 12 if index != 1 else y + 11
        label_y = _clamp(label_y, 4, height - box_height - 4)
        box = [label_x, label_y, label_x + box_width, label_y + box_height]
        while any(self._boxes_overlap(box, other) for other in occupied):
            box[1] = _clamp(box[1] + 28, 4, height - box_height - 4)
            box[3] = box[1] + box_height
            if any(self._boxes_overlap(box, other) for other in occupied):
                box[1] = _clamp(box[1] - 56, 4, height - box_height - 4)
                box[3] = box[1] + box_height
                break
        occupied.append(box)
        self._rounded_rect(draw, tuple(box), 10, fill="#2b2b2f", outline="#45454a")
        self._draw_text(draw, (box[0] + 9, box[1] + box_height / 2), text, 11, color, bold=True, anchor="lm")

    def _value_range(self, values):
        value_min = min(values + [0.0])
        value_max = max(values + [0.0])
        span = value_max - value_min
        if span < 0.01:
            padding = max(abs(value_max) * 0.12, 1.0)
        else:
            padding = span * 0.12
        return value_min - padding, value_max + padding

    def _get_chart_ticks(self, value_min, value_max, count):
        step = (value_max - value_min) / max(1, count - 1)
        return [value_max - step * index for index in range(count)]

    def _project_y(self, value, value_min, value_max, top, graph_height):
        return top + graph_height * (value_max - value) / (value_max - value_min)

    def _rounded_rect(self, draw, box, radius, fill, outline=None):
        scaled = tuple(round(value * self.SCALE) for value in box)
        draw.rounded_rectangle(
            scaled,
            radius=radius * self.SCALE,
            fill=fill,
            outline=outline,
            width=self.SCALE if outline else 1,
        )

    def _draw_text(self, draw, xy, text, size, color, bold=False, anchor=None):
        draw.text(
            (round(xy[0] * self.SCALE), round(xy[1] * self.SCALE)),
            text,
            fill=color,
            font=self._font(size, bold),
            anchor=anchor,
        )

    def _font(self, size, bold=False):
        cache_key = (size, bold)
        if cache_key in self._font_cache:
            return self._font_cache[cache_key]
        candidates = [
            r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
        for path in candidates:
            try:
                font = ImageFont.truetype(path, size * self.SCALE)
                self._font_cache[cache_key] = font
                return font
            except OSError:
                continue
        font = ImageFont.load_default()
        self._font_cache[cache_key] = font
        return font

    def _hex_rgb(self, color):
        color = color.lstrip("#")
        return tuple(int(color[index:index + 2], 16) for index in (0, 2, 4))

    def _blend_hex(self, foreground, opacity, background):
        mixed = tuple(round(foreground[index] * opacity + background[index] * (1 - opacity)) for index in range(3))
        return f"#{mixed[0]:02x}{mixed[1]:02x}{mixed[2]:02x}"

    def _boxes_overlap(self, first, second):
        return not (
            first[2] <= second[0] or first[0] >= second[2]
            or first[3] <= second[1] or first[1] >= second[3]
        )

    def _downsample(self, image):
        image = image.resize(self.CHART_SIZE, Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()


class NativeChartView:
    """Native Flet chart dashboard for today's accumulated net income."""

    SAMPLE_COUNT = 120
    POSITIVE = "#34c759"
    NEGATIVE = "#ff5a52"
    NEUTRAL = "#d1d1d6"
    MUTED = "#8e8e93"
    GRID = "#36363a"
    CARD_BG = "#202023"
    CHART_BG = "#1b1b1e"

    def __init__(self, app: FloatingWindowApp):
        self.app = app
        self.page = app.page
        self.calculator = app.calculator
        now = datetime.now()
        breakdown = self._get_breakdown(now)
        rate = self._get_current_rate(now)
        self.amount = ft.Text("¥ 0.00", size=52, weight=ft.FontWeight.BOLD)
        self.updated = ft.Text("更新时间", size=12, color="#8b8b90")
        self.metric_values = {}
        self.chart = self._build_chart(now)
        metrics = ft.Row(
            [
                self._metric_card("今日收入", "income_total", breakdown["income_total"], self.POSITIVE),
                self._metric_card("今日支出", "expense_total", breakdown["expense_total"], self.NEGATIVE),
                self._metric_card("今日净收益", "net_total", breakdown["net_total"], self._value_color(breakdown["net_total"])),
                self._metric_card("当前每秒净收益", "rate", rate, self._value_color(rate), suffix="/ 秒", precision=4),
            ],
            spacing=10,
        )
        self.container = ft.Container(
            left=8,
            top=8,
            width=884,
            height=594,
            bgcolor="#111214",
            padding=28,
            border_radius=18,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Column(
                [
                    ft.TextButton(
                        "‹  返回主界面",
                        style=ft.ButtonStyle(
                            color="#aeb4bd",
                            text_style=ft.TextStyle(size=14, font_family=FONT_FAMILY),
                            padding=0,
                        ),
                        on_click=lambda _: self.app.close_secondary(),
                    ),
                    ft.Column(
                        [
                            ft.Text("今日净收益", size=15, color="#a1a1a6"),
                            self.amount,
                            self.updated,
                        ],
                        spacing=1,
                    ),
                    metrics,
                    ft.Container(
                        expand=True,
                        bgcolor=self.CARD_BG,
                        border_radius=16,
                        padding=12,
                        content=ft.Column(
                            [
                                ft.Text("今日净收益走势", size=15, weight=ft.FontWeight.BOLD, color="#e5e5ea"),
                                self.chart,
                            ],
                            spacing=6,
                            expand=True,
                        ),
                    ),
                ],
                spacing=10,
            ),
        )
        self.page.run_task(self._refresh)

    async def _refresh(self):
        while self.app.secondary_view is self:
            now = datetime.now()
            breakdown = self._get_breakdown(now)
            total = breakdown["net_total"]
            rate = self._get_current_rate(now)
            self.amount.value = f"¥ {total:,.2f}"
            self.amount.color = self._value_color(total)
            self.updated.value = f"更新时间  {now:%H:%M:%S}"
            self._update_metric("income_total", breakdown["income_total"], self.POSITIVE)
            self._update_metric("expense_total", breakdown["expense_total"], self.NEGATIVE)
            self._update_metric("net_total", total, self._value_color(total))
            self._update_metric("rate", rate, self._value_color(rate), suffix="/ 秒", precision=4)
            self._update_chart(now)
            self.page.update()
            await asyncio.sleep(1)

    def _get_breakdown(self, now):
        breakdown = self.calculator.get_daily_breakdown(now) or {}
        return {
            "income_total": float(breakdown.get("income_total", 0.0) or 0.0),
            "expense_total": float(breakdown.get("expense_total", 0.0) or 0.0),
            "net_total": float(breakdown.get("net_total", 0.0) or 0.0),
        }

    def _get_current_rate(self, now):
        rates = self.calculator.get_current_rates(now) or {}
        return float(sum(rates.values()))

    def _metric_card(self, label, key, value, color, suffix="", precision=2):
        text = ft.Text(self._format_money(value, suffix, precision), size=19, weight=ft.FontWeight.BOLD, color=color)
        self.metric_values[key] = text
        return ft.Container(
            expand=True,
            bgcolor=self.CARD_BG,
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=13, vertical=10),
            content=ft.Column(
                [
                    ft.Text(label, size=12, color=self.MUTED),
                    text,
                ],
                spacing=3,
            ),
        )

    def _update_metric(self, key, value, color, suffix="", precision=2):
        text = self.metric_values[key]
        text.value = self._format_money(value, suffix, precision)
        text.color = color

    def _format_money(self, value, suffix="", precision=2):
        return f"¥ {value:,.{precision}f}{suffix}"

    def _value_color(self, value):
        if value > 0:
            return self.POSITIVE
        if value < 0:
            return self.NEGATIVE
        return self.NEUTRAL

    def _chart_points(self, now):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elapsed = max(1.0, (now - midnight).total_seconds())
        return [
            (
                midnight + timedelta(seconds=elapsed * index / self.SAMPLE_COUNT),
                self.calculator.get_daily_total(midnight + timedelta(seconds=elapsed * index / self.SAMPLE_COUNT)),
            )
            for index in range(self.SAMPLE_COUNT + 1)
        ]

    def _build_chart(self, now):
        points = self._chart_points(now)
        min_y, max_y = self._value_range([float(value) for _, value in points])
        return fch.LineChart(
            data_series=self._build_series(points),
            min_x=0,
            max_x=24,
            min_y=min_y,
            max_y=max_y,
            height=248,
            interactive=True,
            animation=280,
            bgcolor=self.CHART_BG,
            border=ft.Border.all(1, "#2d2d32"),
            horizontal_grid_lines=self._grid_lines(min_y, max_y),
            vertical_grid_lines=fch.ChartGridLines(interval=6, color="#2c2c30", width=1),
            left_axis=self._left_axis(min_y, max_y),
            bottom_axis=self._bottom_axis(now),
            right_axis=fch.ChartAxis(show_labels=False),
            top_axis=fch.ChartAxis(show_labels=False),
            tooltip=fch.LineChartTooltip(
                bgcolor="#303035",
                border_radius=10,
                border_side=ft.BorderSide(1, "#5a5a62"),
                fit_inside_horizontally=True,
                fit_inside_vertically=True,
                max_width=150,
            ),
        )

    def _update_chart(self, now):
        points = self._chart_points(now)
        min_y, max_y = self._value_range([float(value) for _, value in points])
        self.chart.data_series = self._build_series(points)
        self.chart.min_y = min_y
        self.chart.max_y = max_y
        self.chart.horizontal_grid_lines = self._grid_lines(min_y, max_y)
        self.chart.left_axis = self._left_axis(min_y, max_y)
        self.chart.bottom_axis = self._bottom_axis(now)

    def _build_series(self, points):
        values = [float(value) for _, value in points]
        color = self._value_color(values[-1]) if values else self.NEUTRAL
        highlighted = set()
        if values:
            highlighted.update((values.index(max(values)), values.index(min(values)), len(values) - 1))
        data_points = []
        for index, (sample_time, value) in enumerate(points):
            value = float(value)
            is_highlighted = index in highlighted
            data_points.append(
                fch.LineChartDataPoint(
                    x=self._hour_value(sample_time),
                    y=value,
                    point=(
                        fch.ChartCirclePoint(
                            color=color,
                            radius=5 if index == len(points) - 1 else 4,
                            stroke_color="#f5f5f7",
                            stroke_width=1,
                        )
                        if is_highlighted
                        else False
                    ),
                    tooltip=fch.LineChartDataPointTooltip(
                        text=f"{sample_time:%H:%M:%S}\n¥ {value:,.2f}",
                        text_style=ft.TextStyle(size=12, color="#f5f5f7", font_family=FONT_FAMILY),
                    ),
                )
            )
        return [
            fch.LineChartData(
                points=data_points,
                color=color,
                curved=True,
                curve_smoothness=0.24,
                prevent_curve_over_shooting=True,
                rounded_stroke_cap=True,
                rounded_stroke_join=True,
                stroke_width=3.5,
                point=False,
                selected_point=fch.ChartCirclePoint(
                    color=color,
                    radius=6,
                    stroke_color="#f5f5f7",
                    stroke_width=1,
                ),
                selected_below_line=fch.ChartPointLine(color="#66666d", width=1),
                below_line_gradient=ft.LinearGradient(
                    begin=ft.Alignment.TOP_CENTER,
                    end=ft.Alignment.BOTTOM_CENTER,
                    colors=[
                        ft.Colors.with_opacity(0.24, color),
                        ft.Colors.with_opacity(0.01, color),
                    ],
                ),
                shadow=ft.BoxShadow(
                    blur_radius=10,
                    spread_radius=1,
                    color=ft.Colors.with_opacity(0.28, color),
                ),
            )
        ]

    def _hour_value(self, sample_time):
        return sample_time.hour + sample_time.minute / 60 + sample_time.second / 3600

    def _value_range(self, values):
        value_min = min(values + [0.0])
        value_max = max(values + [0.0])
        span = value_max - value_min
        padding = max(abs(value_max) * 0.12, 1.0) if span < 0.01 else span * 0.12
        return value_min - padding, value_max + padding

    def _ticks(self, value_min, value_max, count=5):
        step = (value_max - value_min) / max(1, count - 1)
        return [value_min + step * index for index in range(count)]

    def _grid_lines(self, value_min, value_max):
        interval = max((value_max - value_min) / 4, 0.01)
        return fch.ChartGridLines(interval=interval, color=self.GRID, width=1)

    def _left_axis(self, value_min, value_max):
        return fch.ChartAxis(
            label_size=66,
            labels=[
                fch.ChartAxisLabel(
                    value=tick,
                    label=ft.Text(f"{tick:,.2f}", size=11, color=self.MUTED, font_family=FONT_FAMILY),
                )
                for tick in self._ticks(value_min, value_max)
            ],
        )

    def _bottom_axis(self, now):
        current_hour = self._hour_value(now)
        ticks = [(0, "00:00"), (6, "06:00"), (12, "12:00"), (18, "18:00")]
        if all(abs(current_hour - hour) > 0.8 for hour, _ in ticks):
            ticks.append((current_hour, now.strftime("%H:%M")))
        return fch.ChartAxis(
            label_size=24,
            labels=[
                fch.ChartAxisLabel(
                    value=hour,
                    label=ft.Text(label, size=11, color=self.MUTED, font_family=FONT_FAMILY),
                )
                for hour, label in ticks
            ],
        )


ChartView = NativeChartView if fch is not None else LegacyPillowChartView
