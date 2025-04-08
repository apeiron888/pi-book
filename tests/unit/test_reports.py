import pytest
from datetime import date
from decimal import Decimal

from src.reports.period_calculator import (
    current_month, previous_month, current_quarter, previous_quarter,
    current_year, previous_year, period_over_period, get_period,
)
from src.reports.running_totals import RunningTotalsCalculator
from src.reports.report_cache import ReportCache
from src.reports.exporters.csv_exporter import export_to_csv, export_report_to_csv
from src.reports.exporters.json_exporter import export_to_json, export_report_to_json


class TestPeriodCalculator:
    def test_current_month_has_start_and_end(self):
        p = current_month()
        assert p.start.day == 1
        assert p.end >= p.start
        assert p.label is not None

    def test_previous_month(self):
        p = previous_month()
        assert p.end < current_month().start

    def test_current_quarter(self):
        p = current_quarter()
        assert p.start.day == 1

    def test_previous_quarter(self):
        p = previous_quarter()
        assert p.end < current_quarter().start

    def test_current_year(self):
        p = current_year()
        assert p.start.month == 1 and p.start.day == 1
        assert p.end.month == 12 and p.end.day == 31

    def test_period_over_period(self):
        from datetime import timedelta
        current = current_month()
        prev = period_over_period(current)
        assert prev.end < current.start

    def test_get_period_valid(self):
        p = get_period("current_month")
        assert p.start.day == 1

    def test_get_period_invalid(self):
        with pytest.raises(ValueError):
            get_period("nonexistent")


class TestRunningTotals:
    def test_calculate(self):
        calc = RunningTotalsCalculator()
        calc.add(date(2025, 1, 1), Decimal("100"))
        calc.add(date(2025, 1, 2), Decimal("50"))
        results = calc.calculate()
        assert len(results) == 2
        assert results[-1].running_total == Decimal("150")

    def test_empty(self):
        calc = RunningTotalsCalculator()
        assert calc.calculate() == []

    def test_reset(self):
        calc = RunningTotalsCalculator()
        calc.add(date(2025, 1, 1), Decimal("100"))
        calc.reset()
        assert calc.count == 0

    def test_total(self):
        calc = RunningTotalsCalculator()
        calc.add(date(2025, 1, 1), Decimal("100"))
        calc.add(date(2025, 1, 2), Decimal("50"))
        assert calc.total == Decimal("150")


class TestReportCache:
    def test_get_missing(self):
        rc = ReportCache()
        assert rc.get("missing") is None

    def test_set_and_get(self):
        rc = ReportCache()
        rc.set("r1", {"data": "value"})
        assert rc.get("r1") == {"data": "value"}

    def test_invalidate(self):
        rc = ReportCache()
        rc.set("r1", "val")
        assert rc.invalidate("r1") is True
        assert rc.get("r1") is None

    def test_invalidate_by_prefix(self):
        rc = ReportCache()
        rc.set("r1", "a")
        rc.set("r2", "b")
        assert rc.invalidate_by_prefix("r") == 2

    def test_get_or_compute(self):
        rc = ReportCache()
        calls = []
        result = rc.get_or_compute("k", lambda: calls.append(1) or "computed")
        assert result == "computed"
        assert len(calls) == 1
        result2 = rc.get_or_compute("k", lambda: calls.append(1) or "computed")
        assert len(calls) == 1


class TestExporters:
    def test_csv_export(self):
        data = [{"name": "Alice", "age": 30}, {"name": "Bob", "age": 25}]
        csv = export_to_csv(data)
        assert "Alice" in csv
        assert "Bob" in csv
        assert "name" in csv
        assert "age" in csv

    def test_csv_empty(self):
        assert export_to_csv([]) == ""

    def test_json_export(self):
        data = {"key": "value", "number": 42}
        json_str = export_to_json(data)
        assert '"key"' in json_str
        assert '"value"' in json_str

    def test_json_with_date(self):
        data = {"date": date(2025, 1, 15)}
        json_str = export_to_json(data)
        assert "2025-01-15" in json_str
