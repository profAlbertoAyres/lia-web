"""Busca de endereço no OpenStreetMap, feita pelo servidor e guardada."""

import json
import logging
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache

from core.text import fold_text

logger = logging.getLogger(__name__)

SEARCH_URL = 'https://nominatim.openstreetmap.org/search?'
CACHE_SECONDS = 24 * 60 * 60


class GeocodingError(Exception):
    """O serviço de mapas não respondeu."""


def search_places(query):
    key = 'geocoding:' + urlencode({'q': fold_text(query)})
    places = cache.get(key)
    if places is None:
        places = _fetch_places(query)
        cache.set(key, places, CACHE_SECONDS)
    return places


def _fetch_places(query):
    params = {'q': query, 'format': 'jsonv2', 'countrycodes': 'br', 'limit': 5}
    request = Request(
        SEARCH_URL + urlencode(params),
        headers={
            'User-Agent': settings.GEOCODING_USER_AGENT,
            'Accept-Language': 'pt-BR',
        },
    )
    try:
        with urlopen(request, timeout=8) as response:
            data = json.load(response)
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        logger.exception('Falha na busca de endereço')
        raise GeocodingError from error
    return [
        {'name': item['display_name'], 'lat': item['lat'], 'lng': item['lon']}
        for item in data
    ]
