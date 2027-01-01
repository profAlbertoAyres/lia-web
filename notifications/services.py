from .models import Notification


def notify(user, text, url='', key=None):
    """Cria o aviso. Com `key`, o mesmo aviso só é criado uma vez."""
    values = {'text': text[:250], 'url': url}
    if key is None:
        Notification.objects.create(user=user, **values)
    else:
        Notification.objects.get_or_create(user=user, key=key, defaults=values)
