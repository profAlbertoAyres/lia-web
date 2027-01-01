"""Divulgação do professor: fotos, vídeos, planos e mensagens recebidas."""

from django.core.validators import RegexValidator
from django.db import models

from accounts.models import TeacherProfile
from core.fields import PhoneField, format_phone
from workouts.validators import get_youtube_id, validate_youtube_video

from .colors import get_luminance, get_text_color


class ColorField(models.CharField):
    """Cor em #rrggbb. Vai para o CSS da página: nada além disso passa."""

    default_validators = [
        RegexValidator(r'^#[0-9a-fA-F]{6}\Z', 'Informe uma cor válida.')
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **{'max_length': 7, **kwargs})


class PageTheme(models.Model):
    """Aparência da página. Sem registro, vale o visual do Lia."""

    teacher = models.OneToOneField(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='page_theme',
        verbose_name='professor',
    )
    background = ColorField(
        'fundo da página', default='#faf6ee', help_text='Atrás de tudo.'
    )
    surface = ColorField(
        'fundo dos cartões',
        default='#ffffff',
        help_text='Blocos com as informações.',
    )
    text = ColorField(
        'texto', default='#2b2433', help_text='Textos e títulos.'
    )
    primary = ColorField(
        'principal', default='#35204a', help_text='Botões, links e preços.'
    )
    accent = ColorField(
        'destaque', default='#c9a45c', help_text='Etiquetas e detalhes.'
    )
    cover = models.ImageField('capa', upload_to='showcase/', blank=True)
    logo = models.ImageField('logo', upload_to='showcase/', blank=True)

    class Meta:
        verbose_name = 'aparência da página'
        verbose_name_plural = 'aparências das páginas'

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
    def is_dark(self):
        """Fundo escuro: o Bootstrap troca os detalhes dos campos."""
        return get_luminance(self.background) < 0.18


class Photo(models.Model):
    MAX_PER_TEACHER = 8

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='page_photos',
        verbose_name='professor',
    )
    photo = models.ImageField('foto', upload_to='showcase/')
    # Quando o professor declarou ter a autorização de quem aparece.
    authorized_at = models.DateTimeField('autorização declarada em')

    class Meta:
        verbose_name = 'foto da página'
        verbose_name_plural = 'fotos da página'
        ordering = ['pk']


class Video(models.Model):
    MAX_PER_TEACHER = 3

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='page_videos',
        verbose_name='professor',
    )
    title = models.CharField('título', max_length=80)
    url = models.URLField(
        'link do YouTube', validators=[validate_youtube_video]
    )
    authorized_at = models.DateTimeField('autorização declarada em')

    class Meta:
        verbose_name = 'vídeo da página'
        verbose_name_plural = 'vídeos da página'
        ordering = ['pk']

    def __str__(self):
        return self.title

    @property
    def embed_url(self):
        video_id = get_youtube_id(self.url)
        return f'https://www.youtube-nocookie.com/embed/{video_id}'


class Plan(models.Model):
    """Só divulgação: não tem ligação com a cobrança dos alunos."""

    MAX_PER_TEACHER = 4

    class Period(models.TextChoices):
        MONTH = 'month', 'por mês'
        LESSON = 'lesson', 'por aula'
        PACKAGE = 'package', 'pacote'

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='plans',
        verbose_name='professor',
    )
    name = models.CharField('nome', max_length=60)
    description = models.CharField('descrição curta', max_length=150)
    amount = models.DecimalField(
        'preço',
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Opcional. Vazio, aparece “Consulte”.',
    )
    period = models.CharField('período', max_length=10, choices=Period)
    included = models.TextField(
        'o que está incluído', blank=True, help_text='Um item por linha.'
    )

    class Meta:
        verbose_name = 'plano'
        verbose_name_plural = 'planos'
        ordering = ['pk']

    def __str__(self):
        return self.name

    @property
    def included_items(self):
        return [line.strip() for line in self.included.splitlines() if line.strip()]


class ContactMessage(models.Model):
    """Mensagem enviada por um visitante da página."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='contact_messages',
        verbose_name='professor',
    )
    name = models.CharField('nome', max_length=100)
    phone = PhoneField('telefone', max_length=20)
    email = models.EmailField('e-mail')
    text = models.TextField('mensagem', max_length=1000)
    created_at = models.DateTimeField('enviada em', auto_now_add=True)
    read_at = models.DateTimeField('lida em', null=True, blank=True)

    class Meta:
        verbose_name = 'mensagem'
        verbose_name_plural = 'mensagens'
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return self.name

    @property
    def phone_display(self):
        return format_phone(self.phone)
