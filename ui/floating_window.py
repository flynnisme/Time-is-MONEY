"""Main floating window - always on top, compact, draggable."""

from datetime import datetime
import ctypes
import os
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk


TRANSPARENT_COLOR = "#010203"
PANEL_COLOR = "#3f4a56"
BORDER_COLOR = "#7d8fa3"
VALUE_COLOR = "#d8c3a5"
TITLE_COLOR = "#b5bec8"
ACCENT_COLOR = "#a9bfa8"
BTN_FG = "#b5bec8"
BTN_HOVER = "#566474"
BTN_CLOSE_HOVER = "#5a4650"
BTN_CLOSE_FG = "#d8c3a5"
TOPMOST_SVG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icon", "置顶.svg")

DEFAULT_WIDTH = 340
MIN_WIDTH = 280
MAX_WIDTH = 900
DEFAULT_HEIGHT = 86
MIN_HEIGHT = 72
MAX_HEIGHT = 420


class FloatingWindow(tk.Toplevel):
    def __init__(self, master, calculator, config_manager):
        super().__init__(master)
        self.calculator = calculator
        self.config = config_manager
        self._bg_window = tk.Toplevel(master)

        self._drag_x = 0
        self._drag_y = 0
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
        self._overview_open = False
        self._income_details_open = False
        self._expense_details_open = False

        display = self.config.get_display()
        self._background_opacity = self._clamp_float(display.get("opacity", 0.85), 0.05, 1.0)
        self._font_opacity = self._clamp_float(display.get("font_opacity", 1.0), 0.15, 1.0)
        self._font_color = display.get("font_color", VALUE_COLOR)
        self._always_on_top = bool(display.get("always_on_top", True))
        self._manual_width = bool(display.get("manual_width", False))
        self._manual_height = bool(display.get("manual_height", False))
        self._window_width = self._clamp_width(display.get("window_width") or DEFAULT_WIDTH)
        self._window_height = self._clamp_height(display.get("window_height") or DEFAULT_HEIGHT)
        self._expanded_height = self._window_height

        self._setup_windows()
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

        self._bg_window.configure(bg=BORDER_COLOR)
        self.configure(bg=TRANSPARENT_COLOR)
        try:
            self.attributes("-transparentcolor", TRANSPARENT_COLOR)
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
        self._bg_shell = tk.Frame(self._bg_window, bg=BORDER_COLOR, bd=0, padx=1, pady=1)
        self._bg_shell.pack(fill=tk.BOTH, expand=True)
        self._bind_drag(self._bg_shell)
        self._bg_panel = tk.Frame(self._bg_shell, bg=PANEL_COLOR, bd=0)
        self._bg_panel.pack(fill=tk.BOTH, expand=True)
        self._bind_drag(self._bg_panel)
        self._bg_accent = tk.Frame(self._bg_panel, width=4, bg=ACCENT_COLOR)
        self._bg_accent.pack(side=tk.LEFT, fill=tk.Y)
        self._bind_drag(self._bg_accent)

    def _build_ui(self):
        self._main_frame = tk.Frame(self, bg=TRANSPARENT_COLOR, bd=0, highlightthickness=0)
        self._main_frame.pack(fill=tk.BOTH, expand=True)
        self._bind_drag(self._main_frame)

        accent_space = tk.Frame(self._main_frame, width=4, bg=TRANSPARENT_COLOR)
        accent_space.pack(side=tk.LEFT, fill=tk.Y)
        self._bind_drag(accent_space)

        controls = tk.Frame(self._main_frame, bg=TRANSPARENT_COLOR)
        controls.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 8), pady=7)

        self._load_topmost_icons()
        self._btn_topmost = self._make_button(
            controls,
            "",
            self._toggle_always_on_top,
            image=self._topmost_icon_on,
        )
        self._btn_settings = self._make_button(controls, "⚙", self._open_settings)
        self._opacity_slider = self._make_opacity_slider(controls)
        self._btn_minimize = self._make_button(controls, "−", self._minimize)
        self._btn_close = self._make_button(
            controls,
            "×",
            self._on_close,
            hover_bg=BTN_CLOSE_HOVER,
            hover_fg=BTN_CLOSE_FG,
        )
        self._btn_topmost.grid(row=0, column=0, padx=1, pady=1)
        self._btn_settings.grid(row=0, column=1, padx=1, pady=1)
        self._opacity_slider.grid(row=1, column=0, columnspan=2, padx=1, pady=3)
        self._btn_minimize.grid(row=2, column=0, padx=1, pady=1)
        self._btn_close.grid(row=2, column=1, padx=1, pady=1)

        self._resize_handle = tk.Label(
            self._main_frame,
            text="↘",
            font=("Segoe UI", 10, "bold"),
            fg="#d7dee7",
            bg=TRANSPARENT_COLOR,
            width=2,
            cursor="size_nw_se",
        )
        self._resize_handle.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 4))
        self._resize_handle.bind("<Button-1>", self._on_resize_start)
        self._resize_handle.bind("<B1-Motion>", self._on_resize_move)
        self._resize_handle.bind("<Double-Button-1>", self._reset_auto_size)

        content = tk.Frame(self._main_frame, bg=TRANSPARENT_COLOR)
        content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(14, 10), pady=10)
        self._bind_drag(content)

        top_row = tk.Frame(content, bg=TRANSPARENT_COLOR)
        top_row.pack(fill=tk.X)
        self._bind_drag(top_row)

        self._drag_handle = tk.Label(
            top_row,
            text="移动",
            font=("Microsoft YaHei UI", 8),
            fg="#3f4a56",
            bg="#b5bec8",
            padx=6,
            pady=1,
            cursor="fleur",
        )
        self._drag_handle.pack(side=tk.LEFT, padx=(0, 8))
        self._bind_drag(self._drag_handle)

        self._label = tk.Label(
            top_row,
            text="今日收益",
            font=("Microsoft YaHei UI", 10, "bold"),
            bg=PANEL_COLOR,
        )
        self._label.pack(side=tk.LEFT)
        self._bind_drag(self._label)

        self._status = tk.Label(
            top_row,
            text="● 实时",
            font=("Microsoft YaHei UI", 8),
            fg="#a9bfa8",
            bg=PANEL_COLOR,
        )
        self._status.pack(side=tk.LEFT, padx=(10, 0))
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
        widget.bind("<B1-Motion>", self._on_drag_move)

    def _make_button(self, parent, text, command, hover_bg=BTN_HOVER, hover_fg="#ffffff", width=2, image=None):
        options = {
            "text": text,
            "image": image,
            "font": ("Segoe UI Symbol", 12),
            "fg": BTN_FG,
            "bg": TRANSPARENT_COLOR,
            "cursor": "hand2",
            "padx": 2,
            "pady": 1,
        }
        if image is None:
            options.update({"width": width, "height": 1})
        btn = tk.Label(parent, **options)
        btn.bind("<Button-1>", lambda _event, cmd=command: cmd())
        btn.bind("<Enter>", lambda _event, b=btn: b.configure(bg=hover_bg, fg=hover_fg))
        btn.bind("<Leave>", lambda _event, b=btn: b.configure(bg=TRANSPARENT_COLOR, fg=BTN_FG))
        return btn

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
        for child in frame.winfo_children():
            child.destroy()
        if not items:
            tk.Label(
                frame,
                text="暂无明细",
                font=("Microsoft YaHei UI", 8),
                fg=BTN_FG,
                bg=PANEL_COLOR,
                anchor="w",
            ).pack(fill=tk.X)
            return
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
            tk.Label(
                row,
                text=f"¥ {item['amount']:,.2f}",
                font=("Segoe UI", 8),
                fg=VALUE_COLOR,
                bg=PANEL_COLOR,
                anchor="e",
            ).pack(side=tk.RIGHT)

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
        geometry = f"{self._window_width}x{self._window_height}+{self._window_x}+{self._window_y}"
        self._bg_window.geometry(geometry)
        self.geometry(geometry)
        self._stack_windows()

    def _apply_size(self, width=None, height=None):
        self._move_resize(width=width, height=height)

    def _required_width(self):
        self.update_idletasks()
        value_font = tkfont.Font(font=self._value_label.cget("font"))
        title_font = tkfont.Font(font=self._label.cget("font"))
        status_font = tkfont.Font(font=self._status.cget("font"))

        value_width = value_font.measure(self._value_label.cget("text"))
        title_width = (
            self._drag_handle.winfo_reqwidth()
            + title_font.measure(self._label.cget("text"))
            + status_font.measure(self._status.cget("text"))
            + 22
        )
        overview_width = 0
        if self._overview_open:
            overview_width = max(
                title_font.measure("收入截至目前  展开  ¥ 999,999.99"),
                title_font.measure("支出截至目前  展开  ¥ 999,999.99"),
            )
        chrome_width = 4 + 14 + 10 + 112 + 2 + 30
        return self._clamp_width(max(value_width, title_width, overview_width) + chrome_width)

    def _auto_fit_width(self):
        if self._minimized:
            return
        if not self._layout_ready:
            return
        target_width = self._required_width()
        if self._manual_width:
            target_width = max(self._window_width, target_width)
        if abs(target_width - self._window_width) >= 8:
            self._apply_size(width=target_width)

    def _on_resize_start(self, event):
        self._resize_x = event.x_root
        self._resize_y = event.y_root
        self._resize_width = self.winfo_width()
        self._resize_height = self.winfo_height()

    def _on_resize_move(self, event):
        self._manual_width = True
        self._manual_height = True
        self._apply_size(
            width=max(self._resize_width + event.x_root - self._resize_x, self._required_width()),
            height=self._resize_height + event.y_root - self._resize_y,
        )

    def _reset_auto_size(self, _event=None):
        self._manual_width = False
        self._manual_height = False
        self._window_height = DEFAULT_HEIGHT
        self._auto_fit_width()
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

    def _apply_display_settings(self, save=True):
        display = self.config.get_display()
        self._background_opacity = self._clamp_float(display.get("opacity", self._background_opacity), 0.05, 1.0)
        self._font_opacity = self._clamp_float(display.get("font_opacity", self._font_opacity), 0.15, 1.0)
        self._font_color = display.get("font_color", self._font_color)

        self._bg_window.attributes("-alpha", self._background_opacity)
        self._make_background_click_through()
        self._draw_opacity_slider()
        effective_font_color = self._blend_color(self._font_color, self._font_opacity)
        self._label.configure(fg=self._blend_color(TITLE_COLOR, self._font_opacity))
        self._value_label.configure(fg=effective_font_color)
        self._status.configure(fg=self._blend_color(ACCENT_COLOR, self._font_opacity))
        for widget in (self._btn_settings, self._btn_minimize, self._resize_handle):
            widget.configure(fg=self._blend_color(BTN_FG, self._font_opacity))
        self._drag_handle.configure(fg="#3f4a56")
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
        self._btn_topmost.configure(
            image=self._topmost_icon_on if self._always_on_top else self._topmost_icon_off,
            fg="#f3c969" if self._always_on_top else BTN_FG,
        )
        if save:
            self.config.update_display("always_on_top", self._always_on_top)

    def _toggle_always_on_top(self):
        self.set_always_on_top(not self._always_on_top, save=True)

    def _set_background_opacity(self, opacity, save=True):
        self._background_opacity = self._clamp_float(opacity, 0.05, 1.0)
        self._bg_window.attributes("-alpha", self._background_opacity)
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
            self._font_opacity = self._clamp_float(opacity, 0.15, 1.0)
        effective_font_color = self._blend_color(self._font_color, self._font_opacity)
        self._label.configure(fg=self._blend_color(TITLE_COLOR, self._font_opacity))
        self._value_label.configure(fg=effective_font_color)
        self._status.configure(fg=self._blend_color(ACCENT_COLOR, self._font_opacity))

    def _decrease_background_opacity(self):
        self._set_background_opacity(self._background_opacity - 0.1)

    def _increase_background_opacity(self):
        self._set_background_opacity(self._background_opacity + 0.1)

    def _on_drag_start(self, event):
        x = self._window_x if self._window_x is not None else self.winfo_x()
        y = self._window_y if self._window_y is not None else self.winfo_y()
        self._drag_x = event.x_root - x
        self._drag_y = event.y_root - y

    def _on_drag_move(self, event):
        self._move_resize(x=event.x_root - self._drag_x, y=event.y_root - self._drag_y)

    def _restore_position(self):
        self._center_on_screen()

    def _center_on_screen(self):
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self._window_width) // 2
        y = (self.winfo_screenheight() - self._window_height) // 2
        self._move_resize(x=x, y=y)

    def _finish_initial_layout(self):
        self._center_on_screen()
        self._layout_ready = True
        self._auto_fit_width()
        self._center_on_screen()
        self._make_background_click_through()
        self._stack_windows()

    def _save_position(self):
        try:
            parts = self.geometry().split("+")
            if len(parts) == 3:
                x = self._window_x if self._window_x is not None else int(parts[1])
                y = self._window_y if self._window_y is not None else int(parts[2])
                self.config.update_display("window_x", x)
                self.config.update_display("window_y", y)
                self.config.update_display("window_width", self._window_width)
                self.config.update_display("window_height", self._window_height)
                self.config.update_display("manual_width", self._manual_width)
                self.config.update_display("manual_height", self._manual_height)
        except (ValueError, IndexError, tk.TclError):
            pass

    def _tick(self):
        try:
            now = datetime.now()
            target = self.calculator.get_daily_total(now)
            self._displayed_value += (target - self._displayed_value) * 0.15
            self._value_label.configure(text=f"¥ {self._displayed_value:,.2f}")
            self._update_overview(now)
            self._auto_fit_width()
        except (tk.TclError, RuntimeError):
            return
        self.after(50, self._tick)

    def _update_overview(self, now):
        if not self._overview_open:
            return
        breakdown = self.calculator.get_daily_breakdown(now)
        self._income_summary["amount"].configure(text=f"¥ {breakdown['income_total']:,.2f}")
        self._expense_summary["amount"].configure(text=f"¥ {breakdown['expense_total']:,.2f}")
        if self._income_details_open:
            self._render_detail_items(self._income_details_frame, breakdown["income_items"])
        if self._expense_details_open:
            self._render_detail_items(self._expense_details_frame, breakdown["expense_items"])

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
        self._auto_fit_width()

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
        self._bg_window.destroy()
        self.destroy()
        self.master.destroy()

    def refresh(self):
        """Called after settings change to update display immediately."""
        self._auto_fit_width()

    def reload_rates(self):
        """Reload calculator rates from config."""
        self.calculator.rebuild(self.config.get_items())
