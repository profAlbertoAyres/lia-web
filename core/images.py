import io

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_PHOTO_SIDE = 1600


def clean_image(upload):
    """Regrava em JPEG menor, sem os dados ocultos, como o local da foto."""
    upload.seek(0)
    with Image.open(upload) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
        output = io.BytesIO()
        image.save(output, 'JPEG', quality=85)
    return ContentFile(output.getvalue())
