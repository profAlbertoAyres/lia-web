from urllib.parse import urlsplit

"""Divulgação do professor: fotos, vídeos, planos e mensagens recebidas."""

from django.core.validators import RegexValidator
from django.db import models
from django.utils.formats import number_format
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import TeacherProfile
from core.fields import PhoneField, format_phone
from workouts.validators import get_youtube_id, validate_youtube_video

from .colors import get_luminance, get_text_color


class ColorField(models.CharField):
    """Cor em #rrggbb. Vai para o CSS da página: nada além disso passa."""

    default_validators = [
        RegexValidator(r'^#[0-9a-fA-F]{6}\Z', _('Informe uma cor válida.'))
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **{'max_length': 7, **kwargs})


class PageTheme(models.Model):
    """Aparência da página. Sem registro, vale o visual do Lia."""

    teacher = models.OneToOneField(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='page_theme',
        verbose_name=_('professor'),
    )
    background = ColorField(
        _('fundo da página'), default='#faf6ee', help_text=_('Atrás de tudo.')
    )
    surface = ColorField(
        _('fundo dos cartões'),
        default='#ffffff',
        help_text=_('Blocos com as informações.'),
    )
    text = ColorField(
        _('texto'), default='#2b2433', help_text=_('Textos e títulos.')
    )
    primary = ColorField(
        _(
            'principal'
        ), default='#35204a', help_text=_('Botões, links e preços.')
    )
    accent = ColorField(
        _('destaque'), default='#c9a45c', help_text=_('Etiquetas e detalhes.')
    )
    cover = models.ImageField(_('capa'), upload_to='showcase/', blank=True)
    logo = models.ImageField(_('logo'), upload_to='showcase/', blank=True)

    class Meta:
        verbose_name = _('aparência da página')
        verbose_name_plural = _('aparências das páginas')

    @property
    def on_primary(self):
        return get_text_color(self.primary)

    @property
    def primary_rgb(self):
        """Formato que o Bootstrap usa nos links."""
        return ', '.join(
            str(int(self.primary[i : i + 2], 16)) for i in (1, 3, 5)
        )

    @property
    def on_accent(self):
        return get_text_color(self.accent)

    @property
    def logo_shape(self):
        """Deitada aparece sozinha; quadrada ou em pé, com o nome ao lado."""
        try:
            ratio = self.logo.width / self.logo.height
        except OSError:
            # Sem o arquivo, o nome precisa aparecer.
            return 'square'
        if ratio >= 1.5:
            return 'wide'
        return 'square' if ratio >= 0.9 else 'tall'

    @property
    def is_dark(self):
        """Fundo escuro: o Bootstrap troca os detalhes dos campos."""
        return get_luminance(self.background) < 0.18


class CaptionModel(models.Model):
    """Título e texto que acompanham a foto ou o vídeo."""

    title = models.CharField(
        _('título'), max_length=80, blank=True, help_text=_('Opcional.')
    )
    text = models.CharField(
        _('texto'), max_length=200, blank=True, help_text=_('Opcional.')
    )

    class Meta:
        abstract = True


class Photo(CaptionModel):
    MAX_PER_TEACHER = 8

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='page_photos',
        verbose_name=_('professor'),
    )
    photo = models.ImageField(_('foto'), upload_to='showcase/')
    # Quando o professor declarou ter a autorização de quem aparece.
    authorized_at = models.DateTimeField(_('autorização declarada em'))

    class Meta:
        verbose_name = _('foto da página')
        verbose_name_plural = _('fotos da página')
        ordering = ['pk']


class Video(CaptionModel):
    MAX_PER_TEACHER = 3

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='page_videos',
        verbose_name=_('professor'),
    )
    url = models.URLField(
        _('link do YouTube'), validators=[validate_youtube_video]
    )
    authorized_at = models.DateTimeField(_('autorização declarada em'))

    class Meta:
        verbose_name = _('vídeo da página')
        verbose_name_plural = _('vídeos da página')
        ordering = ['pk']

    def __str__(self):
        return self.title or self.url

    @property
    def embed_url(self):
        video_id = get_youtube_id(self.url)
        return f'https://www.youtube-nocookie.com/embed/{video_id}'

    @property
    def is_vertical(self):
        """Os Shorts são gravados em pé."""
        return urlsplit(self.url).path.startswith('/shorts/')


class Plan(models.Model):
    """Divulgação na página. Também sugere a cobrança de quem o escolhe."""

    MAX_PER_TEACHER = 4

    class Period(models.TextChoices):
        MONTH = 'month', _('por mês')
        LESSON = 'lesson', _('por aula')
        PACKAGE = 'package', _('pacote')

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='plans',
        verbose_name=_('professor'),
    )
    name = models.CharField(_('nome'), max_length=60)
    description = models.CharField(_('descrição curta'), max_length=150)
    amount = models.DecimalField(
        _('preço'),
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_('Opcional. Vazio, aparece “Consulte”.'),
    )
    period = models.CharField(_('período'), max_length=10, choices=Period)
    included = models.TextField(
        _('o que está incluído'), blank=True, help_text=_('Um item por linha.')
    )

    class Meta:
        verbose_name = _('plano')
        verbose_name_plural = _('planos')
        ordering = ['pk']

    def __str__(self):
        return self.name

    @property
    def price_display(self):
        if self.amount is None:
            return gettext('Consulte')
        # Espaço fixo, para o valor não se separar do "R$".
        price = f'R$\N{NO-BREAK SPACE}{number_format(self.amount, 2)}'
        if self.period == self.Period.PACKAGE:
            return price
        return f'{price} {self.get_period_display()}'

    @property
    def included_items(self):
        return [line.strip() for line in self.included.splitlines() if line.strip()]


class ContactMessage(models.Model):
    """Mensagem enviada por um visitante da página."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='contact_messages',
        verbose_name=_('professor'),
    )
    name = models.CharField(_('nome'), max_length=100)
    phone = PhoneField(_('telefone'), max_length=20)
    email = models.EmailField(_('e-mail'))
    text = models.TextField(_('mensagem'), max_length=1000)
    created_at = models.DateTimeField(_('enviada em'), auto_now_add=True)
    read_at = models.DateTimeField(_('lida em'), null=True, blank=True)

    class Meta:
        verbose_name = _('mensagem')
        verbose_name_plural = _('mensagens')
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return self.name

    @property
    def phone_display(self):
        return format_phone(self.phone)
