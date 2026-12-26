"""Small helpers shared by the harder tasks."""
import datetime as dt

day = dt.date.fromisoformat


def plus(d, n):
    return str(day(d) + dt.timedelta(days=n))


def half_up(top, bottom):
    """top / bottom rounded to the nearest whole number, halves up. Whole-number maths only; top must not be negative."""
    return (2 * top + bottom) // (2 * bottom)


def mail(r, items, start, end):
    """Turn (sender, text) or (sender, text, date) items into a dated message log, oldest first."""
    span = (day(end) - day(start)).days
    rows = [(x[2] if len(x) > 2 else plus(start, r.randint(0, span)), x[0], x[1]) for x in items]
    rows.sort(key=lambda x: x[0])
    return "\n".join(f"[{d}] {who}: {text}" for d, who, text in rows) + "\n"
