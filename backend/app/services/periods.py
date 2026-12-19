
from datetime import date

from backend.app.config import DEMO_DATE


def demo_today() -> date:
    if DEMO_DATE:
        try:
            return date.fromisoformat(DEMO_DATE)
        except ValueError:
            pass
    return date.today()


def current_month(today: date | None = None) -> tuple[str, str]:
    today = today or demo_today()
    start = date(today.year, today.month, 1)
    end = date(today.year, today.month, today.day)
    return start.isoformat(), end.isoformat()


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def month_range(year: int, month: int) -> tuple[str, str]:
    start = date(year, month, 1)
    ny, nm = shift_month(year, month, 1)
    end = date(ny, nm, 1)
    return start.isoformat(), (end.fromordinal(end.toordinal() - 1)).isoformat()


def last_n_months(n: int, today: date | None = None) -> tuple[str, str]:
    today = today or demo_today()
    sy, sm = shift_month(today.year, today.month, -(n - 1))
    start = date(sy, sm, 1).isoformat()
    end = date(today.year, today.month, today.day).isoformat()
    return start, end


def last_n_month_labels(n: int, today: date | None = None) -> list[str]:
    today = today or demo_today()
    labels = []
    for i in range(n - 1, -1, -1):
        y, m = shift_month(today.year, today.month, -i)
        labels.append(f"{y}-{m:02d}")
    return labels


def month_bounds_of_label(label: str) -> tuple[str, str]:
    y, m = label.split("-")
    return month_range(int(y), int(m))


def previous_month_bounds(today: date | None = None) -> tuple[str, str]:
    today = today or demo_today()
    y, m = shift_month(today.year, today.month, -1)
    return month_range(y, m)


def same_period_last_year(start: str, end: str) -> tuple[str, str]:
    start_d = date.fromisoformat(start)
    end_d = date.fromisoformat(end)
    return (start_d.replace(year=start_d.year - 1).isoformat(),
            end_d.replace(year=end_d.year - 1).isoformat())

