"""Polished Apple-style chart window for today's accumulated net income."""

from __future__ import annotations

from datetime import datetime, timedelta
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageTk


WINDOW_BG = "#111214"
CARD_BG = "#1c1c1e"
TEXT_COLOR = "#f5f5f7"
MUTED_COLOR = "#8e8e93"
SUBTLE_COLOR = "#73737a"
POSITIVE_COLOR = "#34c759"
NEGATIVE_COLOR = "#ff453a"
TOOLTIP_BG = "#2c2c2e"


class TodayNetIncomeChart(tk.Toplevel):
    """Render a lightweight, live chart using the calculator's existing totals."""

    SAMPLE_COUNT = 120
    REFRESH_MS = 1000
    SCALE = 3
    CARD_INSET = 8
    CARD_RADIUS = 22
    CHART_PAD = (62, 76, 26, 44)

    def __init__(self, parent, calculator, theme_colors, always_on_top=True):
        super().__init__(parent)
        self.calculator = calculator
        self._theme_colors = dict(theme_colors)
        self._points: list[tuple[datetime, float]] = []
        self._day = None
        self._refresh_job = None
        self._hover_index = None
        self._chart_photo = None
        self._chart_image_id = None

        self.title("\u4eca\u65e5\u51c0\u6536\u76ca\u8d70\u52bf\u56fe")
        self.geometry("880x590")
        self.minsize(660, 460)
        self.configure(bg=WINDOW_BG)
        self.attributes("-topmost", bool(always_on_top))
        self.protocol("WM_DELETE_WINDOW", self.close)

        self._build_ui()
        self._rebuild_history(datetime.now())
        self._refresh()

    def _build_ui(self):
        self._header = tk.Frame(self, bg=WINDOW_BG)
        self._header.pack(fill=tk.X, padx=28, pady=(22, 18))

        self._back = tk.Label(
            self._header,
            text="\u2039  \u8fd4\u56de\u4e3b\u754c\u9762",
            bg=WINDOW_BG,
            fg="#aeb4bd",
            font=("Microsoft YaHei UI", 10),
            cursor="hand2",
            padx=1,
            pady=2,
        )
        self._back.pack(anchor="w")
        self._back.bind("<Button-1>", lambda _event: self.close())
        self._back.bind("<Enter>", lambda _event: self._back.configure(fg="#ffffff"))
        self._back.bind("<Leave>", lambda _event: self._back.configure(fg="#aeb4bd"))

        self._title_label = tk.Label(
            self._header,
            text="\u4eca\u65e5\u51c0\u6536\u76ca",
            bg=WINDOW_BG,
            fg="#a1a1a6",
            font=("Microsoft YaHei UI", 12),
        )
        self._title_label.pack(anchor="w", pady=(20, 0))
        self._amount_label = tk.Label(
            self._header,
            text="\u00a5 0.00",
            bg=WINDOW_BG,
            fg=POSITIVE_COLOR,
            font=("Segoe UI", 36, "bold"),
        )
        self._amount_label.pack(anchor="w", pady=(2, 0))
        self._updated_label = tk.Label(
            self._header,
            text="",
            bg=WINDOW_BG,
            fg="#8b8b90",
            font=("Microsoft YaHei UI", 9),
        )
        self._updated_label.pack(anchor="w", pady=(4, 0))

        self._chart = tk.Canvas(
            self,
            bg=WINDOW_BG,
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
        )
        self._chart.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))
        self._chart.bind("<Configure>", lambda _event: self._draw_chart())
        self._chart.bind("<Motion>", self._on_chart_motion)
        self._chart.bind("<Leave>", self._on_chart_leave)

    def _rebuild_history(self, now: datetime):
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elapsed = max(0.0, (now - midnight).total_seconds())
        step = elapsed / self.SAMPLE_COUNT if elapsed else 0.0
        self._points = []
        for index in range(self.SAMPLE_COUNT + 1):
            sample_time = midnight + timedelta(seconds=step * index)
            self._points.append((sample_time, self.calculator.get_daily_total(sample_time)))
        self._day = now.date()

    def _refresh(self):
        if not self.winfo_exists():
            return
        now = datetime.now()
        if self._day != now.date() or not self._points:
            self._rebuild_history(now)
        else:
            latest = (now, self.calculator.get_daily_total(now))
            if self._points[-1][0].replace(microsecond=0) == now.replace(microsecond=0):
                self._points[-1] = latest
            else:
                self._points.append(latest)

        current = self._points[-1][1]
        amount_color = POSITIVE_COLOR if current >= 0 else NEGATIVE_COLOR
        self._amount_label.configure(text=f"\u00a5 {current:,.2f}", fg=amount_color)
        self._updated_label.configure(text=f"\u66f4\u65b0\u65f6\u95f4  {now:%H:%M:%S}")
        self._draw_chart()
        self._refresh_job = self.after(self.REFRESH_MS, self._refresh)

    def _chart_bounds(self):
        width = max(1, self._chart.winfo_width())
        height = max(1, self._chart.winfo_height())
        left, top, right_pad, bottom_pad = self.CHART_PAD
        return left, top, max(left + 1, width - right_pad), max(top + 1, height - bottom_pad)

    def _project_points(self):
        if not self._points:
            return []
        left, top, right, bottom = self._chart_bounds()
        start = self._points[0][0]
        end = self._points[-1][0]
        time_span = max(1.0, (end - start).total_seconds())
        values = [point[1] for point in self._points]
        value_min = min(values + [0.0])
        value_max = max(values + [0.0])
        value_span = value_max - value_min
        if value_span < 0.01:
            value_span = 1.0
            value_min -= 0.5
        return [
            (
                left + (sample_time - start).total_seconds() / time_span * (right - left),
                bottom - (value - value_min) / value_span * (bottom - top),
            )
            for sample_time, value in self._points
        ]

    def _draw_chart(self):
        if not hasattr(self, "_chart") or not self._chart.winfo_exists():
            return
        width = self._chart.winfo_width()
        height = self._chart.winfo_height()
        if width < 40 or height < 40:
            return

        self._render_chart_image(width, height)
        self._draw_overlays()

    def _draw_overlays(self):
        canvas = self._chart
        canvas.delete("overlay")
        left, top, right, bottom = self._chart_bounds()
        values = [point[1] for point in self._points]
        current = values[-1] if values else 0.0

        canvas.create_text(
            left,
            37,
            text="\u4eca\u65e5\u8d70\u52bf",
            anchor="w",
            fill="#d1d1d6",
            font=("Microsoft YaHei UI", 11, "bold"),
            tags="overlay",
        )
        self._draw_current_pill(right, 37, current)

        if not values or all(abs(value) < 0.005 for value in values):
            canvas.create_text(
                (left + right) / 2,
                (top + bottom) / 2,
                text="\u4eca\u65e5\u6682\u65e0\u6536\u76ca\u6570\u636e",
                fill="#88888d",
                font=("Microsoft YaHei UI", 11),
                tags="overlay",
            )
            return

        projected = self._project_points()
        canvas.create_text(left, bottom + 20, text="00:00", anchor="w", fill=SUBTLE_COLOR, font=("Segoe UI", 9), tags="overlay")
        canvas.create_text(right, bottom + 20, text=self._points[-1][0].strftime("%H:%M"), anchor="e", fill=SUBTLE_COLOR, font=("Segoe UI", 9), tags="overlay")
        canvas.create_text(left - 11, top, text=f"{max(values):,.2f}", anchor="e", fill=SUBTLE_COLOR, font=("Segoe UI", 9), tags="overlay")
        canvas.create_text(left - 11, bottom, text=f"{min(values):,.2f}", anchor="e", fill=SUBTLE_COLOR, font=("Segoe UI", 9), tags="overlay")

        if self._hover_index is not None and self._hover_index < len(projected):
            self._draw_hover(projected[self._hover_index], self._points[self._hover_index])

    def _render_chart_image(self, width, height):
        scale = self.SCALE
        image = Image.new("RGBA", (width * scale, height * scale), self._rgba(WINDOW_BG))
        shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        shadow_draw = ImageDraw.Draw(shadow)
        inset = self.CARD_INSET * scale
        card_box = (inset, inset, (width * scale) - inset, (height * scale) - inset)
        radius = self.CARD_RADIUS * scale
        shadow_draw.rounded_rectangle(card_box, radius=radius, fill=(0, 0, 0, 80))
        shadow = shadow.filter(ImageFilter.GaussianBlur(9 * scale))
        image = Image.alpha_composite(image, shadow)

        draw = ImageDraw.Draw(image, "RGBA")
        draw.rounded_rectangle(
            card_box,
            radius=radius,
            fill=self._rgba(CARD_BG),
            outline=(255, 255, 255, 15),
            width=1 * scale,
        )
        values = [point[1] for point in self._points]
        if values and not all(abs(value) < 0.005 for value in values):
            self._render_graph(image, draw)

        rendered = image.resize((width, height), Image.Resampling.LANCZOS)
        self._chart_photo = ImageTk.PhotoImage(rendered)
        if self._chart_image_id is None:
            self._chart_image_id = self._chart.create_image(0, 0, image=self._chart_photo, anchor="nw")
        else:
            self._chart.itemconfigure(self._chart_image_id, image=self._chart_photo)

    def _render_graph(self, image, draw):
        scale = self.SCALE
        left, top, right, bottom = self._chart_bounds()
        projected = self._project_points()
        scaled_points = [(round(x * scale), round(y * scale)) for x, y in projected]
        for fraction in (0.0, 0.5, 1.0):
            y = round((top + (bottom - top) * fraction) * scale)
            draw.line((left * scale, y, right * scale, y), fill=(255, 255, 255, 13), width=1 * scale)

        positive = self._points[-1][1] >= 0
        line_color = self._rgba(POSITIVE_COLOR if positive else NEGATIVE_COLOR)
        fill_rgb = line_color[:3]
        mask = Image.new("L", image.size, 0)
        mask_draw = ImageDraw.Draw(mask)
        area_points = scaled_points + [(right * scale, bottom * scale), (left * scale, bottom * scale)]
        mask_draw.polygon(area_points, fill=255)
        gradient = Image.new("RGBA", image.size, (0, 0, 0, 0))
        gradient_draw = ImageDraw.Draw(gradient, "RGBA")
        chart_height = max(1, round((bottom - top) * scale))
        for y in range(round(top * scale), round(bottom * scale) + 1):
            alpha = round(38 * (1 - (y - top * scale) / chart_height))
            gradient_draw.line((left * scale, y, right * scale, y), fill=fill_rgb + (max(0, alpha),))
        image.alpha_composite(Image.composite(gradient, Image.new("RGBA", image.size), mask))

        draw = ImageDraw.Draw(image, "RGBA")
        if len(scaled_points) >= 2:
            draw.line(scaled_points, fill=line_color, width=3 * scale, joint="curve")
        end_x, end_y = scaled_points[-1]
        radius = 3 * scale
        draw.ellipse((end_x - radius, end_y - radius, end_x + radius, end_y + radius), fill=line_color)

    def _draw_current_pill(self, right, center_y, value):
        text = f"\u5f53\u524d  \u00a5 {value:,.2f}"
        pill_width = max(112, 58 + len(f"{value:,.2f}") * 7)
        left = right - pill_width
        self._rounded_rectangle(left, center_y - 14, right, center_y + 14, 14, fill="#29292c", outline="#363639", tags="overlay")
        self._chart.create_text(
            (left + right) / 2,
            center_y,
            text=text,
            fill=POSITIVE_COLOR if value >= 0 else NEGATIVE_COLOR,
            font=("Microsoft YaHei UI", 9, "bold"),
            tags="overlay",
        )

    def _on_chart_motion(self, event):
        projected = self._project_points()
        if not projected:
            return
        self._hover_index = min(range(len(projected)), key=lambda index: abs(projected[index][0] - event.x))
        self._draw_overlays()

    def _on_chart_leave(self, _event):
        self._hover_index = None
        self._draw_overlays()

    def _draw_hover(self, point, sample):
        x, y = point
        sample_time, value = sample
        _, top, _, bottom = self._chart_bounds()
        self._chart.create_line(x, top, x, bottom, fill="#45454a", dash=(3, 5), tags="overlay")
        self._chart.create_oval(x - 4, y - 4, x + 4, y + 4, fill="#f5f5f7", outline=WINDOW_BG, width=1, tags="overlay")
        text = f"{sample_time:%H:%M:%S}    \u00a5 {value:,.2f}"
        text_x = min(max(x, 117), max(117, self._chart.winfo_width() - 117))
        text_y = max(top + 27, y - 28)
        self._rounded_rectangle(text_x - 108, text_y - 16, text_x + 108, text_y + 16, 12, fill=TOOLTIP_BG, outline="#45454a", tags="overlay")
        self._chart.create_text(text_x, text_y, text=text, fill=TEXT_COLOR, font=("Segoe UI", 9, "bold"), tags="overlay")

    def _rounded_rectangle(self, x1, y1, x2, y2, radius, **kwargs):
        points = [
            x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
            x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
            x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
        ]
        return self._chart.create_polygon(points, smooth=True, splinesteps=24, **kwargs)

    def _rgba(self, color, alpha=255):
        color = color.lstrip("#")
        return tuple(int(color[index:index + 2], 16) for index in (0, 2, 4)) + (alpha,)

    def set_always_on_top(self, enabled):
        self.attributes("-topmost", bool(enabled))

    def apply_theme(self, theme_colors):
        self._theme_colors = dict(theme_colors)
        self._draw_chart()

    def close(self):
        if self._refresh_job is not None:
            self.after_cancel(self._refresh_job)
            self._refresh_job = None
        self.destroy()
