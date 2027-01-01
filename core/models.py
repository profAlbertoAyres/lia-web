"""Campos comuns a mais de um app."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from .enums import State
from .fields import ZipCodeField, format_zip_code

ADDRESS_FIELDS = [
    'zip_code',
    'street',
    'number',
    'complement',
    'district',
    'city',
    'state',
]


class AddressModel(models.Model):
    """Endereço. No banco pode ficar vazio; cada formulário diz o que exige."""

    zip_code = ZipCodeField(_('CEP'), max_length=9, blank=True)
    street = models.CharField(_('rua'), max_length=150, blank=True)
    number = models.CharField(_('número'), max_length=10, blank=True)
    complement = models.CharField(_('complemento'), max_length=100, blank=True)
    district = models.CharField(_('bairro'), max_length=100, blank=True)
    city = models.CharField(_('cidade'), max_length=100, blank=True)
    state = models.CharField(
        _('estado'), max_length=2, choices=State, blank=True
    )

    class Meta:
        abstract = True

    @property
    def zip_code_display(self):
        return format_zip_code(self.zip_code)

    @property
    def city_display(self):
        """Cacoal/RO. Vazio enquanto a cidade não for informada."""
        return '/'.join(part for part in [self.city, self.state] if part)

    @property
    def address_display(self):
        """Endereço em uma linha, só com o que foi informado."""
        street = ', '.join(
            part for part in [self.street, self.number, self.complement] if part
        )
        parts = [street, self.district, self.city_display]
        return ' - '.join(part for part in parts if part)
