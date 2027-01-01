import calendar

from django.utils.translation import gettext


def add_month(date, day=None):
    """Mesmo dia do mês seguinte; em mês mais curto, o último dia dele."""
    year = date.year + date.month // 12
    month = date.month % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date.replace(
        year=year, month=month, day=min(day or date.day, last_day)
    )


def format_when(value):
    """Dia e hora, como 01/02/2027 às 07:00."""
    return gettext('%(date)s às %(time)s') % {
        'date': f'{value:%d/%m/%Y}',
        'time': f'{value:%H:%M}',
    }
