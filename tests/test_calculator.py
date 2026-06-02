"""Tests for the earnings calculator module."""

import sys
import os
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from calculator import (
    EarningsCalculator,
    SECONDS_PER_DAY,
    SECONDS_PER_HOUR,
    SECONDS_PER_MINUTE,
    _compute_rate,
    _get_period_range,
    _get_elapsed_work_seconds,
    _get_daily_work_seconds,
    _is_within_work_window,
    _is_item_active,
    _is_workday,
    _is_holiday,
    _is_participating_day,
    _count_participating_days,
)


# ── _is_workday / _is_holiday ────────────────────────────────────────

class TestIsWorkday(unittest.TestCase):
    def test_monday(self):
        self.assertTrue(_is_workday(datetime(2024, 1, 1).date()))  # Monday

    def test_friday(self):
        self.assertTrue(_is_workday(datetime(2024, 1, 5).date()))  # Friday

    def test_saturday(self):
        self.assertFalse(_is_workday(datetime(2024, 1, 6).date()))

    def test_sunday(self):
        self.assertFalse(_is_workday(datetime(2024, 1, 7).date()))


class TestIsHoliday(unittest.TestCase):
    def test_monday(self):
        self.assertFalse(_is_holiday(datetime(2024, 1, 1).date()))

    def test_saturday(self):
        self.assertTrue(_is_holiday(datetime(2024, 1, 6).date()))

    def test_sunday(self):
        self.assertTrue(_is_holiday(datetime(2024, 1, 7).date()))


class TestIsParticipatingDay(unittest.TestCase):
    def test_all_always_true(self):
        self.assertTrue(_is_participating_day(datetime(2024, 1, 6).date(), "all"))
        self.assertTrue(_is_participating_day(datetime(2024, 1, 1).date(), "all"))

    def test_workdays(self):
        self.assertTrue(_is_participating_day(datetime(2024, 1, 1).date(), "workdays"))
        self.assertFalse(_is_participating_day(datetime(2024, 1, 6).date(), "workdays"))

    def test_holidays(self):
        self.assertFalse(_is_participating_day(datetime(2024, 1, 1).date(), "holidays"))
        self.assertTrue(_is_participating_day(datetime(2024, 1, 6).date(), "holidays"))


# ── _is_item_active ──────────────────────────────────────────────────

class TestIsItemActive(unittest.TestCase):
    def test_no_constraints(self):
        self.assertTrue(_is_item_active({}, datetime(2024, 6, 15)))

    def test_before_start(self):
        item = {"start_time": "2024-06-01T00:00:00"}
        self.assertFalse(_is_item_active(item, datetime(2024, 5, 31)))

    def test_after_start(self):
        item = {"start_time": "2024-06-01T00:00:00"}
        self.assertTrue(_is_item_active(item, datetime(2024, 6, 15)))

    def test_before_end(self):
        item = {"end_time": "2024-12-31T23:59:59"}
        self.assertTrue(_is_item_active(item, datetime(2024, 6, 15)))

    def test_after_end(self):
        item = {"end_time": "2024-06-01T00:00:00"}
        self.assertFalse(_is_item_active(item, datetime(2024, 12, 31)))

    def test_within_range(self):
        item = {"start_time": "2024-01-01T00:00:00", "end_time": "2024-12-31T23:59:59"}
        self.assertTrue(_is_item_active(item, datetime(2024, 6, 15)))


# ── _get_period_range ────────────────────────────────────────────────

class TestGetPeriodRange(unittest.TestCase):
    def test_day(self):
        now = datetime(2024, 3, 15, 14, 30)
        start, end = _get_period_range("day", now)
        self.assertEqual(start, datetime(2024, 3, 15))
        self.assertEqual(end, datetime(2024, 3, 16))

    def test_week(self):
        # 2024-01-15 is a Monday
        now = datetime(2024, 1, 17, 12, 0)  # Wednesday
        start, end = _get_period_range("week", now)
        self.assertEqual(start, datetime(2024, 1, 15))  # Monday
        self.assertEqual(end, datetime(2024, 1, 22))    # Next Monday

    def test_month_january(self):
        now = datetime(2024, 1, 15)
        start, end = _get_period_range("month", now)
        self.assertEqual(start, datetime(2024, 1, 1))
        self.assertEqual(end, datetime(2024, 2, 1))

    def test_month_february_leap(self):
        now = datetime(2024, 2, 15)
        start, end = _get_period_range("month", now)
        self.assertEqual(start, datetime(2024, 2, 1))
        self.assertEqual(end, datetime(2024, 3, 1))

    def test_quarter_q1(self):
        now = datetime(2024, 2, 15)
        start, end = _get_period_range("quarter", now)
        self.assertEqual(start, datetime(2024, 1, 1))
        self.assertEqual(end, datetime(2024, 4, 1))

    def test_quarter_q4(self):
        now = datetime(2024, 11, 15)
        start, end = _get_period_range("quarter", now)
        self.assertEqual(start, datetime(2024, 10, 1))
        self.assertEqual(end, datetime(2025, 1, 1))

    def test_year(self):
        now = datetime(2024, 6, 15)
        start, end = _get_period_range("year", now)
        self.assertEqual(start, datetime(2024, 1, 1))
        self.assertEqual(end, datetime(2025, 1, 1))


# ── _count_participating_days ────────────────────────────────────────

class TestCountParticipatingDays(unittest.TestCase):
    def test_day_frequency_always_one(self):
        item = {"frequency": "day"}
        period_start = datetime(2024, 1, 15)
        period_end = datetime(2024, 1, 16)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 1)

    def test_day_frequency_respects_day_filter(self):
        item = {"frequency": "day", "range_type": "workdays"}
        period_start = datetime(2024, 1, 6)  # Saturday
        period_end = datetime(2024, 1, 7)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 0)

    def test_week_all_days(self):
        item = {"frequency": "week", "range_type": "all"}
        # 2024-01-15 Monday to 2024-01-22 Monday = 7 days
        period_start = datetime(2024, 1, 15)
        period_end = datetime(2024, 1, 22)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 7)

    def test_week_workdays(self):
        item = {"frequency": "week", "range_type": "workdays"}
        period_start = datetime(2024, 1, 15)
        period_end = datetime(2024, 1, 22)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 5)

    def test_week_holidays(self):
        item = {"frequency": "week", "range_type": "holidays"}
        period_start = datetime(2024, 1, 15)
        period_end = datetime(2024, 1, 22)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 2)

    def test_month_all_january_2024(self):
        item = {"frequency": "month", "range_type": "all"}
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 31)

    def test_month_workdays_january_2024(self):
        item = {"frequency": "month", "range_type": "workdays"}
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 23)

    def test_month_holidays_january_2024(self):
        item = {"frequency": "month", "range_type": "holidays"}
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 8)

    def test_workdays_plus_holidays_equal_total(self):
        item_all = {"frequency": "month", "range_type": "all"}
        item_work = {"frequency": "month", "range_type": "workdays"}
        item_holi = {"frequency": "month", "range_type": "holidays"}
        ps, pe = datetime(2024, 3, 1), datetime(2024, 4, 1)
        self.assertEqual(
            _count_participating_days(item_all, ps, pe),
            _count_participating_days(item_work, ps, pe) + _count_participating_days(item_holi, ps, pe),
        )

    def test_effective_range_filters_days(self):
        """Item starts on Jan 15, so only Jan 15-31 should count."""
        item = {
            "frequency": "month",
            "range_type": "all",
            "start_time": "2024-01-15T00:00:00",
        }
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        # Jan 15 to Jan 31 = 17 days
        self.assertEqual(_count_participating_days(item, period_start, period_end), 17)

    def test_effective_range_end_filters_days(self):
        """Item ends on Jan 15, so only Jan 1-15 should count."""
        item = {
            "frequency": "month",
            "range_type": "all",
            "end_time": "2024-01-15T00:00:00",
        }
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        # Jan 1 to Jan 15 = 15 days
        self.assertEqual(_count_participating_days(item, period_start, period_end), 15)

    def test_effective_range_both(self):
        """Item active Jan 10-20."""
        item = {
            "frequency": "month",
            "range_type": "all",
            "start_time": "2024-01-10T00:00:00",
            "end_time": "2024-01-20T00:00:00",
        }
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        # Jan 10 to Jan 20 = 11 days
        self.assertEqual(_count_participating_days(item, period_start, period_end), 11)

    def test_effective_range_outside_period(self):
        """Item starts after the period ends."""
        item = {
            "frequency": "month",
            "range_type": "all",
            "start_time": "2024-02-15T00:00:00",
        }
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2024, 2, 1)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 0)

    def test_year_workdays_2024(self):
        item = {"frequency": "year", "range_type": "workdays"}
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2025, 1, 1)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 262)

    def test_year_holidays_2024(self):
        item = {"frequency": "year", "range_type": "holidays"}
        period_start = datetime(2024, 1, 1)
        period_end = datetime(2025, 1, 1)
        self.assertEqual(_count_participating_days(item, period_start, period_end), 104)


# ── _get_daily_work_seconds ──────────────────────────────────────────

class TestGetDailyWorkSeconds(unittest.TestCase):
    def test_no_work_hours(self):
        self.assertEqual(_get_daily_work_seconds({}), SECONDS_PER_DAY)

    def test_with_work_hours(self):
        item = {"work_start": 9.0, "work_end": 17.0}
        self.assertEqual(_get_daily_work_seconds(item), 8 * SECONDS_PER_HOUR)

    def test_with_half_hour(self):
        item = {"work_start": 8.5, "work_end": 17.5}
        self.assertEqual(_get_daily_work_seconds(item), 9 * SECONDS_PER_HOUR)

    def test_with_quarter_hour(self):
        item = {"work_start": 8.75, "work_end": 17.75}
        self.assertEqual(_get_daily_work_seconds(item), 9 * SECONDS_PER_HOUR)


# ── _get_elapsed_work_seconds ────────────────────────────────────────

class TestGetElapsedWorkSeconds(unittest.TestCase):
    def test_no_work_hours(self):
        midnight = datetime(2024, 1, 15)
        now = datetime(2024, 1, 15, 12, 0, 0)
        self.assertEqual(_get_elapsed_work_seconds({}, now, midnight), 12 * SECONDS_PER_HOUR)

    def test_before_work_hours(self):
        item = {"work_start": 9.0, "work_end": 17.5}
        midnight = datetime(2024, 1, 15)
        now = datetime(2024, 1, 15, 8, 0, 0)
        self.assertEqual(_get_elapsed_work_seconds(item, now, midnight), 0)

    def test_during_work_hours(self):
        item = {"work_start": 9.0, "work_end": 17.5}
        midnight = datetime(2024, 1, 15)
        now = datetime(2024, 1, 15, 13, 0, 0)
        self.assertAlmostEqual(_get_elapsed_work_seconds(item, now, midnight), 4 * SECONDS_PER_HOUR)

    def test_after_work_hours(self):
        item = {"work_start": 9.0, "work_end": 17.5}
        midnight = datetime(2024, 1, 15)
        now = datetime(2024, 1, 15, 18, 0, 0)
        self.assertAlmostEqual(_get_elapsed_work_seconds(item, now, midnight), 8.5 * SECONDS_PER_HOUR)

    def test_work_hours_with_minutes(self):
        # 8:30 to 17:15
        item = {"work_start": 8.5, "work_end": 17.25}
        midnight = datetime(2024, 1, 15)
        now = datetime(2024, 1, 15, 12, 0, 0)
        # 12:00 - 8:30 = 3.5 hours
        self.assertAlmostEqual(_get_elapsed_work_seconds(item, now, midnight), 3.5 * SECONDS_PER_HOUR)

    def test_effective_range_starts_during_today(self):
        item = {"start_time": "2024-01-15T10:00:00"}
        midnight = datetime(2024, 1, 15)
        now = datetime(2024, 1, 15, 12, 0, 0)
        self.assertEqual(_get_elapsed_work_seconds(item, now, midnight), 2 * SECONDS_PER_HOUR)


# ── _compute_rate ────────────────────────────────────────────────────

class TestIsWithinWorkWindow(unittest.TestCase):
    def test_item_without_work_hours_is_always_current(self):
        self.assertTrue(_is_within_work_window({}, datetime(2024, 1, 15, 23, 0)))

    def test_item_is_current_only_inside_work_hours(self):
        item = {"work_start": 9.0, "work_end": 17.0}
        self.assertFalse(_is_within_work_window(item, datetime(2024, 1, 15, 8, 59)))
        self.assertTrue(_is_within_work_window(item, datetime(2024, 1, 15, 9, 0)))
        self.assertTrue(_is_within_work_window(item, datetime(2024, 1, 15, 16, 59)))
        self.assertFalse(_is_within_work_window(item, datetime(2024, 1, 15, 17, 0)))


class TestComputeRate(unittest.TestCase):
    def test_daily_income(self):
        item = {
            "amount": 100,
            "kind": "income",
            "frequency": "day",
            "range_type": "all",
        }
        now = datetime(2024, 1, 15, 12, 0)
        rate = _compute_rate(item, now)
        expected = 100 / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)

    def test_monthly_income_all_days_january(self):
        item = {
            "amount": 3100,
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
        }
        now = datetime(2024, 1, 15, 12, 0)
        rate = _compute_rate(item, now)
        # 31 days in Jan, daily_avg = 100, rate = 100/86400
        expected = (3100 / 31) / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)

    def test_monthly_income_workdays(self):
        item = {
            "amount": 10000,
            "kind": "income",
            "frequency": "month",
            "range_type": "workdays",
        }
        now = datetime(2024, 1, 15, 12, 0)
        rate = _compute_rate(item, now)
        # Jan 2024: 23 workdays
        expected = (10000 / 23) / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)

    def test_expense_is_negative(self):
        item = {
            "amount": 100,
            "kind": "expense",
            "frequency": "day",
            "range_type": "all",
        }
        now = datetime(2024, 1, 15)
        rate = _compute_rate(item, now)
        self.assertLess(rate, 0)

    def test_zero_amount(self):
        item = {"amount": 0, "kind": "income", "frequency": "month"}
        now = datetime(2024, 1, 15)
        self.assertEqual(_compute_rate(item, now), 0.0)

    def test_with_work_hours(self):
        item = {
            "amount": 10000,
            "kind": "income",
            "frequency": "month",
            "range_type": "workdays",
            "work_start": 9.0,
            "work_end": 17.0,
        }
        now = datetime(2024, 1, 15, 12, 0)
        rate = _compute_rate(item, now)
        # 23 workdays in Jan 2024, daily_work = 8h = 28800s
        daily_avg = 10000 / 23
        daily_seconds = 8 * SECONDS_PER_HOUR
        expected = daily_avg / daily_seconds
        self.assertAlmostEqual(rate, expected, places=8)

    def test_effective_range_reduces_days(self):
        """Item starts Jan 15, so fewer days → higher daily average."""
        item = {
            "amount": 1700,
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
            "start_time": "2024-01-15T00:00:00",
        }
        now = datetime(2024, 1, 20, 12, 0)
        rate = _compute_rate(item, now)
        # Jan 15-31 = 17 days, daily_avg = 1700/17 = 100
        expected = 100 / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)

    def test_effective_range_outside_period_zero(self):
        """Item starts after the period → 0 participating days → rate 0."""
        item = {
            "amount": 10000,
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
            "start_time": "2024-02-15T00:00:00",
        }
        now = datetime(2024, 1, 20, 12, 0)
        self.assertEqual(_compute_rate(item, now), 0.0)

    def test_weekly_income(self):
        item = {
            "amount": 700,
            "kind": "income",
            "frequency": "week",
            "range_type": "all",
        }
        now = datetime(2024, 1, 17, 12, 0)  # Wednesday
        rate = _compute_rate(item, now)
        # 7 days in week, daily_avg = 100
        expected = 100 / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)

    def test_yearly_income(self):
        item = {
            "amount": 36600,
            "kind": "income",
            "frequency": "year",
            "range_type": "all",
        }
        now = datetime(2024, 6, 15, 12, 0)  # 2024 is leap year = 366 days
        rate = _compute_rate(item, now)
        # daily_avg = 36600/366 = 100
        expected = 100 / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)

    def test_quarterly_income(self):
        item = {
            "amount": 9100,
            "kind": "income",
            "frequency": "quarter",
            "range_type": "all",
        }
        now = datetime(2024, 2, 15, 12, 0)  # Q1 2024: Jan(31)+Feb(29)+Mar(31) = 91 days
        rate = _compute_rate(item, now)
        # daily_avg = 9100/91 = 100
        expected = 100 / SECONDS_PER_DAY
        self.assertAlmostEqual(rate, expected, places=8)


# ── EarningsCalculator ───────────────────────────────────────────────

class TestEarningsCalculator(unittest.TestCase):
    def setUp(self):
        self.calc = EarningsCalculator()

    def test_empty(self):
        self.assertEqual(self.calc.get_daily_total(), 0.0)

    def test_single_monthly_income(self):
        now = datetime(2024, 1, 15, 12, 0, 0)
        items = [{
            "id": "sal",
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
            "name": "工资",
            "amount": 3100,
            "enabled": True,
        }]
        self.calc.rebuild(items, now)
        total = self.calc.get_daily_total(now)
        # 31 days in Jan, daily_avg = 100, rate = 100/86400
        # elapsed = 43200 (noon), earned = 100/86400 * 43200 = 50
        self.assertAlmostEqual(total, 50.0, places=1)

    def test_disabled_item_ignored(self):
        now = datetime(2024, 1, 15, 12, 0)
        items = [{
            "id": "sal",
            "kind": "income",
            "frequency": "day",
            "amount": 100,
            "enabled": False,
        }]
        self.calc.rebuild(items, now)
        self.assertEqual(self.calc.get_daily_total(now), 0.0)

    def test_inactive_item_ignored(self):
        now = datetime(2024, 1, 15, 12, 0)
        items = [{
            "id": "sal",
            "kind": "income",
            "frequency": "day",
            "amount": 100,
            "enabled": True,
            "start_time": "2024-02-01T00:00:00",
        }]
        self.calc.rebuild(items, now)
        self.assertEqual(self.calc.get_daily_total(now), 0.0)

    def test_income_and_expense_breakdown(self):
        now = datetime(2024, 1, 15, 12, 0)
        items = [
            {
                "id": "sal",
                "kind": "income",
                "frequency": "day",
                "range_type": "all",
                "name": "日薪",
                "amount": 100,
                "enabled": True,
            },
            {
                "id": "rent",
                "kind": "expense",
                "frequency": "day",
                "range_type": "all",
                "name": "房租",
                "amount": 30,
                "enabled": True,
            },
        ]
        self.calc.rebuild(items, now)
        breakdown = self.calc.get_daily_breakdown(now)

        self.assertAlmostEqual(breakdown["income_total"], 50.0, places=1)
        self.assertAlmostEqual(breakdown["expense_total"], 15.0, places=1)
        self.assertAlmostEqual(breakdown["net_total"], 35.0, places=1)
        self.assertEqual(len(breakdown["income_items"]), 1)
        self.assertEqual(len(breakdown["expense_items"]), 1)
        self.assertEqual(breakdown["income_items"][0]["name"], "日薪")
        self.assertEqual(breakdown["expense_items"][0]["name"], "房租")

    def test_with_work_hours(self):
        now = datetime(2024, 1, 15, 13, 0)  # 1pm Monday
        items = [{
            "id": "sal",
            "kind": "income",
            "frequency": "month",
            "range_type": "workdays",
            "name": "工资",
            "amount": 23000,
            "enabled": True,
            "work_start": 9.0,
            "work_end": 17.0,
        }]
        self.calc.rebuild(items, now)
        total = self.calc.get_daily_total(now)
        # 23 workdays in Jan, daily_avg = 1000, daily_work = 8h = 28800s
        # rate = 1000/28800
        # elapsed = 4h (9am-1pm) = 14400s
        # earned = 1000/28800 * 14400 = 500
        self.assertAlmostEqual(total, 500.0, places=0)

    def test_rebuild_with_now(self):
        now = datetime(2024, 1, 15, 12, 0)
        items = [{
            "id": "sal",
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
            "name": "工资",
            "amount": 3100,
            "enabled": True,
        }]
        self.calc.rebuild(items, now)
        rates = self.calc.get_active_rates(now)
        self.assertIn("sal", rates)
        self.assertGreater(rates["sal"], 0)

    def test_current_rates_respect_work_hours(self):
        item = {
            "id": "salary",
            "kind": "income",
            "frequency": "day",
            "range_type": "all",
            "amount": 80,
            "enabled": True,
            "work_start": 9.0,
            "work_end": 17.0,
        }
        self.calc.rebuild([item], datetime(2024, 1, 15, 12, 0))
        self.assertEqual(self.calc.get_current_rates(datetime(2024, 1, 15, 8, 0)), {})
        self.assertGreater(self.calc.get_current_rates(datetime(2024, 1, 15, 12, 0))["salary"], 0)
        self.assertEqual(self.calc.get_current_rates(datetime(2024, 1, 15, 18, 0)), {})

    def test_current_rates_keep_negative_expense_rate(self):
        now = datetime(2024, 1, 15, 12, 0)
        self.calc.rebuild([{
            "id": "rent",
            "kind": "expense",
            "frequency": "day",
            "range_type": "all",
            "amount": 86.4,
            "enabled": True,
        }], now)
        self.assertAlmostEqual(self.calc.get_current_rates(now)["rent"], -0.001, places=8)

    def test_effective_range_mid_month(self):
        """Item starts Jan 15, so rate is higher (fewer days to spread amount)."""
        now = datetime(2024, 1, 20, 12, 0)
        items = [{
            "id": "bonus",
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
            "name": "奖金",
            "amount": 1700,
            "enabled": True,
            "start_time": "2024-01-15T00:00:00",
        }]
        self.calc.rebuild(items, now)
        total = self.calc.get_daily_total(now)
        # 17 participating days (Jan 15-31), daily_avg = 100
        # at noon: earned = 100/86400 * 43200 = 50
        self.assertAlmostEqual(total, 50.0, places=1)

    def test_non_participating_day_does_not_accumulate(self):
        now = datetime(2024, 1, 6, 12, 0)  # Saturday
        items = [{
            "id": "salary",
            "kind": "income",
            "frequency": "month",
            "range_type": "workdays",
            "amount": 2300,
            "enabled": True,
        }]
        self.calc.rebuild(items, now)
        self.assertEqual(self.calc.get_daily_total(now), 0.0)

    def test_rate_updates_when_current_period_changes(self):
        january = datetime(2024, 1, 15, 12, 0)
        february = datetime(2024, 2, 15, 12, 0)
        items = [{
            "id": "salary",
            "kind": "income",
            "frequency": "month",
            "range_type": "all",
            "amount": 2900,
            "enabled": True,
        }]
        self.calc.rebuild(items, january)
        self.assertAlmostEqual(self.calc.get_daily_total(january), (2900 / 31) / 2, places=2)
        self.assertAlmostEqual(self.calc.get_daily_total(february), (2900 / 29) / 2, places=2)

    def test_net_total_matches_visible_item_amounts(self):
        now = datetime(2024, 1, 15, 12, 0)
        items = [
            {"id": "income", "kind": "income", "frequency": "day", "amount": 10.01, "enabled": True},
            {"id": "expense", "kind": "expense", "frequency": "day", "amount": 3.33, "enabled": True},
        ]
        self.calc.rebuild(items, now)
        breakdown = self.calc.get_daily_breakdown(now)
        visible_net = (
            sum(item["amount"] for item in breakdown["income_items"])
            - sum(item["amount"] for item in breakdown["expense_items"])
        )
        self.assertEqual(breakdown["net_total"], round(visible_net, 2))
        self.assertEqual(self.calc.get_daily_total(now), breakdown["net_total"])


if __name__ == "__main__":
    unittest.main()
