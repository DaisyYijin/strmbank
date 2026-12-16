from __future__ import annotations

from datetime import datetime, timedelta
from functools import lru_cache


class CronError(ValueError):
    """Raised when a cron expression is invalid."""


MONTH_NAMES = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}
WEEKDAY_NAMES = {
    "SUN": 0,
    "MON": 1,
    "TUE": 2,
    "WED": 3,
    "THU": 4,
    "FRI": 5,
    "SAT": 6,
}


def _token_value(
    token: str,
    names: dict[str, int] | None,
    minimum: int,
    maximum: int,
) -> int:
    text = token.strip().upper()
    if names and text in names:
        return names[text]
    if not text.isdigit():
        raise CronError(f"Cron 字段格式有误：{token}")
    value = int(text)
    if value < minimum or value > maximum:
        raise CronError(f"Cron 数值超出范围：{token}")
    return value


def _parse_field(
    text: str,
    minimum: int,
    maximum: int,
    names: dict[str, int] | None = None,
    sunday_seven: bool = False,
) -> frozenset[int]:
    values: set[int] = set()
    for piece in text.split(","):
        piece = piece.strip()
        if not piece:
            raise CronError("Cron 字段为空")
        step = 1
        base = piece
        if "/" in piece:
            base, step_text = piece.split("/", 1)
            if not step_text.isdigit() or int(step_text) <= 0:
                raise CronError(f"Cron 步长需为正整数：{piece}")
            step = int(step_text)
        if base == "*":
            start = minimum
            end = 7 if sunday_seven else maximum
        elif "-" in base:
            left, right = base.split("-", 1)
            start = _token_value(left, names, minimum, maximum)
            end = _token_value(right, names, minimum, maximum)
            if start > end:
                raise CronError(f"Cron 范围有误：{piece}")
        else:
            start = _token_value(base, names, minimum, maximum)
            end = maximum if "/" in piece else start
        for value in range(start, end + 1, step):
            if sunday_seven and value == 7:
                values.add(0)
            else:
                values.add(value)
    if not values:
        raise CronError("Cron 字段为空")
    return frozenset(values)


def _parse_fields(parts: list[str]) -> tuple:
    if len(parts) != 5:
        raise CronError("Cron 表达式需要 5 个字段：分 时 日 月 周")
    minutes = _parse_field(parts[0], 0, 59)
    hours = _parse_field(parts[1], 0, 23)
    days = _parse_field(parts[2], 1, 31)
    months = _parse_field(parts[3], 1, 12, MONTH_NAMES)
    weekdays = _parse_field(parts[4], 0, 7, WEEKDAY_NAMES, sunday_seven=True)
    return (
        minutes,
        hours,
        days,
        months,
        weekdays,
        parts[2].strip() == "*",
        parts[4].strip() == "*",
    )


def normalize_cron_expression(raw: object) -> str:
    """Validate a 5-field cron expression; an empty string disables it."""

    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise CronError("Cron 表达式格式有误")
    text = " ".join(raw.strip().split())
    if not text:
        return ""
    parts = [part.upper() for part in text.split(" ")]
    _parse_fields(parts)
    return " ".join(parts)


@lru_cache(maxsize=256)
def _parsed(expression: str) -> tuple:
    return _parse_fields(expression.split(" "))


def cron_matches(expression: str, moment: datetime) -> bool:
    normalized = normalize_cron_expression(expression)
    if not normalized:
        return False
    minutes, hours, days, months, weekdays, day_any, weekday_any = _parsed(
        normalized
    )
    if moment.minute not in minutes:
        return False
    if moment.hour not in hours:
        return False
    if moment.month not in months:
        return False
    return _day_matches(moment, days, weekdays, day_any, weekday_any)


def _day_matches(
    moment: datetime,
    days: frozenset[int],
    weekdays: frozenset[int],
    day_any: bool,
    weekday_any: bool,
) -> bool:
    weekday = (moment.weekday() + 1) % 7
    if day_any and weekday_any:
        return True
    if day_any:
        return weekday in weekdays
    if weekday_any:
        return moment.day in days
    return moment.day in days or weekday in weekdays


def cron_next_runs(
    expression: str, start: datetime | None = None, count: int = 5
) -> list[datetime]:
    """Return the next matching times strictly after ``start``."""

    normalized = normalize_cron_expression(expression)
    if not normalized or count <= 0:
        return []
    minutes, hours, days, months, weekdays, day_any, weekday_any = _parsed(
        normalized
    )
    base = start or datetime.now().astimezone()
    candidate = base.replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = candidate + timedelta(days=366 * 5)
    results: list[datetime] = []
    while candidate <= limit and len(results) < count:
        if candidate.month not in months:
            candidate = (
                candidate.replace(
                    day=1,
                    hour=0,
                    minute=0,
                    second=0,
                    microsecond=0,
                )
                + timedelta(days=32)
            ).replace(day=1)
            continue
        if not _day_matches(candidate, days, weekdays, day_any, weekday_any):
            candidate = (
                candidate + timedelta(days=1)
            ).replace(hour=0, minute=0, second=0, microsecond=0)
            continue
        if candidate.hour not in hours:
            candidate = (
                candidate + timedelta(hours=1)
            ).replace(minute=0, second=0, microsecond=0)
            continue
        if candidate.minute not in minutes:
            candidate += timedelta(minutes=1)
            continue
        results.append(candidate)
        candidate += timedelta(minutes=1)
    return results
