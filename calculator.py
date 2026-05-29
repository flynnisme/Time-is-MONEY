"""Earnings calculation engine."""

from datetime import datetime

SECONDS_PER_YEAR = 365.25 * 24 * 3600
SECONDS_PER_MONTH = SECONDS_PER_YEAR / 12
SECONDS_PER_WEEK = 7 * 24 * 3600
SECONDS_PER_DAY = 24 * 3600


class EarningsCalculator:
    def __init__(self):
        self._rates: dict[str, float] = {}   # item_id -> rate_per_second
        self._items: list[dict] = []

    def rebuild(self, items: list[dict]) -> None:
        self._items = items
        self._rates.clear()
        for item in items:
            if not item.get("enabled", True):
                continue
            item_id = item.get("id", str(id(item)))
            self._rates[item_id] = _compute_rate(item)

    def get_daily_total(self, now: datetime | None = None) -> float:
        if now is None:
            now = datetime.now()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elapsed_total = (now - midnight).total_seconds()

        total = 0.0
        for item in self._items:
            if not item.get("enabled", True):
                continue
            item_id = item.get("id", str(id(item)))
            rate = self._rates.get(item_id, 0.0)
            total += rate * elapsed_total

        return round(total, 2)

    def get_daily_breakdown(self, now: datetime | None = None) -> dict:
        if now is None:
            now = datetime.now()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elapsed_total = (now - midnight).total_seconds()

        income_items = []
        expense_items = []
        income_total = 0.0
        expense_total = 0.0

        for item in self._items:
            if not item.get("enabled", True):
                continue
            item_id = item.get("id", str(id(item)))
            rate = self._rates.get(item_id, 0.0)
            amount = rate * elapsed_total
            entry = {
                "id": item_id,
                "name": item.get("name", "未命名"),
                "amount": round(abs(amount), 2),
            }
            if amount >= 0:
                income_total += amount
                income_items.append(entry)
            else:
                expense_total += abs(amount)
                expense_items.append(entry)

        return {
            "income_total": round(income_total, 2),
            "expense_total": round(expense_total, 2),
            "income_items": income_items,
            "expense_items": expense_items,
        }

    def get_active_rates(self, now: datetime | None = None) -> dict[str, float]:
        """Return per-second rates active right now (for debug/display)."""
        if now is None:
            now = datetime.now()
        result = {}
        for item in self._items:
            if not item.get("enabled", True):
                continue
            item_id = item.get("id", str(id(item)))
            rate = self._rates.get(item_id, 0.0)
            result[item_id] = rate
        return result


def _compute_rate(item: dict) -> float:
    amount = float(item.get("amount", 0))
    kind, period = _normalize_kind_period(item)
    seconds = {
        "week": SECONDS_PER_WEEK,
        "month": SECONDS_PER_MONTH,
        "year": SECONDS_PER_YEAR,
    }.get(period, SECONDS_PER_MONTH)
    sign = -1 if kind == "expense" else 1
    return sign * amount / seconds


def _normalize_kind_period(item: dict) -> tuple[str, str]:
    kind = item.get("kind")
    period = item.get("period")
    if kind in ("income", "expense") and period in ("week", "month", "year"):
        return kind, period

    legacy_type = item.get("type", "monthly_income")
    if legacy_type == "annual_income":
        return "income", "year"
    if legacy_type == "monthly_expense":
        return "expense", "month"
    if legacy_type == "annual_expense":
        return "expense", "year"
    return "income", "month"


def _is_workday(dt: datetime) -> bool:
    return dt.weekday() < 5


def _in_work_hours(item: dict, dt: datetime) -> bool:
    start_minutes = item["work_start_hour"] * 60 + item["work_start_minute"]
    end_minutes = item["work_end_hour"] * 60 + item["work_end_minute"]
    now_minutes = dt.hour * 60 + dt.minute
    return start_minutes <= now_minutes < end_minutes


def _work_seconds_today(item: dict, now: datetime, midnight: datetime) -> float:
    work_start = midnight.replace(
        hour=item["work_start_hour"],
        minute=item["work_start_minute"],
    )
    work_end = midnight.replace(
        hour=item["work_end_hour"],
        minute=item["work_end_minute"],
    )

    if now <= work_start:
        return 0.0
    effective_start = max(midnight, work_start)
    effective_end = min(now, work_end)
    return (effective_end - effective_start).total_seconds()
