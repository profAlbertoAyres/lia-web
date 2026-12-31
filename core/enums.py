from django.db import models


class Role(models.TextChoices):
    """Nomes dos grupos do Django usados no sistema."""

    TEACHER = 'teacher', 'Professor'
    STUDENT = 'student', 'Aluno'
    PLATFORM_ADMIN = 'platform_admin', 'Administração'
