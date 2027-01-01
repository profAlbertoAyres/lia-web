import calendar


def add_month(date, day=None):
    """Mesmo dia do mês seguinte; em mês mais curto, o último dia dele."""
    year = date.year + date.month // 12
    month = date.month % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date.replace(
        year=year, month=month, day=min(day or date.day, last_day)
    )
