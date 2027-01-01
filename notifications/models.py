from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Notification(models.Model):
    """Aviso mostrado no sino."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name=_('usuário'),
    )
    text = models.CharField(_('texto'), max_length=250)
    url = models.CharField(_('endereço'), max_length=200, blank=True)
    # Identifica o aviso calculado por data, para ele não se repetir.
    key = models.CharField(_('chave'), max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(_('criada em'), auto_now_add=True)
    read_at = models.DateTimeField(_('lida em'), null=True, blank=True)

    class Meta:
        verbose_name = _('notificação')
        verbose_name_plural = _('notificações')
        ordering = ['-created_at', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'key'], name='unique_notification_key'
            ),
        ]

    def __str__(self):
        return self.text
