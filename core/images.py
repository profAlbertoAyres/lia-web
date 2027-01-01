import io

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_PHOTO_SIDE = 1600


def clean_image(upload, max_side=MAX_PHOTO_SIDE):
    """Regrava em JPEG menor, sem os dados ocultos, como o local da foto."""
    upload.seek(0)
    with Image.open(upload) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((max_side, max_side))
        output = io.BytesIO()
        image.save(output, 'JPEG', quality=85)
    return ContentFile(output.getvalue())


def clean_logo(upload, max_side):
    """Como `clean_image`, mas em PNG, que mantém o fundo transparente."""
    upload.seek(0)
    with Image.open(upload) as image:
        image = ImageOps.exif_transpose(image).convert('RGBA')
        image.thumbnail((max_side, max_side))
        # Imagem nova: a original pode levar dados ocultos para o PNG.
        clean = Image.new('RGBA', image.size)
        clean.paste(image)
        output = io.BytesIO()
        clean.save(output, 'PNG', optimize=True)
    return ContentFile(output.getvalue())
