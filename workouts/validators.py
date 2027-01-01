import re
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError
from django.utils.translation import gettext

YOUTUBE_HOSTS = {
    'youtube.com',
    'www.youtube.com',
    'm.youtube.com',
    'youtu.be',
}


def validate_youtube_url(value):
    if urlsplit(value).hostname not in YOUTUBE_HOSTS:
        raise ValidationError(gettext('Informe um link do YouTube.'))


def get_youtube_id(url):
    """Código do vídeo, nos formatos de link do YouTube. Vazio se não houver."""
    parts = urlsplit(url)
    segments = [part for part in parts.path.split('/') if part]
    if parts.hostname == 'youtu.be':
        video_id = segments[0] if segments else ''
    elif segments[:1] == ['watch']:
        video_id = parse_qs(parts.query).get('v', [''])[0]
    elif len(segments) == 2 and segments[0] in {'shorts', 'embed', 'live'}:
        video_id = segments[1]
    else:
        video_id = ''
    return video_id if re.fullmatch(r'[\w-]{11}', video_id, re.ASCII) else ''


def validate_youtube_video(value):
    """Além do site, confere se o link é de um vídeo, e não de um canal."""
    validate_youtube_url(value)
    if not get_youtube_id(value):
        raise ValidationError(
            gettext('Informe o link de um vídeo do YouTube.')
        )
