"""Settings dialog for managing financial items."""

import re
import tkinter as tk
from tkinter import messagebox, ttk

from config import ITEM_KINDS, ITEM_PERIODS


BG = "#3f4a56"
SURFACE = "#485563"
CARD_BG = "#4f5d6c"
CARD_BORDER = "#7d8fa3"
FG = "#b5bec8"
MUTED = "#d8c3a5"
ENTRY_BG = "#3f4a56"
ENTRY_FG = "#b5bec8"
BTN_BG = "#7d8fa3"
BTN_FG = "#3f4a56"
BTN_HOVER = "#8fa0b2"
BTN_DANGER = "#d8c3a5"
HIGHLIGHT = "#a9bfa8"
HIGHLIGHT_DARK = "#566b5d"


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, config_manager, calculator):
        super().__init__(parent)
        self.parent = parent
        self.config = config_manager
        self.calculator = calculator

        display = self.config.get_display()
        self._original_background_opacity = float(display.get("opacity", 0.85))
        self._original_font_opacity = float(display.get("font_opacity", 1.0))
        self._original_font_color = display.get("font_color", "#d8c3a5")
        self._original_always_on_top = bool(display.get("always_on_top", True))
        self._background_opacity_var = tk.DoubleVar(value=self._original_background_opacity * 100)
        self._font_opacity_var = tk.DoubleVar(value=self._original_font_opacity * 100)
        self._font_color_var = tk.StringVar(value=self._original_font_color)
        self._always_on_top_var = tk.BooleanVar(value=self._original_always_on_top)

        self.title("设置 - 时间就是金钱")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.minsize(640, 500)
        self.geometry("760x640")

        self.attributes("-topmost", True)
        self.update_idletasks()
        self.lift()
        self.focus_force()
        px, py = parent.winfo_x(), parent.winfo_y()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        sw, sh = 760, 640
        self.geometry(f"+{px + (pw - sw) // 2}+{py + (ph - sh) // 2}")

        self._item_frames: list[dict] = []
        self._build_ui()
        self._populate_items()
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.bind("<Return>", lambda _event: self._on_save())
        self.bind("<KP_Enter>", lambda _event: self._on_save())
        self.bind("<Escape>", lambda _event: self._on_cancel())

    def _build_ui(self):
        self._setup_styles()

        header = tk.Frame(self, bg=BG)
        header.pack(fill=tk.X, padx=18, pady=(18, 10))

        tk.Label(
            header,
            text="收入与支出",
            bg=BG,
            fg=FG,
            font=("Microsoft YaHei UI", 18, "bold"),
        ).pack(side=tk.LEFT)

        tk.Label(
            header,
            text="调整后会实时预览，保存后生效",
            bg=BG,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
        ).pack(side=tk.LEFT, padx=(12, 0), pady=(5, 0))

        self._make_button(
            header,
            "+ 添加项目",
            self._add_item,
            bg=HIGHLIGHT,
            fg="#3f4a56",
            active_bg="#b7cbb6",
            bold=True,
        ).pack(side=tk.RIGHT)

        self._make_button(
            header,
            "保存",
            self._on_save,
            bg="#d8c3a5",
            fg="#3f4a56",
            active_bg="#e3d0b8",
            bold=True,
        ).pack(side=tk.RIGHT, padx=(0, 8))

        display_panel = tk.Frame(self, bg=SURFACE, padx=14, pady=12)
        display_panel.pack(fill=tk.X, padx=18, pady=(0, 12))
        self._add_slider(display_panel, "背景透明度", self._background_opacity_var, self._on_display_change, 0)
        self._add_slider(display_panel, "字体透明度", self._font_opacity_var, self._on_display_change, 1)
        self._add_color_row(display_panel, 2)
        self._add_topmost_row(display_panel, 3)

        outer = tk.Frame(self, bg=BG)
        outer.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 12))

        self._canvas = tk.Canvas(outer, bg=BG, bd=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=self._canvas.yview)
        self._scroll_frame = tk.Frame(self._canvas, bg=BG)

        self._scroll_frame.bind(
            "<Configure>",
            lambda _event: self._canvas.configure(scrollregion=self._canvas.bbox("all")),
        )
        self._canvas.create_window((0, 0), window=self._scroll_frame, anchor="nw", tags="inner")
        self._canvas.configure(yscrollcommand=scrollbar.set)
        self._canvas.bind("<Configure>", lambda event: self._canvas.itemconfig("inner", width=event.width))

        self._canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        def _on_mousewheel(event):
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        self._canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.bind("<Destroy>", lambda _event: self._canvas.unbind_all("<MouseWheel>"))

        footer = tk.Frame(self, bg=SURFACE, padx=18, pady=12)
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        self._make_button(
            footer,
            "+ 添加项目",
            self._add_item,
            bg=HIGHLIGHT,
            fg="#3f4a56",
            active_bg="#b7cbb6",
            bold=True,
        ).pack(side=tk.LEFT)
        self._make_button(footer, "取消", self._on_cancel).pack(side=tk.RIGHT, padx=(8, 0))
        self._make_button(
            footer,
            "保存",
            self._on_save,
            bg="#d8c3a5",
            fg="#3f4a56",
            active_bg="#e3d0b8",
            bold=True,
        ).pack(side=tk.RIGHT)

    def _add_slider(self, parent, label, variable, command, row):
        tk.Label(
            parent,
            text=label,
            bg=SURFACE,
            fg=FG,
            font=("Microsoft YaHei UI", 10, "bold"),
        ).grid(row=row, column=0, sticky="w", pady=4)

        value_label = tk.Label(
            parent,
            text=f"{int(round(variable.get()))}%",
            bg=SURFACE,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
            width=5,
        )
        value_label.grid(row=row, column=2, sticky="e", padx=(10, 0))

        scale = tk.Scale(
            parent,
            from_=5 if label.startswith("背景") else 15,
            to=100,
            orient=tk.HORIZONTAL,
            variable=variable,
            command=lambda _value, vl=value_label, var=variable: command(vl, var),
            bg=SURFACE,
            fg=MUTED,
            activebackground=HIGHLIGHT,
            troughcolor=ENTRY_BG,
            highlightthickness=0,
            bd=0,
            showvalue=False,
            length=260,
            sliderrelief=tk.FLAT,
        )
        scale.grid(row=row, column=1, sticky="ew", padx=(16, 0), pady=4)
        parent.grid_columnconfigure(1, weight=1)

    def _add_color_row(self, parent, row):
        tk.Label(
            parent,
            text="字体颜色",
            bg=SURFACE,
            fg=FG,
            font=("Microsoft YaHei UI", 10, "bold"),
        ).grid(row=row, column=0, sticky="w", pady=4)

        entry = tk.Entry(
            parent,
            textvariable=self._font_color_var,
            bg=ENTRY_BG,
            fg=ENTRY_FG,
            insertbackground=FG,
            relief=tk.FLAT,
            width=12,
            font=("Microsoft YaHei UI", 10),
        )
        entry.grid(row=row, column=1, sticky="w", padx=(16, 0), pady=4, ipady=4)
        entry.bind("<KeyRelease>", lambda _event: self._on_display_change())

        swatches = tk.Frame(parent, bg=SURFACE)
        swatches.grid(row=row, column=2, sticky="e", padx=(10, 0))
        for color in ("#b5bec8", "#7d8fa3", "#d8c3a5", "#a9bfa8", "#3f4a56"):
            tk.Label(
                swatches,
                bg=color,
                width=2,
                height=1,
                cursor="hand2",
                relief=tk.FLAT,
            ).pack(side=tk.LEFT, padx=2)
            swatches.winfo_children()[-1].bind(
                "<Button-1>",
                lambda _event, c=color: self._pick_color(c),
            )

    def _add_topmost_row(self, parent, row):
        tk.Label(
            parent,
            text="窗口行为",
            bg=SURFACE,
            fg=FG,
            font=("Microsoft YaHei UI", 10, "bold"),
        ).grid(row=row, column=0, sticky="w", pady=4)

        tk.Checkbutton(
            parent,
            text="始终置顶",
            variable=self._always_on_top_var,
            command=self._on_display_change,
            bg=SURFACE,
            fg=FG,
            selectcolor=HIGHLIGHT_DARK,
            activebackground=SURFACE,
            activeforeground=FG,
            font=("Microsoft YaHei UI", 10),
        ).grid(row=row, column=1, sticky="w", padx=(16, 0), pady=4)

    def _setup_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "TCombobox",
            fieldbackground=ENTRY_BG,
            background=BTN_BG,
            foreground=ENTRY_FG,
            arrowcolor=FG,
            bordercolor=CARD_BORDER,
            lightcolor=CARD_BORDER,
            darkcolor=CARD_BORDER,
            padding=4,
        )
        style.configure(
            "Vertical.TScrollbar",
            background=BTN_BG,
            darkcolor=BG,
            lightcolor=BG,
            troughcolor=BG,
            bordercolor=BG,
            arrowcolor=MUTED,
        )

    def _make_button(self, parent, text, command, bg=BTN_BG, fg=BTN_FG, active_bg=BTN_HOVER, bold=False):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            font=("Microsoft YaHei UI", 10, "bold" if bold else "normal"),
            relief=tk.FLAT,
            bd=0,
            padx=16,
            pady=7,
            cursor="hand2",
        )

    def _pick_color(self, color):
        self._font_color_var.set(color)
        self._on_display_change()

    def _valid_color(self, color):
        return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", color.strip()))

    def _on_display_change(self, value_label=None, variable=None):
        if value_label is not None:
            value_label.configure(text=f"{int(round(variable.get()))}%")
        background_opacity = max(0.05, min(1.0, self._background_opacity_var.get() / 100))
        font_opacity = max(0.15, min(1.0, self._font_opacity_var.get() / 100))
        color = self._font_color_var.get().strip()
        if self._valid_color(color):
            self.parent.set_font_style(color=color, opacity=font_opacity)
        else:
            self.parent.set_font_style(opacity=font_opacity)
        self.parent.set_background_opacity(background_opacity)
        self.parent.set_always_on_top(self._always_on_top_var.get(), save=False)

    def _populate_items(self):
        for item in self.config.get_items():
            self._add_item_card(item)
        if not self._item_frames:
            self._add_item()

    def _normalize_item(self, item: dict) -> tuple[str, str]:
        kind = item.get("kind")
        period = item.get("period")
        if kind in ITEM_KINDS and period in ITEM_PERIODS:
            return kind, period
        legacy_type = item.get("type", "monthly_salary")
        if legacy_type == "annual_income":
            return "income", "year"
        if legacy_type == "monthly_expense":
            return "expense", "month"
        if legacy_type == "annual_expense":
            return "expense", "year"
        return "income", "month"

    def _add_item_card(self, item: dict):
        border = tk.Frame(self._scroll_frame, bg=CARD_BORDER, bd=0, highlightthickness=0)
        border.pack(fill=tk.X, padx=(0, 8), pady=6)

        card = tk.Frame(border, bg=CARD_BG, bd=0, highlightthickness=0, padx=14, pady=12)
        card.pack(fill=tk.X, padx=1, pady=1)

        row1 = tk.Frame(card, bg=CARD_BG)
        row1.pack(fill=tk.X)

        kind_keys = list(ITEM_KINDS.keys())
        kind_display = [ITEM_KINDS[k] for k in kind_keys]
        period_keys = list(ITEM_PERIODS.keys())
        period_display = [ITEM_PERIODS[k] for k in period_keys]
        default_kind, default_period = self._normalize_item(item)
        kind_var = tk.StringVar(value=ITEM_KINDS[default_kind])
        period_var = tk.StringVar(value=ITEM_PERIODS[default_period])

        ttk.Combobox(row1, textvariable=kind_var, values=kind_display, state="readonly", width=7).pack(side=tk.LEFT)
        ttk.Combobox(row1, textvariable=period_var, values=period_display, state="readonly", width=7).pack(side=tk.LEFT, padx=(8, 0))

        name_var = tk.StringVar(value=item.get("name", ""))
        self._labeled_entry(row1, "名称", name_var, width=16, padx=(14, 0))

        amount_var = tk.StringVar(value=str(item.get("amount", 0)))
        self._labeled_entry(row1, "金额", amount_var, width=12, padx=(12, 0))

        delete_btn = tk.Label(
            row1,
            text="删除",
            fg=BTN_DANGER,
            bg=CARD_BG,
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            padx=8,
        )
        delete_btn.pack(side=tk.RIGHT)

        enabled_var = tk.BooleanVar(value=item.get("enabled", True))
        tk.Checkbutton(
            row1,
            text="启用",
            variable=enabled_var,
            bg=CARD_BG,
            fg=FG,
            selectcolor=HIGHLIGHT_DARK,
            activebackground=CARD_BG,
            activeforeground=FG,
            font=("Microsoft YaHei UI", 9),
        ).pack(side=tk.RIGHT, padx=(0, 8))

        delete_btn.bind("<Button-1>", lambda _event, b=border: self._remove_card(b))

        self._item_frames.append(
            {
                "frame": border,
                "item_id": item.get("id", ""),
                "kind_var": kind_var,
                "kind_keys": kind_keys,
                "kind_display": kind_display,
                "period_var": period_var,
                "period_keys": period_keys,
                "period_display": period_display,
                "name_var": name_var,
                "amount_var": amount_var,
                "enabled_var": enabled_var,
            }
        )
        self._update_scroll()

    def _labeled_entry(self, parent, label, variable, width, padx=(0, 0)):
        group = tk.Frame(parent, bg=parent["bg"])
        group.pack(side=tk.LEFT, padx=padx)
        tk.Label(group, text=label, bg=parent["bg"], fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT, padx=(0, 6))
        entry = tk.Entry(
            group,
            textvariable=variable,
            bg=ENTRY_BG,
            fg=ENTRY_FG,
            insertbackground=FG,
            relief=tk.FLAT,
            width=width,
            font=("Microsoft YaHei UI", 10),
        )
        entry.pack(side=tk.LEFT, ipady=4)
        return entry

    def _time_group(self, parent, label, hour_var, minute_var, padx=(0, 0)):
        group = tk.Frame(parent, bg=parent["bg"])
        group.pack(side=tk.LEFT, padx=padx)
        tk.Label(group, text=label, bg=parent["bg"], fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(side=tk.LEFT, padx=(0, 6))
        for variable in (hour_var, minute_var):
            tk.Entry(
                group,
                textvariable=variable,
                bg=ENTRY_BG,
                fg=ENTRY_FG,
                insertbackground=FG,
                relief=tk.FLAT,
                width=3,
                justify=tk.CENTER,
                font=("Microsoft YaHei UI", 10),
            ).pack(side=tk.LEFT, ipady=4)
            if variable is hour_var:
                tk.Label(group, text=":", bg=parent["bg"], fg=MUTED, font=("Microsoft YaHei UI", 10, "bold")).pack(side=tk.LEFT, padx=2)

    def _update_scroll(self):
        self._scroll_frame.update_idletasks()
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _add_item(self):
        self._add_item_card(
            {
                "id": "",
                "kind": "income",
                "period": "month",
                "name": f"项目 {len(self._item_frames) + 1}",
                "amount": 0.0,
                "enabled": True,
            }
        )

    def _remove_card(self, card_frame):
        self._item_frames = [cd for cd in self._item_frames if cd["frame"] is not card_frame]
        card_frame.destroy()
        self._update_scroll()

    def _collect_items(self) -> list[dict]:
        items = []
        for cd in self._item_frames:
            try:
                name = cd["name_var"].get().strip()
                amount_str = cd["amount_var"].get().strip()
                if not name:
                    name = f"项目 {len(items) + 1}"
                if not amount_str:
                    amount_str = "0"
                kind_text = cd["kind_var"].get()
                kind_idx = cd["kind_display"].index(kind_text) if kind_text in cd["kind_display"] else 0
                kind = cd["kind_keys"][kind_idx]
                period_text = cd["period_var"].get()
                period_idx = cd["period_display"].index(period_text) if period_text in cd["period_display"] else 1
                period = cd["period_keys"][period_idx]
                item = {
                    "kind": kind,
                    "period": period,
                    "name": name,
                    "amount": float(amount_str),
                    "enabled": cd["enabled_var"].get(),
                }
                if cd["item_id"]:
                    item["id"] = cd["item_id"]
                else:
                    import uuid

                    item["id"] = uuid.uuid4().hex[:8]
                items.append(item)
            except (ValueError, tk.TclError):
                messagebox.showwarning("输入错误", f"项目“{cd['name_var'].get()}”的数值格式不正确，已跳过。")
        return items

    def _on_save(self):
        color = self._font_color_var.get().strip()
        if not self._valid_color(color):
            messagebox.showwarning("颜色格式错误", "字体颜色请填写 #RRGGBB，例如 #d8c3a5。")
            return
        items = self._collect_items()
        if not items:
            messagebox.showwarning("提示", "没有可保存的项目，请先添加并填写项目信息。")
            return

        self.config.data["items"] = items
        self.config.data.setdefault("display", {})
        self.config.data["display"]["opacity"] = round(self._background_opacity_var.get() / 100, 2)
        self.config.data["display"]["font_opacity"] = round(self._font_opacity_var.get() / 100, 2)
        self.config.data["display"]["font_color"] = color
        self.config.data["display"]["always_on_top"] = self._always_on_top_var.get()
        self.config.save()
        self.calculator.rebuild(self.config.get_items())
        self.parent._apply_display_settings(save=False)
        messagebox.showinfo("成功", f"已保存 {len(items)} 个项目。")
        self.destroy()

    def _on_cancel(self):
        self.parent.set_background_opacity(self._original_background_opacity)
        self.parent.set_font_style(color=self._original_font_color, opacity=self._original_font_opacity)
        self.parent.set_always_on_top(self._original_always_on_top, save=False)
        self.destroy()
