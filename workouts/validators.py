from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

YOUTUBE_HOSTS = {
    'youtube.com',
    'www.youtube.com',
    'm.youtube.com',
    'youtu.be',
}


def validate_youtube_url(value):
    if urlsplit(value).hostname not in YOUTUBE_HOSTS:
        raise ValidationError('Informe um link do YouTube.')
