from decimal import Decimal
from datetime import date, datetime
from typing import Any


def validate_required(value: Any, field_name: str, issues_list: list) -> None:
    if value is None or (isinstance(value, str) and not value.strip()):
        issues_list.append({
            "field": field_name,
            "code": "REQUIRED",
            "message": f"{field_name} is required",
        })


def validate_string_length(value: str, field_name: str, min_len: int = 0, max_len: int | None = None, issues_list: list | None = None) -> list:
    if issues_list is None:
        issues_list = []
    if value is None:
        return issues_list
    if min_len > 0 and len(value) < min_len:
        issues_list.append({
            "field": field_name,
            "code": "TOO_SHORT",
            "message": f"{field_name} must be at least {min_len} characters",
        })
    if max_len is not None and len(value) > max_len:
        issues_list.append({
            "field": field_name,
            "code": "TOO_LONG",
            "message": f"{field_name} must be at most {max_len} characters",
        })
    return issues_list


def validate_numeric_range(value: Decimal | float | int, field_name: str, min_val: Decimal | None = None, max_val: Decimal | None = None, issues_list: list | None = None) -> list:
    if issues_list is None:
        issues_list = []
    if value is None:
        return issues_list
    if min_val is not None and value < min_val:
        issues_list.append({
            "field": field_name,
            "code": "TOO_LOW",
            "message": f"{field_name} must be at least {min_val}",
        })
    if max_val is not None and value > max_val:
        issues_list.append({
            "field": field_name,
            "code": "TOO_HIGH",
            "message": f"{field_name} must be at most {max_val}",
        })
    return issues_list


def validate_regex(value: str, field_name: str, pattern: str, code: str, message: str, issues_list: list | None = None) -> list:
    import re
    if issues_list is None:
        issues_list = []
    if value is None:
        return issues_list
    if not re.match(pattern, value):
        issues_list.append({
            "field": field_name,
            "code": code,
            "message": message,
        })
    return issues_list


def validate_date_range(start: date | datetime, end: date | datetime, field_start: str, field_end: str, issues_list: list | None = None) -> list:
    if issues_list is None:
        issues_list = []
    if start is None or end is None:
        return issues_list
    if start > end:
        issues_list.append({
            "field": f"{field_start},{field_end}",
            "code": "DATE_RANGE_INVALID",
            "message": f"{field_start} must be before {field_end}",
        })
    return issues_list


def validate_date_not_in_past(value: date | datetime, field_name: str, issues_list: list | None = None) -> list:
    if issues_list is None:
        issues_list = []
    if value is None:
        return issues_list
    from datetime import timezone
    now = datetime.now(timezone.utc)
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    if value.tzinfo is None:
        from datetime import timezone as tz
        value = value.replace(tzinfo=tz.utc)
    if value < now:
        issues_list.append({
            "field": field_name,
            "code": "IN_THE_PAST",
            "message": f"{field_name} cannot be in the past",
        })
    return issues_list
