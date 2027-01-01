from django.conf import settings
from django.db import models


class Notification(models.Model):
    """Aviso mostrado no sino."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='usuário',
    )
    text = models.CharField('texto', max_length=250)
    url = models.CharField('endereço', max_length=200, blank=True)
    # Identifica o aviso calculado por data, para ele não se repetir.
    key = models.CharField('chave', max_length=100, null=True, blank=True)
    created_at = models.DateTimeField('criada em', auto_now_add=True)
    read_at = models.DateTimeField('lida em', null=True, blank=True)

    class Meta:
        verbose_name = 'notificação'
        verbose_name_plural = 'notificações'
        ordering = ['-created_at', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'key'], name='unique_notification_key'
            ),
        ]

    def __str__(self):
        return self.text
