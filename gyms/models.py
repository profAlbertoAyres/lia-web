from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import ApprovalStatus, TeacherProfile
from core.fields import PhoneField, format_phone
from core.models import AddressModel


class GymQuerySet(models.QuerySet):
    def joinable_by(self, teacher):
        """Aprovadas que o professor ainda não incluiu."""
        return self.filter(status=ApprovalStatus.APPROVED).exclude(
            teachers=teacher
        )


class Gym(AddressModel):
    """Academia onde o professor atende. Só a aprovada aparece na página."""

    name = models.CharField(_('nome'), max_length=100)
    phone = PhoneField(_('telefone'), max_length=20, blank=True)
    instagram = models.URLField('Instagram', blank=True)
    latitude = models.DecimalField(
        _('latitude'),
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        _('longitude'),
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    status = models.CharField(
        _('situação'),
        max_length=10,
        choices=ApprovalStatus,
        default=ApprovalStatus.PENDING,
    )
    rejection_reason = models.TextField(_('motivo da recusa'), blank=True)
    # Vazio quando a própria administração cadastra.
    requested_by = models.ForeignKey(
        TeacherProfile,
        on_delete=models.SET_NULL,
        related_name='requested_gyms',
        null=True,
        blank=True,
        verbose_name=_('solicitada por'),
    )
    teachers = models.ManyToManyField(
        TeacherProfile,
        related_name='gyms',
        blank=True,
        verbose_name=_('professores'),
    )

    objects = GymQuerySet.as_manager()

    class Meta:
        verbose_name = _('academia')
        verbose_name_plural = _('academias')
        ordering = ['name', 'pk']

    def __str__(self):
        return self.name

    def as_option(self):
        """Opção da janela de pesquisa (core/pickers.py)."""
        return {
            'pk': self.pk,
            'name': self.name,
            'detail': self.address_display,
        }

    def clean(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError(
                gettext('Marque o ponto da academia no mapa.')
            )

    @property
    def phone_display(self):
        return format_phone(self.phone)

    @property
    def is_approved(self):
        return self.status == ApprovalStatus.APPROVED

    @property
    def directions_url(self):
        """Rota no Google Maps: pelo ponto marcado ou, sem ele, pelo endereço."""
        if self.latitude is None:
            destination = f'{self.name}, {self.address_display}'
        else:
            destination = f'{self.latitude},{self.longitude}'
        query = urlencode({'api': 1, 'destination': destination})
        return f'https://www.google.com/maps/dir/?{query}'
