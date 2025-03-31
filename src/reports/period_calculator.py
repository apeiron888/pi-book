from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class PeriodRange:
    start: date
    end: date
    label: str


def current_month() -> PeriodRange:
    today = date.today()
    start = date(today.year, today.month, 1)
    next_month = start.replace(day=28) + timedelta(days=4)
    end = next_month - timedelta(days=next_month.day)
    return PeriodRange(start=start, end=end, label=today.strftime("%B %Y"))


def previous_month() -> PeriodRange:
    today = date.today()
    first_of_month = date(today.year, today.month, 1)
    end = first_of_month - timedelta(days=1)
    start = date(end.year, end.month, 1)
    return PeriodRange(start=start, end=end, label=end.strftime("%B %Y"))


def current_quarter() -> PeriodRange:
    today = date.today()
    quarter = (today.month - 1) // 3 + 1
    start = date(today.year, 3 * quarter - 2, 1)
    end = date(today.year, 3 * quarter + 1, 1) - timedelta(days=1)
    return PeriodRange(start=start, end=end, label=f"Q{quarter} {today.year}")


def previous_quarter() -> PeriodRange:
    today = date.today()
    quarter = (today.month - 1) // 3
    if quarter == 0:
        start = date(today.year - 1, 10, 1)
        end = date(today.year - 1, 12, 31)
        return PeriodRange(start=start, end=end, label=f"Q4 {today.year - 1}")
    start = date(today.year, 3 * quarter - 2, 1)
    end = date(today.year, 3 * quarter + 1, 1) - timedelta(days=1)
    return PeriodRange(start=start, end=end, label=f"Q{quarter} {today.year}")


def current_year() -> PeriodRange:
    today = date.today()
    return PeriodRange(start=date(today.year, 1, 1), end=date(today.year, 12, 31), label=str(today.year))


def previous_year() -> PeriodRange:
    today = date.today()
    return PeriodRange(start=date(today.year - 1, 1, 1), end=date(today.year - 1, 12, 31), label=str(today.year - 1))


def period_over_period(current: PeriodRange, periods: int = 1) -> PeriodRange:
    days_diff = (current.end - current.start).days + 1
    prev_end = current.start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days_diff - 1)
    return PeriodRange(start=prev_start, end=prev_end, label=f"Previous {current.label}")


def year_over_year(current: PeriodRange) -> PeriodRange:
    return PeriodRange(
        start=date(current.start.year - 1, current.start.month, current.start.day),
        end=date(current.end.year - 1, current.end.month, current.end.day),
        label=f"YoY {current.label}",
    )


PERIOD_PRESETS = {
    "current_month": current_month,
    "previous_month": previous_month,
    "current_quarter": current_quarter,
    "previous_quarter": previous_quarter,
    "current_year": current_year,
    "previous_year": previous_year,
}


def get_period(preset: str) -> PeriodRange:
    factory = PERIOD_PRESETS.get(preset)
    if factory is None:
        raise ValueError(f"Unknown period preset: {preset}")
    return factory()
