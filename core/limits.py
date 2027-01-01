"""Contagem por hora, para limitar envios e senhas erradas."""

import hashlib
import time

from django.core.cache import cache

WINDOW_SECONDS = 60 * 60


def _read(scope, who):
    # Resumo: o e-mail não fica legível no cache.
    digest = hashlib.sha256(str(who).encode()).hexdigest()
    key = f'limit:{scope}:{digest}'
    now = time.time()
    count, start = cache.get(key) or (0, now)
    if now - start > WINDOW_SECONDS:
        count, start = 0, now
    return key, count, start


def get_count(scope, who):
    return _read(scope, who)[1]


def add_hit(scope, who):
    """Soma um e devolve o total da última hora."""
    key, count, start = _read(scope, who)
    cache.set(key, (count + 1, start), WINDOW_SECONDS)
    return count + 1


def get_ip(request):
    return request.META['REMOTE_ADDR']
