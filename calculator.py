"""Earnings calculation engine.

Complete per-second income/expense calculation logic.

Pipeline for each item:
  ① Determine current period boundaries based on frequency
  ② Enumerate days in period → filter by effective range → filter by range_type
     → get participating_days count
  ③ daily_avg = amount / participating_days
  ④ daily_seconds = (work_end - work_start) * 3600, or 86400
  ⑤ rate_per_second = daily_avg / daily_seconds * sign
  ⑥ today_accumulated = rate_per_second * elapsed_work_seconds_today
     (0 if today is not a participating day)
"""

from datetime import datetime, timedelta, date
from calendar import monthrange


# ── Constants ─────────────────────────────────────────────────────────

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 86400


# ── EarningsCalculator ───────────────────────────────────────────────

class EarningsCalculator:
    """Main calculator that manages items and computes real-time earnings."""

    def __init__(self):
        self._rates: dict[str, float] = {}  # item_id → rate_per_second
        self._items: list[dict] = []

    def rebuild(self, items: list[dict], now: datetime | None = None) -> None:
        """Rebuild all rates from the given item list."""
        self._items = items
        self._rates.clear()
        if now is None:
            now = datetime.now()
        for item in items:
            if not item.get("enabled", True):
                continue
            item_id = item.get("id", str(id(item)))
            self._rates[item_id] = _compute_rate(item, now)

    def get_daily_total(self, now: datetime | None = None) -> float:
        """Get total accumulated amount for today across all active items."""
        return self.get_daily_breakdown(now)["net_total"]

    def get_daily_breakdown(self, now: datetime | None = None) -> dict:
        """Get per-item breakdown of today's income and expense."""
        if now is None:
            now = datetime.now()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)

        income_items = []
        expense_items = []
        income_total = 0.0
        expense_total = 0.0

        for item in self._items:
            if not item.get("enabled", True):
                continue
            if not _is_item_active(item, now):
                continue
            if not _is_participating_day(now.date(), item.get("range_type", "all")):
                continue
            item_id = item.get("id", str(id(item)))
            rate = _compute_rate(item, now)
            elapsed = _get_elapsed_work_seconds(item, now, midnight)
            amount = rate * elapsed

            displayed_amount = round(abs(amount), 2)
            entry = {
                "id": item_id,
                "name": item.get("name", "未命名"),
                "amount": displayed_amount,
            }
            if amount >= 0:
                income_total += displayed_amount
                income_items.append(entry)
            else:
                expense_total += displayed_amount
                expense_items.append(entry)

        return {
            "net_total": round(income_total - expense_total, 2),
            "income_total": round(income_total, 2),
            "expense_total": round(expense_total, 2),
            "income_items": income_items,
            "expense_items": expense_items,
        }

    def get_active_rates(self, now: datetime | None = None) -> dict[str, float]:
        """Return per-second rates for all currently active items."""
        if now is None:
            now = datetime.now()
        result = {}
        for item in self._items:
            if not item.get("enabled", True):
                continue
            if not _is_item_active(item, now):
                continue
            if not _is_participating_day(now.date(), item.get("range_type", "all")):
                continue
            item_id = item.get("id", str(id(item)))
            rate = _compute_rate(item, now)
            result[item_id] = rate
        return result

    def get_current_rates(self, now: datetime | None = None) -> dict[str, float]:
        """Return rates for items that are accruing money at this exact moment."""
        if now is None:
            now = datetime.now()
        result = {}
        for item in self._items:
            if not item.get("enabled", True):
                continue
            if not _is_item_active(item, now):
                continue
            if not _is_participating_day(now.date(), item.get("range_type", "all")):
                continue
            if not _is_within_work_window(item, now):
                continue
            item_id = item.get("id", str(id(item)))
            result[item_id] = _compute_rate(item, now)
        return result


# ── Active Range Check ───────────────────────────────────────────────

def _is_item_active(item: dict, now: datetime) -> bool:
    """Check if item is within its effective time range (start_time ~ end_time)."""
    start_time = item.get("start_time")
    end_time = item.get("end_time")

    if start_time:
        start_dt = datetime.fromisoformat(start_time)
        if now < start_dt:
            return False

    if end_time:
        end_dt = datetime.fromisoformat(end_time)
        if now > end_dt:
            return False

    return True


# ── Period Boundary ──────────────────────────────────────────────────

def _get_period_range(frequency: str, now: datetime) -> tuple[datetime, datetime]:
    """Get the start and end of the current period based on frequency.

    Returns:
        (period_start, period_end) where both are datetime objects.
    """
    if frequency == "day":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        return start, end

    elif frequency == "week":
        # Week starts on Monday
        days_since_monday = now.weekday()
        start = (now - timedelta(days=days_since_monday)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        end = start + timedelta(days=7)
        return start, end

    elif frequency == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        _, days_in_month = monthrange(now.year, now.month)
        end = start + timedelta(days=days_in_month)
        return start, end

    elif frequency == "quarter":
        quarter_month = ((now.month - 1) // 3) * 3 + 1
        start = now.replace(month=quarter_month, day=1, hour=0, minute=0, second=0, microsecond=0)
        # Next quarter start
        next_quarter_month = quarter_month + 3
        if next_quarter_month > 12:
            end = datetime(now.year + 1, 1, 1)
        else:
            end = datetime(now.year, next_quarter_month, 1)
        return start, end

    elif frequency == "year":
        start = datetime(now.year, 1, 1)
        end = datetime(now.year + 1, 1, 1)
        return start, end

    else:
        # Default to month
        return _get_period_range("month", now)


# ── Day Classification ───────────────────────────────────────────────

def _is_workday(d: date) -> bool:
    """Monday(0) ~ Friday(4) are workdays."""
    return d.weekday() < 5


def _is_holiday(d: date) -> bool:
    """Saturday(5) and Sunday(6) are holidays."""
    return d.weekday() >= 5


def _is_participating_day(d: date, range_type: str) -> bool:
    """Check if a day participates based on range_type."""
    if range_type == "workdays":
        return _is_workday(d)
    elif range_type == "holidays":
        return _is_holiday(d)
    else:  # "all"
        return True


# ── Count Participating Days ─────────────────────────────────────────

def _count_participating_days(
    item: dict,
    period_start: datetime,
    period_end: datetime,
) -> int:
    """Count days within the period that:
    1. Fall within the item's effective range [start_time, end_time]
    2. Match the item's range_type (all/workdays/holidays)

    Daily items follow the same filtering rules as every other frequency.
    """
    range_type = item.get("range_type", "all")

    # Parse effective range
    eff_start = None
    eff_end = None
    if item.get("start_time"):
        eff_start = datetime.fromisoformat(item["start_time"]).date()
    if item.get("end_time"):
        eff_end = datetime.fromisoformat(item["end_time"]).date()

    # Enumerate days in the period
    current_date = period_start.date()
    end_date = period_end.date()

    count = 0
    while current_date < end_date:
        # Check effective range
        in_range = True
        if eff_start and current_date < eff_start:
            in_range = False
        if eff_end and current_date > eff_end:
            in_range = False

        # Check range_type
        if in_range and _is_participating_day(current_date, range_type):
            count += 1

        current_date += timedelta(days=1)

    return count


# ── Daily Work Seconds ───────────────────────────────────────────────

def _get_daily_work_seconds(item: dict) -> float:
    """Get the number of participating seconds per day.

    If work_start and work_end are defined, returns (work_end - work_start) * 3600.
    Otherwise returns 86400 (full day).
    """
    work_start = item.get("work_start")
    work_end = item.get("work_end")
    if work_start is not None and work_end is not None:
        return max(0.0, (float(work_end) - float(work_start)) * SECONDS_PER_HOUR)
    return float(SECONDS_PER_DAY)


# ── Elapsed Work Seconds Today ───────────────────────────────────────

def _get_elapsed_work_seconds(item: dict, now: datetime, midnight: datetime) -> float:
    """Calculate how many seconds have elapsed within today's work window.

    If the item has work_start/work_end, clamps elapsed time to that window.
    Otherwise returns total seconds since midnight.
    """
    effective_start = midnight
    effective_end = now
    if item.get("start_time"):
        effective_start = max(effective_start, datetime.fromisoformat(item["start_time"]))
    if item.get("end_time"):
        effective_end = min(effective_end, datetime.fromisoformat(item["end_time"]))
    if effective_end <= effective_start:
        return 0.0

    work_start = item.get("work_start")
    work_end = item.get("work_end")
    if work_start is not None and work_end is not None:
        start_seconds = round(float(work_start) * SECONDS_PER_HOUR)
        end_seconds = round(float(work_end) * SECONDS_PER_HOUR)
        work_window_start = midnight + timedelta(seconds=start_seconds)
        work_window_end = midnight + timedelta(seconds=end_seconds)
        effective_start = max(effective_start, work_window_start)
        effective_end = min(effective_end, work_window_end)
        return max(0.0, (effective_end - effective_start).total_seconds())

    return max(0.0, (effective_end - effective_start).total_seconds())


def _is_within_work_window(item: dict, now: datetime) -> bool:
    """Return whether an item is accumulating inside its optional daily window."""
    work_start = item.get("work_start")
    work_end = item.get("work_end")
    if work_start is None or work_end is None:
        return True
    current_seconds = (
        now.hour * SECONDS_PER_HOUR
        + now.minute * SECONDS_PER_MINUTE
        + now.second
        + now.microsecond / 1_000_000
    )
    start_seconds = float(work_start) * SECONDS_PER_HOUR
    end_seconds = float(work_end) * SECONDS_PER_HOUR
    return start_seconds <= current_seconds < end_seconds


# ── Compute Per-Second Rate ──────────────────────────────────────────

def _compute_rate(item: dict, now: datetime | None = None) -> float:
    """Compute the per-second rate for an item.

    Steps:
    ① Get current period boundaries
    ② Count participating days in period (filtered by effective range + range_type)
    ③ daily_avg = amount / participating_days
    ④ daily_seconds = work hours in seconds (or 86400)
    ⑤ rate = daily_avg / daily_seconds * sign

    Returns 0.0 if participating_days or daily_seconds is 0.
    """
    if now is None:
        now = datetime.now()
    if not _is_item_active(item, now):
        return 0.0

    amount = float(item.get("amount", 0))
    kind = item.get("kind", "income")

    # Step ①: Period boundaries
    frequency = item.get("frequency", item.get("period", "month"))
    period_start, period_end = _get_period_range(frequency, now)

    # Step ②: Participating days
    participating_days = _count_participating_days(item, period_start, period_end)
    if participating_days <= 0:
        return 0.0

    # Step ③: Daily average
    daily_avg = amount / participating_days

    # Step ④: Daily work seconds
    daily_seconds = _get_daily_work_seconds(item)
    if daily_seconds <= 0:
        return 0.0

    # Step ⑤: Per-second rate with sign
    rate = daily_avg / daily_seconds
    sign = -1.0 if kind == "expense" else 1.0
    return sign * rate
