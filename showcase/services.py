import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext

from core.images import clean_image, clean_logo
from core.subdomains import build_site_url
from notifications.services import notify

logger = logging.getLogger(__name__)

# Contra abuso: por visitante (IP), somando todos os professores.
MESSAGES_PER_HOUR = 5

COVER_MAX_SIDE = 1920
LOGO_MAX_SIDE = 600


def save_photo(photo):
    photo.photo.save('foto.jpg', clean_image(photo.photo.file), save=False)
    photo.save()


@transaction.atomic
def delete_photo(photo):
    """O arquivo só sai do disco depois de confirmada a gravação."""
    file = photo.photo
    photo.delete()
    _delete_file_on_commit(file)


@transaction.atomic
def save_theme(form, teacher):
    """Grava as cores e as imagens; a imagem trocada sai do disco."""
    theme = form.save(commit=False)
    theme.teacher = teacher
    cleaners = {
        'cover': ('capa.jpg', clean_image, COVER_MAX_SIDE),
        'logo': ('logo.png', clean_logo, LOGO_MAX_SIDE),
    }
    for name, (file_name, clean, max_side) in cleaners.items():
        field = getattr(theme, name)
        old = form.initial.get(name)
        if name in form.changed_data:
            field.save(file_name, clean(field.file, max_side), save=False)
        elif form.is_removed(name):
            setattr(theme, name, '')
        else:
            continue
        if old:
            _delete_file_on_commit(old)
    theme.save()


def _delete_file_on_commit(file):
    storage, name = file.storage, file.name
    transaction.on_commit(lambda: storage.delete(name))


def count_message(request):
    """Conta o envio e diz se ele ainda cabe no limite."""
    key = f'contact:{request.META["REMOTE_ADDR"]}'
    cache.add(key, 0, 60 * 60)
    return cache.incr(key) <= MESSAGES_PER_HOUR


def receive_message(message, request):
    message.save()
    user = message.teacher.user
    notify(
        user,
        gettext('%(name)s enviou uma mensagem pela sua página.')
        % {'name': message.name},
        # No endereço do professor, as telas internas não existem.
        reverse('contact_messages', urlconf=settings.ROOT_URLCONF),
    )
    body = render_to_string(
        'showcase/email/contact_message.txt',
        {
            'message': message,
            'user': user,
            'url': build_site_url(request, 'contact_messages'),
        },
    )
    try:
        EmailMessage(
            gettext('Nova mensagem pela sua página no Lia Movimento'),
            body,
            to=[user.email],
            reply_to=[message.email],
        ).send()
    except (SMTPException, OSError):
        # A mensagem já está salva e avisada no sino.
        logger.exception('Falha ao enviar o e-mail da mensagem %s', message.pk)
