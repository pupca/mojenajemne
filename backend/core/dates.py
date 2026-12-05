import calendar
import datetime as dt


def month_start(day: dt.date) -> dt.date:
    return day.replace(day=1)


def month_end(day: dt.date) -> dt.date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def add_months(day: dt.date, months: int) -> dt.date:
    index = day.year * 12 + day.month - 1 + months
    return dt.date(index // 12, index % 12 + 1, 1)


def due_date_in(period: dt.date, due_day: int) -> dt.date:
    """The due day within the month, clamped to the month's last day."""
    return period.replace(day=min(due_day, calendar.monthrange(period.year, period.month)[1]))


def parse_period(value: str) -> dt.date:
    """Parse YYYY-MM into the first day of that month."""
    try:
        year, month = (int(part) for part in value.split("-")[:2])
        return dt.date(year, month, 1)
    except (ValueError, TypeError) as exc:
        raise ValueError("Období musí být ve formátu RRRR-MM.") from exc
