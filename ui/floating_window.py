"""Main floating window - always on top, compact, draggable."""

from datetime import datetime
import ctypes
import os
import time
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFilter, ImageTk


TRANSPARENT_COLOR = "#010203"
STATUS_TEXT_COLOR = "#9AA8B8"
STATUS_DOT_COLOR = "#7FAFC8"
DEFAULT_VALUE_COLOR = "#d8c3a5"

# ── Theme System ──────────────────────────────────────────────────────
THEMES = {
    "apple": {
        "panel": "#1c1c1e",
        "border": "#48484a",
        "value": DEFAULT_VALUE_COLOR,
        "title": "#aeaeb2",
        "accent": "#30d158",
        "btn_fg": "#8e8e93",
        "btn_hover": "#3a3a3c",
        "btn_close_hover": "#ff453a",
        "btn_close_fg": "#ffffff",
        "topmost_active": "#0a84ff",
    },
    "dark": {
        "panel": "#1c1c1e",
        "border": "#38383a",
        "value": "#f5f5f7",
        "title": "#98989d",
        "accent": "#30d158",
        "btn_fg": "#98989d",
        "btn_hover": "#3a3a3c",
        "btn_close_hover": "#ff453a",
        "btn_close_fg": "#ffffff",
        "topmost_active": "#0a84ff",
    },
    "light": {
        "panel": "#f2f2f7",
        "border": "#c7c7cc",
        "value": "#1c1c1e",
        "title": "#636366",
        "accent": "#34c759",
        "btn_fg": "#8e8e93",
        "btn_hover": "#d1d1d6",
        "btn_close_hover": "#ff3b30",
        "btn_close_fg": "#ffffff",
        "topmost_active": "#007aff",
    },
    "blue": {
        "panel": "#1c2533",
        "border": "#2d4a6f",
        "value": "#e8f0fe",
        "title": "#7bafd4",
        "accent": "#4fc3f7",
        "btn_fg": "#7bafd4",
        "btn_hover": "#2d4a6f",
        "btn_close_hover": "#ff5252",
        "btn_close_fg": "#ffffff",
        "topmost_active": "#4fc3f7",
    },
    "warm": {
        "panel": "#2c2220",
        "border": "#4a3632",
        "value": "#f5e6d3",
        "title": "#b89a85",
        "accent": "#ff9800",
        "btn_fg": "#b89a85",
        "btn_hover": "#4a3632",
        "btn_close_hover": "#ff5252",
        "btn_close_fg": "#ffffff",
        "topmost_active": "#ff9800",
    },
}

DEFAULT_THEME = "apple"

PANEL_COLOR = THEMES[DEFAULT_THEME]["panel"]
BORDER_COLOR = THEMES[DEFAULT_THEME]["border"]
VALUE_COLOR = THEMES[DEFAULT_THEME]["value"]
TITLE_COLOR = THEMES[DEFAULT_THEME]["title"]
ACCENT_COLOR = THEMES[DEFAULT_THEME]["accent"]
BTN_FG = THEMES[DEFAULT_THEME]["btn_fg"]
BTN_HOVER = THEMES[DEFAULT_THEME]["btn_hover"]
BTN_CLOSE_HOVER = THEMES[DEFAULT_THEME]["btn_close_hover"]
BTN_CLOSE_FG = THEMES[DEFAULT_THEME]["btn_close_fg"]

TOPMOST_SVG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icon", "置顶.svg")
MONEY_BAG_SVG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icon", "金钱袋.svg")
CHART_SVG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icon", "今日净收益走势.svg")

DEFAULT_WIDTH = 340
MIN_WIDTH = 280
MAX_WIDTH = 900
DEFAULT_HEIGHT = 86
MIN_HEIGHT = 72
MAX_HEIGHT = 900

SHADOW_SIZE = 12
SHADOW_BLUR = 8
WINDOW_RADIUS = 14


class FloatingWindow(tk.Toplevel):
    def __init__(self, master, calculator, config_manager):
        super().__init__(master)
        self.calculator = calculator
        self.config = config_manager
        self._bg_window = tk.Toplevel(master)

        self._drag_x = 0
        self._drag_y = 0
        self._drag_active = False
        self._resize_active = False
        self._bg_draw_job = None
        self._last_bg_size = None
        self._rounded_size = None
        self._last_auto_fit_at = 0.0
        self._resize_x = 0
        self._resize_y = 0
        self._resize_width = DEFAULT_WIDTH
        self._resize_height = DEFAULT_HEIGHT
        self._window_x = None
        self._window_y = None
        self._displayed_value = 0.0
        self._minimized = False
        self._prev_geometry = None
        self._layout_ready = False
        self._settings_dialog = None
        self._topmost_icon_on = None
        self._topmost_icon_off = None
        self._money_bag_icon = None
        self._chart_icon = None
        self._chart_window = None
        self._overview_open = False
        self._income_details_open = False
        self._expense_details_open = False
        self._detail_rows = {}
        self._theme_colors = {}

        display = self.config.get_display()
        self._theme_name = display.get("theme", DEFAULT_THEME)
        self._background_opacity = 1.0
        self._font_opacity = self._clamp_float(display.get("font_opacity", 1.0), 0.0, 1.0)
        self._font_color = display.get("font_color", VALUE_COLOR)
        self._always_on_top = bool(display.get("always_on_top", True))
        self._manual_width = bool(display.get("manual_width", False))
        self._manual_height = bool(display.get("manual_height", False))
        self._window_width = self._clamp_width(display.get("window_width") or DEFAULT_WIDTH)
        self._window_height = self._clamp_height(display.get("window_height") or DEFAULT_HEIGHT)
        self._expanded_height = self._window_height

        self._setup_windows()
        self._apply_theme(self._theme_name, save=False)
        self._build_background()
        self._build_ui()
        self._restore_position()
        self._apply_display_settings(save=False)
        self.set_always_on_top(self._always_on_top, save=False)
        self._tick()
        self.after(80, self._finish_initial_layout)

    def _setup_windows(self):
        for window in (self._bg_window, self):
            window.overrideredirect(True)
            window.attributes("-topmost", self._always_on_top)
            window.resizable(False, False)

        self._bg_window.configure(bg=TRANSPARENT_COLOR)
        self.configure(bg=PANEL_COLOR)
        try:
            self._bg_window.attributes("-transparentcolor", TRANSPARENT_COLOR)
        except tk.TclError:
            pass

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(0, self._make_background_click_through)

    def _make_background_click_through(self):
        try:
            hwnd = self._bg_window.winfo_id()
            hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
            get_style = ctypes.windll.user32.GetWindowLongPtrW
            set_style = ctypes.windll.user32.SetWindowLongPtrW
            get_style.argtypes = [ctypes.c_void_p, ctypes.c_int]
            get_style.restype = ctypes.c_longlong
            set_style.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong]
            set_style.restype = ctypes.c_longlong
            exstyle_index = -20
            ws_ex_transparent = 0x00000020
            ws_ex_layered = 0x00080000
            style = get_style(hwnd, exstyle_index)
            set_style(hwnd, exstyle_index, style | ws_ex_transparent | ws_ex_layered)
            flags = 0x0001 | 0x0002 | 0x0010 | 0x0020 | 0x0040
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)
        except Exception:
            pass

    def _stack_windows(self):
        try:
            hwnd_bg = ctypes.windll.user32.GetAncestor(self._bg_window.winfo_id(), 2) or self._bg_window.winfo_id()
            hwnd_fg = ctypes.windll.user32.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            flags = 0x0001 | 0x0002 | 0x0010 | 0x0040  # NOSIZE | NOMOVE | NOACTIVATE | SHOWWINDOW
            z_order = -1 if self._always_on_top else -2
            ctypes.windll.user32.SetWindowPos(hwnd_bg, z_order, 0, 0, 0, 0, flags)
            ctypes.windll.user32.SetWindowPos(hwnd_fg, z_order, 0, 0, 0, 0, flags)
        except Exception:
            pass

    def _build_background(self):
        self._bg_canvas = tk.Canvas(
            self._bg_window,
            bg=TRANSPARENT_COLOR,
            highlightthickness=0,
            bd=0,
        )
        self._bg_canvas.pack(fill=tk.BOTH, expand=True)
        self._bg_photo = None
        self._bg_window.bind("<Configure>", self._on_bg_resize)
        self.after(10, self._draw_bg)

    def _on_bg_resize(self, _event=None):
        if self._bg_draw_job is not None:
            self.after_cancel(self._bg_draw_job)
        self._bg_draw_job = self.after(35, self._draw_bg)

    def _draw_bg(self, force=False):
        self._bg_draw_job = None
        if not hasattr(self, "_bg_canvas") or not self._bg_canvas.winfo_exists():
            return
        w = self._bg_canvas.winfo_width()
        h = self._bg_canvas.winfo_height()
        if w < 10 or h < 10:
            return
        if not force and self._last_bg_size == (w, h):
            return
        self._last_bg_size = (w, h)

        pad = SHADOW_SIZE
        r = WINDOW_RADIUS
        scale = 2

        # Canvas includes shadow padding on all sides
        sw, sh = w * scale, h * scale
        sr = r * scale
        sp = pad * scale  # shadow padding in scaled coords

        fill_rgb = self._hex_to_rgb(PANEL_COLOR)
        border_rgb = self._hex_to_rgb(BORDER_COLOR)

        # Step 1: draw shadow (blurred dark rounded rect behind panel)
        shadow_img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow_img)
        sd.rounded_rectangle(
            [sp, sp, sw - sp, sh - sp],
            radius=sr,
            fill=(0, 0, 0, 120),
        )
        shadow_img = shadow_img.filter(ImageFilter.GaussianBlur(radius=SHADOW_BLUR * scale))

        # Step 2: draw panel (rounded rect on top of shadow)
        panel_img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        pd = ImageDraw.Draw(panel_img)
        pd.rounded_rectangle(
            [sp, sp, sw - sp - 1, sh - sp - 1],
            radius=sr,
            fill=fill_rgb + (255,),
            outline=border_rgb + (100,),
            width=scale,
        )

        # Step 3: composite shadow + panel onto transparent base
        combined = Image.alpha_composite(shadow_img, panel_img)
        resized = combined.resize((w, h), Image.LANCZOS)

        base = Image.new("RGB", (w, h), self._hex_to_rgb(TRANSPARENT_COLOR))
        base.paste(resized, (0, 0), resized)

        self._bg_photo = ImageTk.PhotoImage(base)
        self._bg_canvas.delete("all")
        self._bg_canvas.create_image(0, 0, image=self._bg_photo, anchor="nw")

    def _build_ui(self):
        # Make entire foreground window draggable
        self._bind_drag(self)
        self._main_frame = tk.Frame(self, bg=PANEL_COLOR, bd=0, highlightthickness=0)
        self._main_frame.pack(fill=tk.BOTH, expand=True)
        self._bind_drag(self._main_frame)

        right_controls = tk.Frame(self._main_frame, bg=PANEL_COLOR)
        right_controls.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 6), pady=(6, 5))
        right_top_controls = tk.Frame(right_controls, bg=PANEL_COLOR)
        right_top_controls.pack(side=tk.TOP, anchor="ne")
        right_bottom_controls = tk.Frame(right_controls, bg=PANEL_COLOR)
        right_bottom_controls.pack(side=tk.BOTTOM, anchor="se", pady=(4, 0))

        self._load_topmost_icons()
        self._btn_topmost = self._make_button(
            right_top_controls,
            "",
            self._toggle_always_on_top,
            image=self._topmost_icon_on,
        )
        self._btn_minimize = self._make_button(right_top_controls, "−", self._minimize)
        self._btn_close = self._make_button(
            right_top_controls,
            "×",
            self._on_close,
            hover_bg=BTN_CLOSE_HOVER,
            hover_fg=BTN_CLOSE_FG,
        )
        self._btn_topmost.pack(side=tk.LEFT, padx=1)
        self._btn_minimize.pack(side=tk.LEFT, padx=1)
        self._btn_close.pack(side=tk.LEFT, padx=1)

        self._load_money_bag_icon()
        self._load_chart_icon()
        self._btn_settings = self._make_button(right_bottom_controls, "⚙", self._open_settings)
        self._btn_settings.pack(side=tk.LEFT, padx=1)
        if self._chart_icon is not None:
            self._btn_chart = tk.Label(
                right_bottom_controls,
                image=self._chart_icon,
                bg=PANEL_COLOR,
                fg=BTN_FG,
                cursor="hand2",
                padx=2,
            )
            self._btn_chart.pack(side=tk.LEFT, padx=1)
            self._btn_chart.bind("<Button-1>", lambda _event: self._open_chart())
            self._btn_chart.bind("<Enter>", lambda _event: self._btn_chart.configure(bg=BTN_HOVER))
            self._btn_chart.bind("<Leave>", lambda _event: self._btn_chart.configure(bg=PANEL_COLOR))

        self._resize_handle = tk.Canvas(
            right_bottom_controls,
            width=20, height=20,
            bg=PANEL_COLOR,
            highlightthickness=0, bd=0,
            cursor="size_nw_se",
        )
        self._draw_resize_handle()
        self._resize_handle.pack(side=tk.LEFT, padx=1)
        self._resize_handle.bind("<Button-1>", self._on_resize_start)
        self._resize_handle.bind("<B1-Motion>", self._on_resize_move)
        self._resize_handle.bind("<ButtonRelease-1>", self._on_resize_end)
        self._resize_handle.bind("<Double-Button-1>", self._reset_auto_size)

        content = tk.Frame(self._main_frame, bg=PANEL_COLOR)
        content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(18, 10), pady=12)
        self._bind_drag(content)

        top_row = tk.Frame(content, bg=PANEL_COLOR)
        top_row.pack(fill=tk.X)
        self._bind_drag(top_row)

        self._label = tk.Label(
            top_row,
            text="今日收益",
            font=("Microsoft YaHei UI", 10, "bold"),
            bg=PANEL_COLOR,
        )
        self._label.pack(side=tk.LEFT)
        self._bind_drag(self._label)

        self._status_dot = tk.Label(
            top_row,
            text="●",
            font=("Microsoft YaHei UI", 8),
            fg=STATUS_DOT_COLOR,
            bg=PANEL_COLOR,
        )
        self._status_dot.pack(side=tk.LEFT, padx=(10, 3))
        self._bind_drag(self._status_dot)

        self._status = tk.Label(
            top_row,
            text="实时",
            font=("Microsoft YaHei UI", 8),
            fg=STATUS_TEXT_COLOR,
            bg=PANEL_COLOR,
        )
        self._status.pack(side=tk.LEFT)
        self._bind_drag(self._status)

        self._value_label = tk.Label(
            content,
            text="¥ 0.00",
            font=("Segoe UI", 22, "bold"),
            bg=PANEL_COLOR,
            anchor="w",
        )
        self._value_label.pack(fill=tk.X, expand=True, pady=(2, 0))
        self._bind_drag(self._value_label)

        self._overview_toggle = tk.Label(
            content,
            text="⌄",
            font=("Segoe UI Symbol", 11, "bold"),
            fg=BTN_FG,
            bg=PANEL_COLOR,
            cursor="hand2",
            anchor="center",
        )
        self._overview_toggle.pack(fill=tk.X, pady=(0, 0))
        self._overview_toggle.bind("<Button-1>", lambda _event: self._toggle_overview())

        self._collapsed_hint = tk.Label(
            content,
            text="＋ 展开",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=VALUE_COLOR,
            bg=PANEL_COLOR,
            cursor="hand2",
            anchor="center",
        )
        self._collapsed_hint.bind("<Button-1>", lambda _event: self._minimize())

        self._overview_frame = tk.Frame(content, bg=PANEL_COLOR)
        self._income_summary = self._make_summary_row(
            self._overview_frame,
            "收入截至目前",
            self._toggle_income_details,
        )
        self._income_details_frame = tk.Frame(self._overview_frame, bg=PANEL_COLOR)
        self._expense_summary = self._make_summary_row(
            self._overview_frame,
            "支出截至目前",
            self._toggle_expense_details,
        )
        self._expense_details_frame = tk.Frame(self._overview_frame, bg=PANEL_COLOR)

    def _bind_drag(self, widget):
        widget.bind("<Button-1>", self._on_drag_start)

    def _make_button(self, parent, text, command, hover_bg=BTN_HOVER, hover_fg="#ffffff", width=2, image=None):
        options = {
            "text": text,
            "image": image,
            "font": ("Segoe UI Symbol", 12),
            "fg": BTN_FG,
            "bg": PANEL_COLOR,
            "cursor": "hand2",
            "padx": 2,
            "pady": 1,
        }
        if image is None:
            options.update({"width": width, "height": 1})
        btn = tk.Label(parent, **options)
        btn.bind("<Button-1>", lambda _event, cmd=command: self._run_button_command(cmd))
        btn.bind("<Enter>", lambda _event, b=btn: b.configure(bg=hover_bg, fg=hover_fg))
        btn.bind("<Leave>", lambda _event, b=btn: b.configure(bg=PANEL_COLOR, fg=BTN_FG))
        return btn

    def _run_button_command(self, command):
        command()
        return "break"

    def _make_opacity_slider(self, parent):
        slider = tk.Canvas(
            parent,
            width=42,
            height=14,
            bg=PANEL_COLOR,
            highlightthickness=0,
            bd=0,
            cursor="sb_h_double_arrow",
        )
        slider.bind("<Button-1>", self._on_opacity_slider)
        slider.bind("<B1-Motion>", self._on_opacity_slider)
        return slider

    def _make_summary_row(self, parent, title, command):
        row = tk.Frame(parent, bg=PANEL_COLOR)
        row.pack(fill=tk.X, pady=(3, 0))
        label = tk.Label(
            row,
            text=title,
            font=("Microsoft YaHei UI", 9, "bold"),
            fg=TITLE_COLOR,
            bg=PANEL_COLOR,
            anchor="w",
        )
        label.pack(side=tk.LEFT)
        amount = tk.Label(
            row,
            text="¥ 0.00",
            font=("Segoe UI", 10, "bold"),
            fg=VALUE_COLOR,
            bg=PANEL_COLOR,
            anchor="e",
        )
        amount.pack(side=tk.RIGHT)
        button = tk.Label(
            row,
            text="展开",
            font=("Microsoft YaHei UI", 8),
            fg=BTN_FG,
            bg=PANEL_COLOR,
            cursor="hand2",
            padx=6,
        )
        button.pack(side=tk.RIGHT, padx=(0, 8))
        button.bind("<Button-1>", lambda _event: command())
        return {"row": row, "label": label, "amount": amount, "button": button}

    def _toggle_overview(self):
        if self._minimized:
            self._minimized = False
            self._btn_minimize.configure(text="−")
        self._overview_open = not self._overview_open
        if self._overview_open:
            self._overview_toggle.configure(text="⌃")
            self._overview_frame.pack(fill=tk.X, pady=(3, 0))
        else:
            self._overview_toggle.configure(text="⌄")
            self._income_details_open = False
            self._expense_details_open = False
            self._income_details_frame.pack_forget()
            self._expense_details_frame.pack_forget()
            self._overview_frame.pack_forget()
            self._income_summary["button"].configure(text="展开")
            self._expense_summary["button"].configure(text="展开")
        self._fit_height_to_content()

    def _toggle_income_details(self):
        self._income_details_open = not self._income_details_open
        self._income_summary["button"].configure(text="收起" if self._income_details_open else "展开")
        if self._income_details_open:
            self._income_details_frame.pack(fill=tk.X, padx=(8, 0), pady=(2, 0), after=self._income_summary["row"])
        else:
            self._income_details_frame.pack_forget()
        self._fit_height_to_content()

    def _toggle_expense_details(self):
        self._expense_details_open = not self._expense_details_open
        self._expense_summary["button"].configure(text="收起" if self._expense_details_open else "展开")
        if self._expense_details_open:
            self._expense_details_frame.pack(fill=tk.X, padx=(8, 0), pady=(2, 0), after=self._expense_summary["row"])
        else:
            self._expense_details_frame.pack_forget()
        self._fit_height_to_content()

    def _fit_height_to_content(self):
        if not self._layout_ready:
            return
        self.update_idletasks()
        target = self._main_frame.winfo_reqheight() + 2
        self._apply_size(height=target)

    def _render_detail_items(self, frame, items):
        key = str(frame)
        signature = tuple((item["id"], item["name"]) for item in items)
        cached = self._detail_rows.get(key)
        if cached and cached["signature"] == signature:
            for amount_label, item in zip(cached["amount_labels"], items):
                amount_label.configure(text=f"¥ {item['amount']:,.2f}")
            return False

        for child in frame.winfo_children():
            child.destroy()
        amount_labels = []
        if not items:
            tk.Label(
                frame,
                text="暂无明细",
                font=("Microsoft YaHei UI", 8),
                fg=BTN_FG,
                bg=PANEL_COLOR,
                anchor="w",
            ).pack(fill=tk.X)
            self._detail_rows[key] = {"signature": signature, "amount_labels": amount_labels}
            return True
        for item in items:
            row = tk.Frame(frame, bg=PANEL_COLOR)
            row.pack(fill=tk.X)
            tk.Label(
                row,
                text=item["name"],
                font=("Microsoft YaHei UI", 8),
                fg=TITLE_COLOR,
                bg=PANEL_COLOR,
                anchor="w",
            ).pack(side=tk.LEFT)
            amount_label = tk.Label(
                row,
                text=f"¥ {item['amount']:,.2f}",
                font=("Segoe UI", 8),
                fg=VALUE_COLOR,
                bg=PANEL_COLOR,
                anchor="e",
            )
            amount_label.pack(side=tk.RIGHT)
            amount_labels.append(amount_label)
        self._detail_rows[key] = {"signature": signature, "amount_labels": amount_labels}
        return True

    def _draw_resize_handle(self):
        if not hasattr(self, "_resize_handle"):
            return
        c = self._resize_handle
        c.delete("all")
        w, h = 20, 20
        dot_color = BORDER_COLOR
        r = 2
        positions = [(14, 14), (10, 14), (14, 10), (10, 10), (6, 14), (14, 6)]
        for x, y in positions:
            c.create_oval(x - r, y - r, x + r, y + r, fill=dot_color, outline="")

    def _draw_opacity_slider(self):
        if not hasattr(self, "_opacity_slider"):
            return
        slider = self._opacity_slider
        slider.delete("all")
        width = int(slider.cget("width"))
        height = int(slider.cget("height"))
        track_y = height // 2
        left = 5
        right = width - 5
        slider.create_line(left, track_y, right, track_y, fill="#7d8fa3", width=2)
        pct = (self._background_opacity - 0.05) / 0.95
        knob_x = left + max(0, min(1, pct)) * (right - left)
        slider.create_oval(knob_x - 4, track_y - 4, knob_x + 4, track_y + 4, fill="#d8c3a5", outline="")

    def _on_opacity_slider(self, event):
        width = int(self._opacity_slider.cget("width"))
        left = 5
        right = width - 5
        pct = (event.x - left) / (right - left)
        opacity = 0.05 + max(0, min(1, pct)) * 0.95
        self._set_background_opacity(opacity)

    def _load_topmost_icons(self):
        """Create a small Tk icon based on the provided pin SVG asset."""
        if not os.path.exists(TOPMOST_SVG_PATH):
            return
        self._topmost_icon_on = self._make_pin_icon("#d8c3a5")
        self._topmost_icon_off = self._make_pin_icon("#b5bec8")

    def _load_money_bag_icon(self):
        if not os.path.exists(MONEY_BAG_SVG_PATH):
            return
        image = Image.new("RGBA", (18, 18), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        color = DEFAULT_VALUE_COLOR
        draw.rounded_rectangle((5, 2, 13, 5), radius=2, fill=color)
        draw.rounded_rectangle((3, 5, 15, 16), radius=4, fill=color)
        draw.line((6, 9, 12, 9), fill=PANEL_COLOR, width=1)
        draw.line((9, 7, 9, 14), fill=PANEL_COLOR, width=1)
        draw.line((6, 12, 12, 12), fill=PANEL_COLOR, width=1)
        self._money_bag_icon = ImageTk.PhotoImage(image)

    def _load_chart_icon(self):
        """Create a theme-colored compact rendering of the chart SVG asset."""
        if not os.path.exists(CHART_SVG_PATH):
            return
        image = Image.new("RGBA", (18, 18), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        color = self._theme_colors.get("btn_fg", BTN_FG)
        draw.line((2, 14, 7, 9, 10, 11, 16, 4), fill=color, width=2, joint="curve")
        draw.line((12, 4, 16, 4, 16, 8), fill=color, width=2)
        draw.line((3, 4, 9, 4), fill=color, width=2)
        self._chart_icon = ImageTk.PhotoImage(image)

    def _make_pin_icon(self, color):
        image = Image.new("RGBA", (18, 18), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.line((3, 3, 15, 3), fill=color, width=2)
        draw.line((9, 5, 9, 16), fill=color, width=2)
        draw.line((9, 5, 3, 11), fill=color, width=2)
        draw.line((9, 5, 15, 11), fill=color, width=2)
        return ImageTk.PhotoImage(image)

    def _clamp_float(self, value, low, high):
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = high
        return max(low, min(high, number))

    def _clamp_width(self, width):
        return max(MIN_WIDTH, min(MAX_WIDTH, int(width)))

    def _clamp_height(self, height):
        return max(MIN_HEIGHT, min(MAX_HEIGHT, int(height)))

    def _move_resize(self, x=None, y=None, width=None, height=None):
        previous_size = (self._window_width, self._window_height)
        if width is not None:
            self._window_width = self._clamp_width(width)
        if height is not None:
            self._window_height = self._clamp_height(height)
        if x is not None:
            self._window_x = int(x)
        if y is not None:
            self._window_y = int(y)
        if self._window_x is None:
            self._window_x = 0
        if self._window_y is None:
            self._window_y = 0
        self._window_x, self._window_y = self._clamp_position(self._window_x, self._window_y)

        # bg_window is larger by SHADOW_SIZE on each side, offset accordingly
        s = SHADOW_SIZE
        bg_w = self._window_width + s * 2
        bg_h = self._window_height + s * 2
        bg_x = self._window_x - s
        bg_y = self._window_y - s
        self._bg_window.geometry(self._format_geometry(bg_w, bg_h, bg_x, bg_y))
        self.geometry(self._format_geometry(
            self._window_width,
            self._window_height,
            self._window_x,
            self._window_y,
        ))
        if previous_size != (self._window_width, self._window_height):
            self._apply_rounded_region()

    def _apply_rounded_region(self):
        size = (self._window_width, self._window_height)
        if self._rounded_size == size:
            return
        try:
            hwnd = ctypes.windll.user32.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            diameter = WINDOW_RADIUS * 2
            region = ctypes.windll.gdi32.CreateRoundRectRgn(
                0,
                0,
                self._window_width + 1,
                self._window_height + 1,
                diameter,
                diameter,
            )
            ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
            self._rounded_size = size
        except Exception:
            pass

    def _clamp_position(self, x, y):
        try:
            user32 = ctypes.windll.user32
            left = user32.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
            top = user32.GetSystemMetrics(77)    # SM_YVIRTUALSCREEN
            width = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
            height = user32.GetSystemMetrics(79) # SM_CYVIRTUALSCREEN
        except Exception:
            left = top = 0
            width = self.winfo_screenwidth()
            height = self.winfo_screenheight()
        right = left + max(width, self._window_width)
        bottom = top + max(height, self._window_height)
        return (
            max(left, min(int(x), right - self._window_width)),
            max(top, min(int(y), bottom - self._window_height)),
        )

    def _format_geometry(self, width, height, x, y):
        return f"{width}x{height}{x:+d}{y:+d}"

    def _apply_size(self, width=None, height=None):
        self._move_resize(width=width, height=height)

    def _required_width(self):
        self.update_idletasks()
        value_font = tkfont.Font(font=self._value_label.cget("font"))
        title_font = tkfont.Font(font=self._label.cget("font"))
        status_font = tkfont.Font(font=self._status.cget("font"))
        status_dot_font = tkfont.Font(font=self._status_dot.cget("font"))

        value_width = value_font.measure(self._value_label.cget("text"))
        title_width = (
            title_font.measure(self._label.cget("text"))
            + status_dot_font.measure(self._status_dot.cget("text"))
            + status_font.measure(self._status.cget("text"))
            + 25
        )
        overview_width = 0
        if self._overview_open:
            overview_width = max(
                title_font.measure("收入截至目前  展开  ¥ 999,999.99"),
                title_font.measure("支出截至目前  展开  ¥ 999,999.99"),
            )
        chrome_width = 4 + 14 + 10 + 112 + 2 + 30
        return self._clamp_width(max(value_width, title_width, overview_width) + chrome_width)

    def _auto_fit_width(self, force=False):
        if self._minimized:
            return
        if not self._layout_ready:
            return
        now = time.monotonic()
        if not force and now - self._last_auto_fit_at < 0.5:
            return
        self._last_auto_fit_at = now
        target_width = self._required_width()
        if abs(target_width - self._window_width) >= 8:
            self._apply_size(width=target_width)

    def _on_resize_start(self, event):
        self._resize_active = True
        self._drag_active = False
        self.unbind_all("<B1-Motion>")
        self.unbind_all("<ButtonRelease-1>")
        self._resize_x = event.x_root
        self._resize_y = event.y_root
        self._resize_width = self.winfo_width()
        self._resize_height = self.winfo_height()
        self._resize_min_width = self._required_width()
        return "break"

    def _on_resize_move(self, event):
        self._manual_width = True
        self._manual_height = True
        self._apply_size(
            width=max(self._resize_width + event.x_root - self._resize_x, self._resize_min_width),
            height=self._resize_height + event.y_root - self._resize_y,
        )
        return "break"

    def _on_resize_end(self, _event=None):
        self._resize_active = False
        self._draw_bg(force=True)
        self._stack_windows()
        self._save_position()
        return "break"

    def _reset_auto_size(self, _event=None):
        self._manual_width = False
        self._manual_height = False
        self._window_height = DEFAULT_HEIGHT
        self._auto_fit_width(force=True)
        self._apply_size(height=DEFAULT_HEIGHT)

    def _blend_color(self, foreground, opacity, background=PANEL_COLOR):
        fg = self._hex_to_rgb(foreground, self._hex_to_rgb(VALUE_COLOR))
        bg = self._hex_to_rgb(background)
        mixed = tuple(round(fg[i] * opacity + bg[i] * (1 - opacity)) for i in range(3))
        return f"#{mixed[0]:02x}{mixed[1]:02x}{mixed[2]:02x}"

    def _hex_to_rgb(self, color, fallback=(246, 198, 91)):
        color = str(color).strip()
        if len(color) == 7 and color.startswith("#"):
            try:
                return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
            except ValueError:
                pass
        return fallback

    def _apply_theme(self, theme_name, save=True):
        global PANEL_COLOR, BORDER_COLOR, VALUE_COLOR, TITLE_COLOR
        global ACCENT_COLOR, BTN_FG, BTN_HOVER, BTN_CLOSE_HOVER, BTN_CLOSE_FG
        colors = THEMES.get(theme_name, THEMES[DEFAULT_THEME])
        self._theme_name = theme_name
        self._theme_colors = colors
        PANEL_COLOR = colors["panel"]
        BORDER_COLOR = colors["border"]
        VALUE_COLOR = colors["value"]
        TITLE_COLOR = colors["title"]
        ACCENT_COLOR = colors["accent"]
        BTN_FG = colors["btn_fg"]
        BTN_HOVER = colors["btn_hover"]
        BTN_CLOSE_HOVER = colors["btn_close_hover"]
        BTN_CLOSE_FG = colors["btn_close_fg"]

        if save:
            self.config.update_display("theme", theme_name)

        if hasattr(self, "_main_frame"):
            self.configure(bg=PANEL_COLOR)
            self._refresh_panel_background(self._main_frame)
            self._draw_resize_handle()
            self._load_chart_icon()
            if hasattr(self, "_btn_chart"):
                self._btn_chart.configure(image=self._chart_icon)
        if hasattr(self, "_bg_window"):
            self._draw_bg(force=True)
        if self._chart_window is not None and self._chart_window.winfo_exists():
            self._chart_window.apply_theme(colors)

    def _refresh_panel_background(self, widget):
        try:
            widget.configure(bg=PANEL_COLOR)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._refresh_panel_background(child)

    def _apply_display_settings(self, save=True):
        display = self.config.get_display()
        self._background_opacity = 1.0
        self._font_opacity = self._clamp_float(display.get("font_opacity", self._font_opacity), 0.0, 1.0)
        self._font_color = display.get("font_color", self._font_color)

        self._make_background_click_through()
        self._draw_opacity_slider()
        effective_font_color = self._blend_color(self._font_color, self._font_opacity)
        self._label.configure(fg=self._blend_color(TITLE_COLOR, self._font_opacity))
        self._value_label.configure(fg=effective_font_color)
        self._status_dot.configure(fg=self._blend_color(STATUS_DOT_COLOR, self._font_opacity))
        self._status.configure(fg=self._blend_color(STATUS_TEXT_COLOR, self._font_opacity))
        for widget in (self._btn_settings, self._btn_minimize):
            widget.configure(fg=self._blend_color(BTN_FG, self._font_opacity))
        if save:
            self.config.update_display("opacity", round(self._background_opacity, 2))
            self.config.update_display("font_opacity", round(self._font_opacity, 2))
            self.config.update_display("font_color", self._font_color)
            self.config.update_display("always_on_top", self._always_on_top)

    def set_always_on_top(self, enabled, save=False):
        self._always_on_top = bool(enabled)
        for window in (self._bg_window, self):
            window.attributes("-topmost", self._always_on_top)
        self._stack_windows()
        active_color = self._theme_colors.get("topmost_active", "#0a84ff")
        self._btn_topmost.configure(
            image=self._topmost_icon_on if self._always_on_top else self._topmost_icon_off,
            fg=active_color if self._always_on_top else BTN_FG,
        )
        if self._chart_window is not None and self._chart_window.winfo_exists():
            self._chart_window.set_always_on_top(self._always_on_top)
        if save:
            self.config.update_display("always_on_top", self._always_on_top)

    def _toggle_always_on_top(self):
        self.set_always_on_top(not self._always_on_top, save=True)

    def _set_background_opacity(self, opacity, save=True):
        self._background_opacity = 1.0
        self._make_background_click_through()
        self._stack_windows()
        self._draw_opacity_slider()
        if save:
            self.config.update_display("opacity", round(self._background_opacity, 2))

    def set_background_opacity(self, opacity):
        self._set_background_opacity(opacity, save=False)

    def set_font_style(self, color=None, opacity=None):
        if color is not None:
            self._font_color = color
        if opacity is not None:
            self._font_opacity = self._clamp_float(opacity, 0.0, 1.0)
        effective_font_color = self._blend_color(self._font_color, self._font_opacity)
        self._label.configure(fg=self._blend_color(TITLE_COLOR, self._font_opacity))
        self._value_label.configure(fg=effective_font_color)
        self._status_dot.configure(fg=self._blend_color(STATUS_DOT_COLOR, self._font_opacity))
        self._status.configure(fg=self._blend_color(STATUS_TEXT_COLOR, self._font_opacity))

    def _decrease_background_opacity(self):
        self._set_background_opacity(self._background_opacity - 0.1)

    def _increase_background_opacity(self):
        self._set_background_opacity(self._background_opacity + 0.1)

    def _on_drag_start(self, event):
        if self._resize_active or event.widget is self._resize_handle:
            return
        x = self._window_x if self._window_x is not None else self.winfo_x()
        y = self._window_y if self._window_y is not None else self.winfo_y()
        self._drag_x = event.x_root - x
        self._drag_y = event.y_root - y
        self._drag_active = True
        self.bind_all("<B1-Motion>", self._on_drag_move)
        self.bind_all("<ButtonRelease-1>", self._on_drag_end)

    def _on_drag_move(self, event):
        if not self._drag_active or self._resize_active:
            return
        self._move_resize(x=event.x_root - self._drag_x, y=event.y_root - self._drag_y)

    def _on_drag_end(self, _event=None):
        if not self._drag_active:
            return
        self._drag_active = False
        self.unbind_all("<B1-Motion>")
        self.unbind_all("<ButtonRelease-1>")
        self._save_position()

    def _restore_position(self):
        display = self.config.get_display()
        x = display.get("window_x")
        y = display.get("window_y")
        if x is None or y is None:
            self._center_on_screen()
            return
        self._move_resize(x=x, y=y)

    def _center_on_screen(self):
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self._window_width) // 2
        y = (self.winfo_screenheight() - self._window_height) // 2
        self._move_resize(x=x, y=y)

    def _finish_initial_layout(self):
        self._layout_ready = True
        self._auto_fit_width(force=True)
        self._fit_height_to_content()
        self._restore_position()
        self._make_background_click_through()
        self._stack_windows()

    def _save_position(self):
        try:
            if self._window_x is None or self._window_y is None:
                return
            self.config.update_display("window_x", self._window_x)
            self.config.update_display("window_y", self._window_y)
            self.config.update_display("window_width", self._window_width)
            self.config.update_display("window_height", self._window_height)
            self.config.update_display("manual_width", self._manual_width)
            self.config.update_display("manual_height", self._manual_height)
        except tk.TclError:
            pass

    def _tick(self):
        try:
            now = datetime.now()
            breakdown = self.calculator.get_daily_breakdown(now)
            self._displayed_value = breakdown["net_total"]
            self._value_label.configure(text=f"¥ {self._displayed_value:,.2f}")
            self._update_overview(breakdown)
            self._auto_fit_width()
        except (tk.TclError, RuntimeError):
            return
        self.after(50, self._tick)

    def _update_overview(self, breakdown):
        if not self._overview_open:
            return
        self._income_summary["amount"].configure(text=f"¥ {breakdown['income_total']:,.2f}")
        self._expense_summary["amount"].configure(text=f"¥ {breakdown['expense_total']:,.2f}")
        layout_changed = False
        if self._income_details_open:
            layout_changed |= self._render_detail_items(self._income_details_frame, breakdown["income_items"])
        if self._expense_details_open:
            layout_changed |= self._render_detail_items(self._expense_details_frame, breakdown["expense_items"])
        if layout_changed:
            self.after_idle(self._fit_height_to_content)

    def _open_settings(self):
        from ui.settings_dialog import SettingsDialog

        if self._settings_dialog is not None and self._settings_dialog.winfo_exists():
            self._settings_dialog.lift()
            self._settings_dialog.focus_force()
            return

        self.attributes("-topmost", False)
        self._bg_window.attributes("-topmost", False)
        dialog = SettingsDialog(self, self.config, self.calculator)
        self._settings_dialog = dialog
        dialog.bind("<Destroy>", self._on_settings_destroy, add="+")
        self.wait_window(dialog)
        self._bg_window.attributes("-topmost", True)
        self.attributes("-topmost", True)
        self._apply_display_settings(save=False)
        self.calculator.rebuild(self.config.get_items())
        self._auto_fit_width(force=True)

    def _open_chart(self):
        from ui.today_net_income_chart import TodayNetIncomeChart

        if self._chart_window is not None and self._chart_window.winfo_exists():
            self._chart_window.lift()
            self._chart_window.focus_force()
            return
        self._chart_window = TodayNetIncomeChart(
            self,
            self.calculator,
            self._theme_colors,
            always_on_top=self._always_on_top,
        )

    def _on_settings_destroy(self, event):
        if event.widget is self._settings_dialog:
            self._settings_dialog = None

    def _minimize(self):
        if self._minimized:
            self._collapsed_hint.pack_forget()
            self._value_label.pack(fill=tk.X, expand=True, pady=(2, 0))
            self._overview_toggle.pack(fill=tk.X, pady=(0, 0))
            self._btn_minimize.configure(text="−")
            self._minimized = False
            self._overview_toggle.configure(text="⌄")
            self._apply_size(height=DEFAULT_HEIGHT)
        else:
            self._expanded_height = self._window_height
            self._value_label.pack_forget()
            self._overview_open = False
            self._income_details_open = False
            self._expense_details_open = False
            self._overview_toggle.configure(text="⌄")
            self._overview_toggle.pack_forget()
            self._income_details_frame.pack_forget()
            self._expense_details_frame.pack_forget()
            self._overview_frame.pack_forget()
            self._income_summary["button"].configure(text="展开")
            self._expense_summary["button"].configure(text="展开")
            self._collapsed_hint.pack(fill=tk.X, expand=True, pady=(8, 0))
            self._apply_size(height=MIN_HEIGHT)
            self._btn_minimize.configure(text="+")
            self._minimized = True

    def _on_close(self):
        self._save_position()
        if self._chart_window is not None and self._chart_window.winfo_exists():
            self._chart_window.close()
        self._bg_window.destroy()
        self.destroy()
        self.master.destroy()

    def refresh(self):
        """Called after settings change to update display immediately."""
        self._auto_fit_width(force=True)

    def reload_rates(self):
        """Reload calculator rates from config."""
        self.calculator.rebuild(self.config.get_items())
