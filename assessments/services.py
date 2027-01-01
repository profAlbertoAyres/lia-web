import io

from django.core.files.base import ContentFile
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageOps

from notifications.services import notify

from .models import CONSENT_VERSION, AssessmentPhoto, HealthConsent

MAX_PHOTO_SIDE = 1600


def give_consent(student):
    HealthConsent.objects.update_or_create(
        student=student,
        defaults={
            'version': CONSENT_VERSION,
            'accepted_at': timezone.now(),
            'revoked_at': None,
        },
    )


def revoke_consent(student):
    """Os professores deixam de ver; o histórico continua com o aluno."""
    HealthConsent.objects.filter(student=student).update(
        revoked_at=timezone.now()
    )


@transaction.atomic
def save_assessment(assessment, photos):
    """`photos` traz a posição e a foto nova, quando enviada."""
    is_new = assessment.pk is None
    assessment.save()
    for position, upload in photos.items():
        if not upload:
            continue
        old = assessment.photos.filter(position=position).first()
        if old:
            delete_photo(old)
        photo = AssessmentPhoto(assessment=assessment, position=position)
        photo.image.save('foto.jpg', _clean_image(upload))
    if is_new:
        notify(
            assessment.link.student.user,
            f'{assessment.link.teacher} registrou uma avaliação sua.',
            reverse('progress'),
        )


def delete_photo(photo):
    """O arquivo só sai do disco depois de confirmada a gravação."""
    storage, name = photo.image.storage, photo.image.name
    photo.delete()
    transaction.on_commit(lambda: storage.delete(name))


@transaction.atomic
def delete_assessment(assessment):
    for photo in assessment.photos.all():
        delete_photo(photo)
    assessment.delete()


def _clean_image(upload):
    """Regrava em JPEG menor, sem os dados ocultos, como o local da foto."""
    upload.seek(0)
    with Image.open(upload) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
        output = io.BytesIO()
        image.save(output, 'JPEG', quality=85)
    return ContentFile(output.getvalue())
