"""Configuration manager - JSON read/write with defaults."""

import json
import os
import uuid
from typing import Any


DEFAULT_CONFIG = {
    "version": "1.0",
    "items": [],
    "display": {
        "decimal_places": 2,
        "theme": "apple",
        "opacity": 1.0,
        "font_opacity": 1.0,
        "font_color": "#d8c3a5",
        "font_scale": 1.0,
        "always_on_top": True,
        "window_x": None,
        "window_y": None,
        "window_width": None,
        "window_height": None,
        "manual_width": False,
        "manual_height": False,
    },
}

ITEM_DEFAULTS = {
    "income": {"frequency": "month", "range_type": "all"},
    "expense": {"frequency": "month", "range_type": "all"},
}

ITEM_KINDS = {
    "income": "收入",
    "expense": "支出",
}

ITEM_PERIODS = {
    "day": "每天",
    "week": "每周",
    "month": "每月",
    "quarter": "每季度",
    "year": "每年",
}

ITEM_RANGE_TYPES = {
    "all": "全部周期",
    "workdays": "工作日",
    "holidays": "节假日",
}


class ConfigManager:
    def __init__(self, config_path: str):
        self.config_path = config_path
        self.data = self._load_or_create()

    def _load_or_create(self) -> dict:
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                merged = {**DEFAULT_CONFIG, **data}
                merged["display"] = {**DEFAULT_CONFIG["display"], **data.get("display", {})}
                return merged
            except (json.JSONDecodeError, KeyError):
                pass
        return self._create_default()

    def _create_default(self) -> dict:
        data = json.loads(json.dumps(DEFAULT_CONFIG))
        self._save(data)
        return data

    def _save(self, data: dict | None = None) -> None:
        if data is None:
            data = self.data
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save(self) -> None:
        self._save()

    def get_items(self) -> list[dict]:
        return self.data.get("items", [])

    def get_display(self) -> dict:
        return self.data.get("display", DEFAULT_CONFIG["display"])

    def add_item(self, item_type: str, name: str, amount: float, extra: dict | None = None) -> str:
        item_id = uuid.uuid4().hex[:8]
        item = {
            "id": item_id,
            "kind": item_type,
            "name": name,
            "amount": amount,
            "enabled": True,
        }
        defaults = ITEM_DEFAULTS.get(item_type, {})
        if defaults:
            item.update(defaults)
        if extra:
            item.update(extra)
        self.data["items"].append(item)
        self._save()
        return item_id

    def update_item(self, item_id: str, updates: dict) -> None:
        for item in self.data["items"]:
            if item["id"] == item_id:
                item.update(updates)
                self._save()
                return

    def remove_item(self, item_id: str) -> None:
        self.data["items"] = [i for i in self.data["items"] if i["id"] != item_id]
        self._save()

    def update_display(self, key: str, value: Any) -> None:
        self.data["display"][key] = value
        self._save()
